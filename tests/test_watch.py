"""Offline tests for watch mode: the watchlist, what counts as new, and confirmation."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from box3_advisor import advisor, watch
from box3_advisor.research import ResearchBundle, Signal


def research_run(*signals):
    return SimpleNamespace(bundle=ResearchBundle("x", list(signals)), input_tokens=10, output_tokens=5,
                           summary="", stopped_by_limit=False)


def report(subject="drones", **kw):
    data = {"subject": subject, "headline": "Nothing major.", "new_signals": [], "getting_stronger": [],
            "gone_quiet": [], "reassess": False}
    data.update(kw)
    return watch.WatchReport(**data)


class Watchlist(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "w.db"

    def test_add_list_remove_without_duplicates(self):
        first = watch.add_watch("drone inspection", "Box 3 bet", None, self.db)
        self.assertEqual(watch.add_watch("Drone Inspection", "", None, self.db), first)
        watch.add_watch("drone inspection", "", "biz1", self.db)
        self.assertEqual(len(watch.list_watches(self.db)), 2)
        self.assertEqual(len(watch.list_watches(self.db, "biz2")), 1)  # Only the general one
        watch.remove_watch(first, self.db)
        self.assertEqual([w["business_id"] for w in watch.list_watches(self.db)], ["biz1"])
        with self.assertRaises(ValueError):
            watch.add_watch("  ", db_path=self.db)

    def check(self, signals, counts, result):
        w = next(w for w in watch.list_watches(self.db) if w["subject"] == "drones")
        trend = Signal("openalex", "Trend", "Papers per year", "https://openalex.org/x")
        with mock.patch.object(watch.agent, "run_research", return_value=research_run(*signals)), \
             mock.patch.object(watch.research, "search_openalex_trend", return_value=(counts, trend)), \
             mock.patch.object(watch.llm_client, "call_claude", return_value=result) as claude:
            out = watch.check_watch(w, db_path=self.db)
        return out, claude.call_args

    def test_second_check_only_shows_what_is_new(self):
        watch.add_watch("drones", db_path=self.db)
        a = Signal("web", "Old story", "s", "https://a.test")
        b = Signal("web", "New story", "s", "https://b.test")
        first, call = self.check([a], {2025: 10}, report())
        self.assertTrue(first.first_check)
        self.assertIn("first check", call.args[1])
        second, call = self.check([a, b], {2025: 14}, report(headline="A new deployment."))
        self.assertFalse(second.first_check)
        prompt = call.args[1]
        self.assertIn("New items found now: 1", prompt)
        self.assertIn("New story", prompt)
        self.assertNotIn("Old story", prompt)
        self.assertIn("last time: {'2025': 10}", prompt)
        saved = watch.list_watches(self.db)[0]
        self.assertEqual(saved["last_report"].headline, "A new deployment.")
        self.assertEqual(len(saved["snapshot"]["seen"]), 2)

    def test_reports_must_cite_real_evidence(self):
        reg = watch.EvidenceRegistry()
        reg.add_signal(Signal("web", "x", "s", "https://x.test"))
        bad = report(new_signals=[{"signal": "s", "strength": "weak", "why_it_matters": "w", "citations": ["W5"]}])
        with self.assertRaisesRegex(ValueError, "W5"):
            watch._check_citations(bad, reg)


class AdvisorWatch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "w.db"
        env = mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"})
        env.start()
        self.addCleanup(env.stop)

    def turn(self, conv, text, *replies):
        api = mock.Mock()
        api.create.side_effect = list(replies)
        usage = SimpleNamespace(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        for r in replies:
            r.usage = usage
        return advisor.respond(conv, text, None, self.db, None, "m", SimpleNamespace(messages=api))

    def test_watching_needs_a_click(self):
        conv = advisor.Conversation()
        call = SimpleNamespace(type="tool_use", id="t1", name="watch_subject",
                               input={"subject": "drone inspection", "why": "Box 3 bet"})
        result = self.turn(conv, "Keep an eye on drones", SimpleNamespace(content=[call], stop_reason="tool_use"))
        self.assertEqual(result.ended_by, "confirmation")
        self.assertEqual(watch.list_watches(self.db), [])
        note = advisor.resolve_pending(conv, conv.pending[0]["id"], True, {"subject": "drone pipeline inspection"}, self.db)
        self.assertIn("watch drone pipeline inspection", note)
        self.assertEqual(watch.list_watches(self.db)[0]["subject"], "drone pipeline inspection")

    def test_check_watchlist_emits_report_cards(self):
        watch.add_watch("drones", db_path=self.db)
        conv = advisor.Conversation()
        events = []
        call = SimpleNamespace(type="tool_use", id="t1", name="check_watchlist", input={})
        done = SimpleNamespace(type="text", text="One new signal.")
        with mock.patch.object(watch, "check_watch", return_value=report(headline="New FAA rule.")):
            api = mock.Mock()
            usage = SimpleNamespace(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
            api.create.side_effect = [SimpleNamespace(content=[call], stop_reason="tool_use", usage=usage),
                                      SimpleNamespace(content=[done], stop_reason="end_turn", usage=usage)]
            advisor.respond(conv, "Check my watchlist", events.append, self.db, None, "m", SimpleNamespace(messages=api))
        cards = [e for e in events if e.get("card") == "watch"]
        self.assertEqual(cards[0]["report"]["headline"], "New FAA rule.")


if __name__ == "__main__":
    unittest.main()
