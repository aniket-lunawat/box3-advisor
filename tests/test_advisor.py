"""
Offline tests for the Advisor's loop, tools and confirmations. Claude is replaced
by a scripted client, so these test the agent's machinery, not its judgment.
"""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from box3_advisor import advisor, advisor_tools, control, store
from box3_advisor.business import BusinessProfile
from box3_advisor.research import ResearchBundle, Signal
from box3_advisor.schema import ClassificationResult
from tests.test_level3 import CLASSIFICATION

USAGE = SimpleNamespace(input_tokens=100, output_tokens=20, cache_creation_input_tokens=0, cache_read_input_tokens=0)
PROFILE_ARGS = {
    "name": "Armatech Associates", "industry": "Industrial inspection", "what_it_does": "Pipeline testing",
    "structure": "Four crews", "management_model": "Founder-led", "objectives": "Win renewals",
    "current_problem": "Slow reports", "value_drivers": ["Crew utilization"], "value_signoff": "CFO",
    "estimated_fields": ["value_signoff"],
}


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool(name, args, tool_id=None):
    return SimpleNamespace(type="tool_use", id=tool_id or f"t_{name}", name=name, input=args)


def reply(*blocks, stop="tool_use"):
    has_tool = any(b.type == "tool_use" for b in blocks)
    return SimpleNamespace(content=list(blocks), stop_reason=stop if has_tool else "end_turn", usage=USAGE)


class AdvisorTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "a.db"
        env = mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"})
        env.start()
        self.addCleanup(env.stop)

    def run_turn(self, conv, message, *replies, limits=None):
        self.api = mock.Mock()
        self.api.create.side_effect = list(replies)
        self.events = []
        client = SimpleNamespace(messages=self.api)
        return advisor.respond(conv, message, self.events.append, self.db, limits, "test-model", client)

    def tool_results(self, call_index):
        messages = self.api.create.call_args_list[call_index].kwargs["messages"]
        return messages[-1]["content"]

    def test_plain_answer_is_saved(self):
        conv = advisor.Conversation()
        result = self.run_turn(conv, "What is Box 2?", reply(text("Box 2 means retiring the past.")))
        self.assertEqual(result.ended_by, "answer")
        self.assertEqual(result.text, "Box 2 means retiring the past.")
        self.assertEqual([e["type"] for e in self.events], ["text", "text", "usage"])
        saved = store.get_conversation(conv.conversation_id, self.db)
        self.assertEqual(saved.messages, conv.messages)
        first = self.api.create.call_args.kwargs
        self.assertIn("No business is active.", first["messages"][0]["content"][0]["text"])
        self.assertEqual(first["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertIn("cache_control", first["tools"][-1])
        self.assertIn("cache_control", first["messages"][-1]["content"][-1])

    def test_tools_run_and_results_go_back(self):
        conv = advisor.Conversation()
        self.run_turn(
            conv, "How should a Box 3 team be managed?",
            reply(text("Let me plan and check the library."),
                  tool("update_plan", {"steps": [{"step": "Check the library", "status": "doing"}]}, "a"),
                  tool("search_library", {"query": "forget borrow learn"}, "b")),
            reply(text("Separate metrics and a protected budget (L1).")),
        )
        results = self.tool_results(1)
        self.assertEqual([r["tool_use_id"] for r in results], ["a", "b"])
        self.assertIn("[L1]", results[1]["content"])
        self.assertEqual(conv.plan[0]["step"], "Check the library")
        self.assertTrue(any(i.startswith("L") for i in conv.evidence.items))
        self.assertEqual([a["tool"] for a in conv.activity], ["update_plan", "search_library"])
        self.assertEqual(conv.activity[1]["why"], "Let me plan and check the library.")
        self.assertIn("plan", [e["type"] for e in self.events])

    def test_ask_user_ends_the_turn(self):
        conv = advisor.Conversation()
        result = self.run_turn(conv, "Help my business",
                               reply(tool("ask_user", {"question": "What does it do?", "options": ["Services", "Products"]})))
        self.assertEqual(result.ended_by, "question")
        self.assertEqual(self.api.create.call_count, 1)
        ask = next(e for e in self.events if e["type"] == "ask")
        self.assertEqual(ask["options"], ["Services", "Products"])
        # The tool result is still recorded, so the next turn's history is valid.
        self.assertEqual(conv.messages[-1]["content"][0]["type"], "tool_result")

    def test_profile_is_saved_only_after_the_user_confirms(self):
        conv = advisor.Conversation()
        result = self.run_turn(conv, "We're Armatech", reply(tool("propose_business_profile", PROFILE_ARGS)))
        self.assertEqual(result.ended_by, "confirmation")
        self.assertEqual(store.list_businesses(self.db), [])
        action = conv.open_pending()[0]

        note = advisor.resolve_pending(conv, action["id"], True, {"objectives": "Win the Permian renewal"}, self.db)
        self.assertIn("I confirmed", note)
        saved = store.get_business(conv.business_id, self.db)
        self.assertEqual(saved.objectives, "Win the Permian renewal")
        self.assertEqual(saved.status("value_signoff"), "estimated")
        self.assertEqual(saved.status("objectives"), "confirmed")
        with self.assertRaises(ValueError):
            advisor.resolve_pending(conv, action["id"], True, db_path=self.db)

    def test_declining_saves_nothing(self):
        conv = advisor.Conversation()
        self.run_turn(conv, "We're Armatech", reply(tool("propose_business_profile", PROFILE_ARGS)))
        note = advisor.resolve_pending(conv, conv.pending[0]["id"], False, db_path=self.db)
        self.assertIn("declined", note)
        self.assertEqual(store.list_businesses(self.db), [])
        self.assertIsNone(conv.business_id)

    def test_facts_need_confirmation_too(self):
        business_id = store.save_business(BusinessProfile(**{k: v for k, v in PROFILE_ARGS.items() if k != "estimated_fields"}), db_path=self.db)
        conv = advisor.Conversation(business_id=business_id)
        self.run_turn(conv, "Our CFO is Dana",
                      reply(tool("propose_fact", {"field": "value_chain_position", "value": "Specialist provider", "source": "user"})))
        self.assertEqual(store.get_business(business_id, self.db).value_chain_position, "")
        advisor.resolve_pending(conv, conv.pending[0]["id"], True, db_path=self.db)
        self.assertEqual(store.get_business(business_id, self.db).value_chain_position, "Specialist provider")

    def test_fixed_rules_refuse_out_of_order_steps(self):
        conv = advisor.Conversation()
        self.run_turn(conv, "Write the report", reply(tool("write_deep_dive", {})), reply(text("I need to classify first.")))
        result = self.tool_results(1)[0]
        self.assertTrue(result["is_error"])
        self.assertIn("Classify the subject first", result["content"])

    def test_limit_forces_a_final_summary_without_tools(self):
        conv = advisor.Conversation()
        result = self.run_turn(
            conv, "Research everything",
            reply(tool("search_library", {"query": "a"}, "1")),
            reply(tool("search_library", {"query": "b"}, "2")),
            reply(text("Here's what I found so far.")),
            limits=control.Limits(max_tool_calls=1),
        )
        self.assertEqual(result.ended_by, "limit")
        last = self.api.create.call_args_list[-1].kwargs
        self.assertEqual(last["tool_choice"], {"type": "none"})
        self.assertIn("app stopped tool use", last["messages"][-1]["content"][-1]["text"])
        self.assertTrue(any(e["type"] == "notice" for e in self.events))

    def test_private_details_never_reach_research(self):
        business_id = store.save_business(BusinessProfile(**{k: v for k, v in PROFILE_ARGS.items() if k != "estimated_fields"}), db_path=self.db)
        conv = advisor.Conversation(business_id=business_id)
        with mock.patch.object(advisor_tools.agent, "run_research") as research:
            self.run_turn(conv, "Research us",
                          reply(tool("research", {"subject": "Armatech Associates drones", "question": "q"})),
                          reply(text("I'll describe it generally instead.")))
        research.assert_not_called()
        self.assertIn("must stay private", self.tool_results(1)[0]["content"])

    def test_research_adds_evidence_and_counts_tokens(self):
        conv = advisor.Conversation()
        run = SimpleNamespace(
            bundle=ResearchBundle("drones", [Signal("web", "Drone study", "Drones cut costs", "https://d.test", "2026-01-01")]),
            summary="Found one study.", stopped_by_limit=False, input_tokens=5000, output_tokens=100,
        )
        with mock.patch.object(advisor_tools.agent, "run_research", return_value=run) as research:
            result = self.run_turn(conv, "Research drones",
                                   reply(tool("research", {"subject": "drone inspection", "question": "Is it adopted?"})),
                                   reply(text("Done (W1).")))
        self.assertEqual(research.call_args.kwargs["question"], "Is it adopted?")
        self.assertIn("[W1] Drone study", self.tool_results(1)[0]["content"])
        self.assertEqual(len(conv.signals), 1)
        self.assertGreaterEqual(result.budget["input"], 5000)

    def test_classify_sets_the_run_and_then_value_is_allowed(self):
        conv = advisor.Conversation(signals=[Signal("web", "x", "y", "https://x.test")])
        result = ClassificationResult(**{**CLASSIFICATION, "subject": "drones"})
        with mock.patch.object(advisor_tools, "classify_with_evidence", return_value=(result, "# d")):
            self.run_turn(conv, "Classify drones",
                          reply(tool("classify", {"subject": "drones", "kind": "aspirational"})),
                          reply(text("Box 3.")))
        self.assertEqual(conv.state.box, 3)
        self.assertEqual(conv.title, "drones")
        self.assertEqual(store.get_run(conv.state.run_id, self.db)["subject_kind"], "aspirational")
        self.assertIsNone(control.check_rules("score_value", conv.state))
        self.assertTrue(any(e.get("card") == "classification" for e in self.events))

    def test_old_tool_results_are_shortened(self):
        long = "x" * 2000
        messages = []
        for i in range(4):
            messages.append({"role": "user", "content": f"question {i}"})
            messages.append({"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "n", "input": {}}]})
            messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": long}]})
        compacted = advisor._compact(messages)
        self.assertIn("older result shortened", compacted[2]["content"][0]["content"])
        self.assertEqual(compacted[-1]["content"][0]["content"], long)
        self.assertEqual(messages[2]["content"][0]["content"], long)  # The original isn't changed.

    def test_conversations_round_trip_and_list(self):
        conv = advisor.Conversation(title="Drones")
        conv.evidence.add_signal(Signal("web", "A", "s", "https://a.test"))
        conv.state.run_id = "r1"
        store.save_conversation(conv, self.db)
        loaded = store.get_conversation(conv.conversation_id, self.db)
        self.assertEqual(loaded.evidence.get("W1").title, "A")
        self.assertEqual(loaded.state.run_id, "r1")
        self.assertEqual(store.list_conversations(self.db)[0]["title"], "Drones")
        store.delete_conversation(conv.conversation_id, self.db)
        self.assertEqual(store.list_conversations(self.db), [])

    def test_a_broken_tool_doesnt_end_the_conversation(self):
        conv = advisor.Conversation()
        with mock.patch.object(advisor_tools.library, "load_library", side_effect=KeyError("boom")):
            result = self.run_turn(conv, "Search", reply(tool("search_library", {"query": "x"})), reply(text("The library failed.")))
        self.assertEqual(result.ended_by, "answer")
        self.assertIn("failed unexpectedly", self.tool_results(1)[0]["content"])


if __name__ == "__main__":
    unittest.main()


class FailuresAcrossMessages(AdvisorTest):
    def test_a_failing_call_is_refused_in_later_messages_until_new_evidence(self):
        conv = advisor.Conversation()
        call = {"subject": "quantum sensing", "kind": "technology"}
        for _ in range(2):
            self.run_turn(conv, "Classify it", reply(tool("classify", call)), reply(text("No evidence yet.")))
        self.run_turn(conv, "Try again", reply(tool("classify", call)), reply(text("Still stuck.")))
        self.assertIn("failed twice", self.tool_results(1)[0]["content"])
        # New research evidence clears the record, so the same call is allowed again.
        run = SimpleNamespace(bundle=ResearchBundle("q", [Signal("web", "Study", "s", "https://q.test")]),
                              summary="", stopped_by_limit=False, input_tokens=1, output_tokens=1)
        with mock.patch.object(advisor_tools.agent, "run_research", return_value=run):
            self.run_turn(conv, "Research it", reply(tool("research", {"subject": "quantum sensing", "question": "q"})),
                          reply(text("Found one.")))
        self.assertEqual(conv.failures, {})
        self.assertEqual(advisor.Conversation.from_json(conv.to_json()).failures, {})


class InterruptedRuns(AdvisorTest):
    """A run cut off mid-tool left tool requests without results, and the API rejected every later message."""

    def dangling(self, n=6):
        return {"role": "assistant", "content": [{"type": "tool_use", "id": f"toolu_{i}", "name": "research", "input": {}}
                                                 for i in range(n)]}

    def test_repair_adds_missing_results_first(self):
        messages = [{"role": "user", "content": "go"}, self.dangling(2),
                    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "ok"}]}]
        self.assertEqual(advisor.repair_history(messages), 1)
        results = messages[2]["content"]
        self.assertEqual([b["tool_use_id"] for b in results], ["toolu_0", "toolu_1"])
        self.assertTrue(results[0]["is_error"])
        self.assertEqual(advisor.repair_history(messages), 0)  # Nothing left to repair

    def test_continue_after_an_interrupted_run_works(self):
        conv = advisor.Conversation()
        conv.messages = [{"role": "user", "content": "Investigate Reebok"}, self.dangling(6)]
        self.run_turn(conv, "Continue the investigation", reply(text("Picking up where I stopped.")))
        sent = self.api.create.call_args.kwargs["messages"]
        follow = sent[2]["content"]
        self.assertEqual([b["type"] for b in follow[:6]], ["tool_result"] * 6)
        self.assertEqual(follow[6]["type"], "text")
        self.assertIn("Continue the investigation", follow[6]["text"])
        self.assertEqual(len(sent), 3)  # user, assistant, then the repaired results with the new message
        self.assertTrue(any(e["type"] == "notice" and "interrupted" in e["text"] for e in self.events))
