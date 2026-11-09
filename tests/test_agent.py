"""
Offline tests for the research agent's loop. Claude's replies and the search
functions are simulated, so these test the loop and its limits, not the quality
of a real agent's research. scripts/verify_live.py covers the real thing.
"""

import os
import socket
import unittest
from types import SimpleNamespace
from unittest import mock

from box3_advisor import agent, classify, llm_client, research
from box3_advisor.research import Signal
from box3_advisor.schema import ClassificationResult
from tests.test_level3 import CLASSIFICATION, tool_reply

URL = "https://example.com/report"
HIT = Signal("web", "A report", "snippet", URL)


def call(name, tool_input, tool_id="t1"):
    return SimpleNamespace(type="tool_use", id=tool_id, name=name, input=tool_input)


def reply(*blocks, stop_reason="tool_use"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=list(blocks),
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        _request_id="req_1",
    )


FINISH = reply(call("finish_research", {"summary": "Enough evidence."}))


class AgentLoop(unittest.TestCase):
    def script(self, *replies):
        self.api = mock.Mock()
        self.api.create.side_effect = list(replies)
        for patcher in (
            mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}),
            mock.patch.object(agent.anthropic, "Anthropic", return_value=SimpleNamespace(messages=self.api)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def searches_return(self, signals):
        patcher = mock.patch.dict(agent._SEARCHES, {"search_web": mock.Mock(return_value=signals)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def last_results(self):
        return self.api.create.call_args.kwargs["messages"][-1]["content"]

    def test_search_then_read_then_finish(self):
        self.searches_return([HIT])
        self.script(
            reply(call("search_web", {"query": "lqm"})),
            reply(call("read_document", {"url": URL})),
            FINISH,
        )
        with mock.patch.object(research, "read_page", return_value="Full text " * 5):
            run = agent.run_research("LQMs")
        self.assertEqual(run.summary, "Enough evidence.")
        self.assertEqual([s.tool for s in run.steps], ["search_web", "read_document"])
        self.assertEqual([s.source for s in run.bundle.signals], ["web", "document"])
        self.assertEqual((run.input_tokens, run.output_tokens), (30, 15))
        self.assertIn("Enough evidence.", " ".join(run.bundle.notes))
        # The API needs the assistant turn kept before its tool results.
        history = self.api.create.call_args.kwargs["messages"]
        self.assertEqual([m["role"] for m in history], ["user", "assistant", "user", "assistant", "user"])

    def test_all_parallel_calls_answered_in_one_message(self):
        self.searches_return([HIT])
        self.script(
            reply(call("search_web", {"query": "a"}, "t1"), call("search_web", {"query": "b"}, "t2")),
            FINISH,
        )
        agent.run_research("x")
        results = self.last_results()
        self.assertEqual([r["tool_use_id"] for r in results], ["t1", "t2"])

    def test_duplicate_results_are_kept_once(self):
        self.searches_return([HIT])
        self.script(reply(call("search_web", {"query": "a"})), reply(call("search_web", {"query": "b"})), FINISH)
        self.assertEqual(len(agent.run_research("x").bundle.signals), 1)

    def test_cannot_open_a_url_it_never_found(self):
        self.script(reply(call("read_document", {"url": "http://evil.test/steal"})), FINISH)
        with mock.patch.object(research, "read_page") as read_page:
            run = agent.run_research("x")
        read_page.assert_not_called()
        self.assertTrue(self.last_results()[0]["is_error"])
        self.assertIn("wasn't in your search results", self.last_results()[0]["content"])
        self.assertEqual(len(run.bundle.errors), 1)

    def test_tool_failure_goes_back_to_claude(self):
        agent_search = mock.Mock(side_effect=RuntimeError("search is down"))
        with mock.patch.dict(agent._SEARCHES, {"search_web": agent_search}):
            self.script(reply(call("search_web", {"query": "a"})), FINISH)
            run = agent.run_research("x")
        self.assertTrue(self.last_results()[0]["is_error"])
        self.assertIn("search is down", self.last_results()[0]["content"])
        self.assertIn("search is down", run.steps[0].outcome)

    def test_tool_limit_is_enforced(self):
        self.searches_return([HIT])
        many = [call("search_web", {"query": str(i)}, f"t{i}") for i in range(agent.MAX_TOOL_CALLS + 3)]
        self.script(reply(*many), FINISH)
        search = agent._SEARCHES["search_web"]
        run = agent.run_research("x")
        self.assertEqual(search.call_count, agent.MAX_TOOL_CALLS)
        self.assertTrue(run.stopped_by_limit)
        self.assertIn("stopped at its limit", " ".join(run.bundle.notes))

    def test_turn_limit_ends_the_loop(self):
        self.searches_return([HIT])
        self.script(*[reply(call("search_web", {"query": str(i)})) for i in range(agent.MAX_TURNS)])
        with mock.patch.object(agent, "MAX_TOOL_CALLS", 100):
            run = agent.run_research("x")
        self.assertEqual(self.api.create.call_count, agent.MAX_TURNS)
        self.assertTrue(run.stopped_by_limit)

    def test_stopping_without_finish_counts_as_done(self):
        self.script(reply(SimpleNamespace(type="text", text="All done."), stop_reason="end_turn"))
        self.assertEqual(agent.run_research("x").summary, "All done.")

    def test_refusal_and_cutoff_raise(self):
        for stop_reason, message in (("refusal", "declined"), ("max_tokens", "token limit")):
            with self.subTest(stop_reason):
                self.script(reply(stop_reason=stop_reason))
                with self.assertRaisesRegex(llm_client.LLMError, message):
                    agent.run_research("x")

    def test_missing_key_fails_first(self):
        self.script()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(llm_client, "load_dotenv"):
            with self.assertRaisesRegex(RuntimeError, "ANTHROPIC_API_KEY is not set"):
                agent.run_research("x")
        self.api.create.assert_not_called()

    def test_no_evidence_means_no_classification(self):
        self.script(FINISH)
        with self.assertRaises(classify.NoEvidenceError):
            classify.classify_with_agent("x")
        self.assertEqual(self.api.create.call_count, 1)

    def test_full_path_classifies_gathered_evidence_and_lists_steps(self):
        self.searches_return([HIT])
        self.script(reply(call("search_web", {"query": "lqm"})), FINISH, tool_reply(CLASSIFICATION))
        result, dossier_md = classify.classify_with_agent("LQMs")
        self.assertIsInstance(result, ClassificationResult)
        self.assertEqual(result.subject, "LQMs")
        self.assertIn("## Research agent steps", dossier_md)
        self.assertIn("`search_web`: lqm", dossier_md)
        final = self.api.create.call_args.kwargs
        self.assertIn("A report", final["messages"][0]["content"])
        self.assertIn("Research agent", final["messages"][0]["content"])


class ReadPage(unittest.TestCase):
    def fake_get(self, status=200, content_type="text/html", body=b"<p>Hi</p>", headers=None, peer="93.184.216.34"):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.status_code = status
        response.is_redirect = status in (301, 302)
        response.headers = {"Content-Type": content_type, **(headers or {})}
        response.encoding = "utf-8"
        response.iter_content.return_value = [body]
        response.raise_for_status.side_effect = None if status < 400 else RuntimeError(str(status))
        response.raw._connection.sock.getpeername.return_value = (peer, 443)
        return response

    def session_get(self, **kwargs):
        """Patches the requests session read_page uses; returns a context giving its get mock."""
        get = mock.Mock(**kwargs)
        patcher = mock.patch.object(research.requests, "Session", return_value=mock.Mock(get=get))

        class Context:
            def __enter__(self_inner):
                patcher.start()
                return get

            def __exit__(self_inner, *exc):
                patcher.stop()

        return Context()

    def public(self):
        patcher = mock.patch.object(
            socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_extracts_visible_text_only(self):
        html = "<nav>menu</nav><script>evil()</script><h1>Title</h1><p>Body  text</p><style>x</style>"
        self.assertEqual(research.html_to_text(html), "Title\nBody text")

    def test_rejects_non_web_and_private_addresses(self):
        for url in ("file:///c:/secrets.txt", "ftp://example.com/x", "http://localhost/admin",
                    "http://127.0.0.1:8501/", "http://169.254.169.254/latest/meta-data",
                    "http://10.0.0.5/", "http://[::1]/"):
            with self.subTest(url), self.session_get() as get:
                with self.assertRaises(ValueError):
                    research.read_page(url)
                get.assert_not_called()

    def test_redirect_to_private_address_is_blocked(self):
        hop = self.fake_get(302, headers={"Location": "http://127.0.0.1/admin"})
        real_lookup = socket.getaddrinfo

        def lookup(host, port, *args, **kwargs):
            if host == "example.com":
                return [(2, 1, 6, "", ("93.184.216.34", 443))]
            return real_lookup(host, port, *args, **kwargs)

        with mock.patch.object(socket, "getaddrinfo", side_effect=lookup), \
                self.session_get(return_value=hop) as get:
            with self.assertRaisesRegex(ValueError, "private or local"):
                research.read_page("https://example.com/")
        self.assertEqual(get.call_count, 1)

    def test_rejects_pdf_and_redirect_loops(self):
        self.public()
        with self.session_get(return_value=self.fake_get(content_type="application/pdf")):
            with self.assertRaisesRegex(ValueError, "type of document"):
                research.read_page("https://example.com/a.pdf")
        loop = self.fake_get(302, headers={"Location": "https://example.com/again"})
        with self.session_get(return_value=loop):
            with self.assertRaisesRegex(ValueError, "redirected too many"):
                research.read_page("https://example.com/")

    def test_sec_refusal_explains_the_contact_setting(self):
        self.public()
        with self.session_get(return_value=self.fake_get(403)):
            with self.assertRaisesRegex(ValueError, "BOX3_CONTACT_EMAIL"):
                research.read_page("https://www.sec.gov/Archives/x.htm")


class ReadPageHardening(ReadPage):
    """From the security review."""

    def test_rebinding_to_a_private_address_is_caught_after_connecting(self):
        self.public()  # The first lookup says public...
        with self.session_get(return_value=self.fake_get(peer="127.0.0.1")):  # ...but the connection went local
            with self.assertRaisesRegex(ValueError, "private or local"):
                research.read_page("https://example.com/")

    def test_ipv4_inside_ipv6_is_unwrapped(self):
        for address in ("64:ff9b::7f00:1", "::ffff:127.0.0.1", "::ffff:10.0.0.1"):
            self.assertFalse(research._is_public(address), address)
        self.assertTrue(research._is_public("8.8.8.8"))

    def test_environment_proxies_are_ignored(self):
        self.public()
        with self.session_get(return_value=self.fake_get()):
            research.read_page("https://example.com/")
            self.assertFalse(research.requests.Session.return_value.trust_env)

    def test_slow_pages_are_cut_off(self):
        self.public()
        page = self.fake_get()
        page.iter_content.return_value = [b"<p>a</p>", b"<p>b</p>"]
        with self.session_get(return_value=page), mock.patch.object(research, "READ_DEADLINE_SECONDS", -1):
            with self.assertRaisesRegex(ValueError, "longer than"):
                research.read_page("https://example.com/")

    def test_contact_email_only_goes_to_sec_and_research_services(self):
        with mock.patch.dict(os.environ, {"BOX3_CONTACT_EMAIL": "me@x.test"}):
            self.assertNotIn("me@x.test", research.user_agent("https://random.example/page"))
            self.assertNotIn("me@x.test", research.user_agent("https://notsec.gov.example/page"))
            self.assertIn("me@x.test", research.user_agent("https://efts.sec.gov/LATEST/search"))
            self.assertIn("me@x.test", research.user_agent())

    def test_only_web_links_are_kept(self):
        self.assertEqual(research.safe_url("javascript:alert(1)"), "")
        self.assertEqual(research.safe_url("data:text/html,x"), "")
        self.assertEqual(research.safe_url("https://ok.example/a"), "https://ok.example/a")


if __name__ == "__main__":
    unittest.main()
