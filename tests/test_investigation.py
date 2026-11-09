"""
Offline tests for the investigation orchestrator: its rules, task state, report
checks and trace. Claude is scripted here, so these test the machinery. The live
runs (scripts/evaluate_investigation.py) test the agent's judgment.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from box3_advisor import advisor, advisor_tools, intelligence_report as ir, investigation, store
from box3_advisor.research import ResearchBundle, Signal

USAGE = SimpleNamespace(input_tokens=10, output_tokens=5, cache_creation_input_tokens=0, cache_read_input_tokens=0)


def tool(name, args, tool_id=None):
    return SimpleNamespace(type="tool_use", id=tool_id or f"t_{name}", name=name, input=args)


def text(t):
    return SimpleNamespace(type="text", text=t)


def reply(*blocks):
    stop = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    return SimpleNamespace(content=list(blocks), stop_reason=stop, usage=USAGE)


def research_run(*signals):
    return SimpleNamespace(bundle=ResearchBundle("q", list(signals)), summary="Found it.", stopped_by_limit=False,
                           input_tokens=1, output_tokens=1)


SIGNALS = [Signal("web", "Merck annual report", "Merck makes Keytruda.", "https://merck.test/ar", "2026-02-01"),
           Signal("web", "Merck AI news", "Merck uses AI in drug discovery.", "https://merck.test/ai", "2026-05-01")]


class Rules(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "i.db"
        env = mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"})
        env.start()
        self.addCleanup(env.stop)
        self.conv = investigation.start("Merck")

    def turn(self, *replies, message="go"):
        self.api = mock.Mock()
        self.api.create.side_effect = list(replies)
        self.events = []
        return advisor.respond(self.conv, message, self.events.append, self.db, None, "m", SimpleNamespace(messages=self.api))

    def results(self, index):
        return self.api.create.call_args_list[index].kwargs["messages"][-1]["content"]

    def test_name_only_start_uses_investigation_mode(self):
        self.turn(reply(text("Done.")), message=investigation.opening_message("Merck"))
        first = self.api.create.call_args.kwargs
        self.assertIn("Strategic Intelligence Orchestrator", first["system"][0]["text"])
        names = {t["name"] for t in first["tools"]}
        self.assertIn("check_existing_adoption", names)
        self.assertNotIn("propose_business_profile", names)  # No forms in this mode
        self.assertIn("Target: Merck", first["messages"][0]["content"][-1]["text"])

    def test_findings_need_real_citations_for_facts(self):
        with mock.patch.object(advisor_tools.agent, "run_research", return_value=research_run(*SIGNALS)):
            self.turn(
                reply(tool("research", {"subject": "Merck", "question": "What does Merck do?"})),
                reply(tool("record_findings", {"findings": [
                    {"category": "business", "statement": "Merck makes Keytruda.", "claim_type": "verified_fact", "citations": ["W1"]},
                    {"category": "business", "statement": "Merck is the biggest.", "claim_type": "verified_fact", "citations": []},
                    {"category": "business", "statement": "Revenue is huge.", "claim_type": "verified_fact", "citations": ["W9"]},
                    {"category": "challenge", "statement": "Patent cliff ahead.", "claim_type": "hypothesis", "citations": []},
                ]})),
                reply(text("Recorded.")),
            )
        result = self.results(2)[0]["content"]
        self.assertIn("Recorded 2 findings: F1, F2", result)
        self.assertIn("needs citations", result)
        self.assertIn("unknown evidence IDs W9", result)
        self.assertEqual([f["claim_type"] for f in self.conv.task["findings"]], ["verified_fact", "hypothesis"])

    def test_adoption_must_be_checked_before_prioritizing(self):
        self.conv.evidence.add_signals(SIGNALS)
        self.conv.task["entity"] = {"canonical_name": "Merck & Co.", "kind": "company", "confidence": "high"}
        opp = {"title": "AI trial design", "box": 1, "business_problem": "Slow trials", "technology": "machine learning",
               "problem_importance": 5, "capability": 4, "feasibility": 3, "existing_adoption": "no_evidence_found",
               "impact": "high", "effort": "medium", "time_to_value": "1-2 years", "risks": "Data access",
               "citations": ["W1"]}
        self.turn(reply(tool("record_opportunities", {"opportunities": [opp]})),
                  reply(tool("decide_opportunities", {"decisions": [{"id": "OPP1", "decision": "prioritize", "reason": "Big"}]})),
                  reply(text("Need to check adoption.")))
        o = self.conv.task["opportunities"][0]
        self.assertEqual(o["quality"], 60)  # 5 x 4 x 3, computed in code
        self.assertEqual(o["existing_adoption"], "not_checked")  # Claimed without checking: downgraded
        self.assertIn("can't be prioritized", self.results(2)[0]["content"])
        self.assertEqual(o["decision"], "undecided")

        with mock.patch.object(advisor_tools.agent, "run_research", return_value=research_run(*SIGNALS)) as research:
            self.turn(reply(tool("check_existing_adoption", {"technology": "machine learning"})), reply(text("Checked.")))
        self.assertIn("Does Merck & Co. already use", research.call_args.kwargs["question"])
        self.assertEqual(self.conv.task["adoption_checked"], ["machine learning"])
        self.turn(reply(tool("record_opportunities", {"opportunities": [{**opp, "existing_adoption": "in_use"}]})),
                  reply(tool("decide_opportunities", {"decisions": [{"id": "OPP2", "decision": "prioritize", "reason": "Extend it"}]})),
                  reply(text("Prioritized.")))
        self.assertEqual(self.conv.task["opportunities"][1]["decision"], "prioritize")

    def test_report_waits_for_entity_findings_and_decisions(self):
        self.turn(reply(tool("write_intelligence_report", {})), reply(text("Not yet.")))
        self.assertIn("Identify the entity first", self.results(1)[0]["content"])
        self.conv.task["entity"] = {"canonical_name": "Merck & Co.", "kind": "company", "confidence": "high"}
        self.conv.task["findings"] = [{"id": f"F{i}"} for i in range(3)]
        self.conv.task["opportunities"] = [{"id": "OPP1", "title": "x", "quality": 8, "existing_adoption": "not_checked", "decision": "undecided"}]
        self.turn(reply(tool("write_intelligence_report", {})), reply(text("Not yet.")))
        self.assertIn("Decide every opportunity first", self.results(1)[0]["content"])

    def test_confidential_context_never_reaches_a_search(self):
        conv = investigation.start("Acme", "Our secret Project Falcon launch in Ohio next spring is confidential.")
        self.conv = conv
        with mock.patch.object(advisor_tools.agent, "run_research") as research:
            self.turn(reply(tool("research", {"subject": "secret Project Falcon launch in Ohio", "question": "q"})),
                      reply(text("Searching generally instead.")))
        research.assert_not_called()
        self.assertIn("private detail", self.results(1)[0]["content"])
        self.assertEqual(conv.evidence.get("U1").title, "Business context you supplied")

    def test_task_state_survives_saving_and_shows_in_the_next_message(self):
        self.conv.task["entity"] = {"canonical_name": "Merck & Co.", "kind": "company", "confidence": "high"}
        self.conv.task["gaps"] = [{"id": "G1", "gap": "No R&D spend found", "status": "open"}]
        store.save_conversation(self.conv, self.db)
        loaded = store.get_conversation(self.conv.conversation_id, self.db)
        self.assertEqual(loaded.mode, "investigation")
        self.conv = loaded
        self.turn(reply(text("ok")))
        note = self.api.create.call_args.kwargs["messages"][-2]["content"][-1]["text"] if False else \
            self.api.create.call_args.kwargs["messages"][-1]["content"][-1]["text"]
        self.assertIn("Entity: Merck & Co. (company, high confidence)", note)
        self.assertIn("G1 No R&D spend found", note)


def claim(t="Merck makes Keytruda.", kind="verified_fact", cites=("W1",)):
    return {"text": t, "claim_type": kind, "citations": list(cites)}


def report_data(**over):
    data = {
        "brief": {"entity_name": "Merck & Co.", "entity_kind": "company", "overview": claim(), "current_position": [claim()],
                  "challenges": [claim("Keytruda loses exclusivity.", "interpretation")], "business_model": [claim()],
                  "products_and_operations": [claim()], "customers_and_markets": [claim()], "competitors": [claim()],
                  "financial_snapshot": [], "priorities": ["Extend AI in discovery"]},
        "technology": {"technologies": [{"name": "Machine learning", "maturity": "growing", "existing_adoption": "in_use",
                                         "relevance": claim("Merck uses AI in discovery.", cites=("W2",)), "limitations": "Data."}],
                       "opportunity_map": {"box_1": ["Faster trials"], "box_2": [], "box_3": []}},
        "recommendations": {"recommendations": [{
            "rank": 1, "opportunity_id": "OPP1", "title": "Scale AI trial design", "box": 1,
            "business_problem": claim("Trials are slow.", "interpretation"), "technology": "Machine learning",
            "rationale": claim("Merck already uses AI.", cites=("W2",)), "expected_benefits": "Estimate: faster trials.",
            "feasibility": "medium", "risks": ["Data"], "confidence": "medium"}],
            "rejected": [], "no_major_investment": False, "no_investment_reason": ""},
        "blueprints": [{"recommendation_rank": 1, **{k: "x" for k in (
            "what", "why", "where", "how_it_works", "when", "who", "cost", "benefit", "risk", "infrastructure",
            "data_requirements", "integration", "skills", "pilot_design", "testing", "deployment", "scaling")},
            "build_buy_partner": {"choice": "partner", "reason": "Skills"}, "assumptions": ["Has a data lake"]}],
        "closing": {"roadmap": [{"phase": p, "milestones": ["m"], "owner": "o", "dependencies": "d", "success_metrics": "s",
                                 "risks": "r", "go_no_go": "g"} for p in ir.ROADMAP_PHASES],
                    "outlook": [{"horizon": h, "scenario": "Forecast."} for h in ("1_year", "3_years", "5_years")],
                    "limitations": ["Internal data unknown."], "final_recommendation": "Start a pilot."},
    }
    data.update(over)
    return data


def registry():
    reg = advisor.EvidenceRegistry()
    reg.add_signals(SIGNALS)
    return reg


TASK = {"opportunities": [{"id": "OPP1", "decision": "prioritize", "existing_adoption": "in_use", "technology": "ML"}]}


class ReportChecks(unittest.TestCase):
    def test_clean_report_passes_code_checks(self):
        report = ir.IntelligenceReport(**report_data())
        self.assertEqual(ir.code_checks(report, registry(), TASK), [])

    def test_code_checks_catch_unchecked_and_unprioritized_recommendations(self):
        report = ir.IntelligenceReport(**report_data())
        issues = " | ".join(ir.code_checks(report, registry(), {"opportunities": [
            {"id": "OPP1", "decision": "reject", "existing_adoption": "in_use", "technology": "ML"}]}))
        self.assertIn("wasn't prioritized", issues)
        issues = " | ".join(ir.code_checks(report, registry(), {"opportunities": [
            {"id": "OPP1", "decision": "prioritize", "existing_adoption": "not_checked", "technology": "ML"}]}))
        self.assertIn("without checking whether it's already in use", issues)

    def test_code_checks_catch_uncited_facts_and_missing_blueprints(self):
        data = report_data(blueprints=[])
        data["brief"]["overview"] = claim(cites=())
        issues = " | ".join(ir.code_checks(ir.IntelligenceReport(**data), registry(), TASK))
        self.assertIn("overview is a verified_fact with no citation", issues)
        self.assertIn("Recommendation 1 has no implementation blueprint", issues)

    def test_only_facts_and_interpretations_go_to_the_claim_checker(self):
        data = report_data()
        data["brief"]["current_position"] = [claim("Might grow.", "hypothesis", ())]
        prompt, ids = ir._claims_prompt(ir.IntelligenceReport(**data), registry())
        self.assertNotIn("current_position_1", ids)
        self.assertIn("overview", ids)
        self.assertIn("Merck makes Keytruda.", prompt)

    def test_problems_route_by_structured_fields_not_prose(self):
        check = ir.ReportCheckResult(
            code_issues=["[blueprints] Recommendation 1 has no implementation blueprint.",
                         "[all] Cites evidence that doesn't exist: W9."],
            verdicts=[ir.ClaimVerdict(claim_id="overview", verdict="not_supported", note="No.")],
            issues=[ir.ReportIssue(kind="benchmark_misuse", severity="blocking", target="recommendation_1_rationale",
                                   problem="The financial figures aren't labelled.", fix="Label them.")],
        )
        grouped = ir.route_problems(check)
        self.assertTrue(any("overview" in p for p in grouped["brief"]))
        self.assertTrue(any("no implementation blueprint" in p for p in grouped["blueprints"]))
        # "financial" in the prose doesn't send it to the brief: its target says recommendations.
        self.assertTrue(any("financial figures" in p for p in grouped["recommendations"]))
        self.assertFalse(any("financial figures" in p for p in grouped["brief"]))
        # A problem that can't be placed goes to every part.
        self.assertEqual(set(grouped), set(ir.ALL_PARTS))

    def test_markdown_labels_claim_types_and_lists_sources(self):
        md = ir.to_markdown(ir.IntelligenceReport(**report_data()), registry())
        self.assertIn("_[Verified fact: W1]_", md)
        self.assertIn("_[Interpretation: W1]_", md)
        self.assertIn("Assumptions (proposed design, not verified):** Has a data lake", md)
        self.assertIn("**W1** Merck annual report", md)

    def test_part_schemas_are_strict_compatible(self):
        from box3_advisor import llm_client

        for schema in (ir.BriefPart, ir.TechnologyPart, ir.RecommendationsPart, ir.BlueprintPart, ir.ClosingPart):
            text_ = json.dumps(llm_client.strict_schema(schema))
            self.assertNotIn('"minimum"', text_)

    def test_report_is_saved_with_task_and_evidence(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            db = Path(folder) / "r.db"
            report = ir.IntelligenceReport(**report_data())
            report_id = store.save_intelligence_report(ir.CheckedReport(report, ir.ReportCheckResult(), 1), registry(), TASK, "c1", db)
            saved = store.get_intelligence_report(report_id, db)
            self.assertEqual(saved["report"], report)
            self.assertEqual(store.list_intelligence_reports(db, "merck")[0]["summary"], "1. Scale AI trial design")


class Trace(unittest.TestCase):
    def test_trace_comes_from_events_and_marks_replans(self):
        conv = investigation.start("Merck")
        conv.events = [
            {"type": "text", "role": "user", "text": "Investigate Merck"},
            {"type": "plan", "steps": [{"step": "Identify", "status": "doing"}, {"step": "Research", "status": "todo"}]},
            {"type": "step", "tool": "identify_entity", "target": "", "outcome": "Identified", "ok": True, "why": "Name is ambiguous"},
            {"type": "card", "card": "entity", "entity": {"canonical_name": "Merck & Co.", "kind": "company", "confidence": "medium",
                                                       "alternatives": ["Merck KGaA"]}},
            {"type": "plan", "steps": [{"step": "Identify", "status": "done"}, {"step": "Check Merck KGaA confusion", "status": "todo"}]},
            {"type": "step", "tool": "research · search_web", "target": "Merck", "outcome": "Failed: down", "ok": False},
        ]
        md = investigation.trace_markdown(conv)
        self.assertIn("**PLAN:**", md)
        self.assertIn("**REPLAN:**", md)
        self.assertIn("added: Check Merck KGaA confusion", md)
        self.assertIn("why: Name is ambiguous", md)
        self.assertIn("alternatives: Merck KGaA", md)
        self.assertIn("FAILED", md)


if __name__ == "__main__":
    unittest.main()


class GateFixes(unittest.TestCase):
    """Fixes from the first live Merck run."""

    def test_adoption_matching_uses_shared_key_words(self):
        task = {"adoption_checked": ["generative AI in clinical development and regulatory documentation",
                                     "AI for clinical trial operations"]}
        self.assertTrue(investigation._was_checked(task, "Generative AI for regulatory documentation"))
        self.assertTrue(investigation._was_checked(task, "clinical trial site selection AI"))
        self.assertFalse(investigation._was_checked(task, "predictive maintenance"))
        self.assertFalse(investigation._was_checked(task, "machine learning"))

    def test_replacing_an_opportunity_supersedes_it(self):
        conv = investigation.start("Merck")
        conv.evidence.add_signals(SIGNALS)
        ctx = advisor_tools.ToolContext(conv, investigation.Controller(), lambda e: None)
        base = {"title": "AI trials", "box": 1, "business_problem": "Slow", "technology": "ML", "problem_importance": 4,
                "capability": 4, "feasibility": 4, "existing_adoption": "not_checked", "impact": "high", "effort": "low",
                "time_to_value": "1 year", "risks": "r", "citations": ["W1"]}
        investigation.record_opportunities(ctx, {"opportunities": [base]})
        investigation.record_opportunities(ctx, {"opportunities": [{**base, "replaces": "OPP1"}]})
        first, second = conv.task["opportunities"]
        self.assertEqual((first["decision"], first["decision_reason"]), ("reject", "Superseded by OPP2."))
        self.assertEqual(second["decision"], "undecided")

    def test_activity_target_summarizes_list_inputs(self):
        c = investigation.Controller()
        c.record("record_findings", {"findings": [{}, {}, {}]}, "ok")
        c.record("check_existing_adoption", {"technology": "digital twins"}, "ok")
        self.assertEqual([e.target for e in c.log], ["3 findings", "digital twins"])

    def test_markdown_marks_flagged_claims(self):
        report = ir.IntelligenceReport(**report_data())
        check = ir.ReportCheckResult(verdicts=[ir.ClaimVerdict(claim_id="overview", verdict="not_supported", note="No.")])
        md = ir.to_markdown(report, registry(), check)
        self.assertIn("FLAGGED: not supported by its sources", md)


class ReviewFixes(unittest.TestCase):
    """From the code and security reviews."""

    def setUp(self):
        self.conv = investigation.start("Merck")
        self.conv.evidence.add_signals(SIGNALS)
        self.ctx = advisor_tools.ToolContext(self.conv, investigation.Controller(failures=self.conv.failures), lambda e: None)

    def test_not_ready_refusals_dont_lock_the_report_out(self):
        for _ in range(3):
            result = advisor_tools.execute(self.ctx, "write_intelligence_report", {}, "", investigation.HANDLERS)
            self.assertIn("Identify the entity first", result.text)
        self.assertEqual(self.conv.failures, {})
        self.assertEqual(self.conv.task["report_writes"], 0)

    def test_limit_refusals_arent_strikes(self):
        controller = investigation.Controller(investigation.Limits(max_tool_calls=0), failures=self.conv.failures)
        ctx = advisor_tools.ToolContext(self.conv, controller, lambda e: None)
        advisor_tools.execute(ctx, "search_library", {"query": "x"}, "", investigation.HANDLERS)
        self.assertEqual(self.conv.failures, {})

    def test_adoption_matching_negatives(self):
        for checked, tech in (("AI", "Predictive maintenance"), ("predictive maintenance", "predictive pricing"),
                              ("generative AI", "generative design"), ("computer vision quality inspection", "quality")):
            with self.subTest(tech):
                self.assertFalse(investigation._was_checked({"adoption_checked": [checked]}, tech))
        self.assertTrue(investigation._was_checked({"adoption_checked": ["AI for clinical trial operations"]},
                                                   "AI for trial operations: site selection, patient matching"))

    def test_non_id_citations_are_rejected(self):
        result = investigation.record_findings(self.ctx, {"findings": [
            {"category": "business", "statement": "Big.", "claim_type": "verified_fact", "citations": ["N/A"]},
            {"category": "business", "statement": "Also big.", "claim_type": "verified_fact", "citations": ["see above"]},
            {"category": "business", "statement": "Keytruda.", "claim_type": "verified_fact", "citations": ["W1"]},
        ]})
        self.assertIn("Recorded 1 findings", result.text)
        self.assertIn("N/A", result.text)
        data = report_data()
        data["brief"]["overview"] = claim(cites=("N/A",))
        issues = " | ".join(ir.code_checks(ir.IntelligenceReport(**data), registry(), TASK))
        self.assertIn("aren't evidence IDs: N/A", issues)

    def test_rewritten_recommendations_refresh_everything_in_order(self):
        report = ir.IntelligenceReport(**report_data())
        written = []

        def fake_write(name, context, done, registry_, issues=None, extra="", model=None, usage=None):
            written.append(name)
            if name == "blueprint":
                self.assertNotIn("previous_version", done)  # Old blueprints may describe other ideas now
                return ir.BlueprintPart(blueprint=ir.Blueprint(**report_data()["blueprints"][0]))
            schema = {"brief": ir.BriefPart, "technology": ir.TechnologyPart, "recommendations": ir.RecommendationsPart,
                      "closing": ir.ClosingPart}[name]
            return schema.model_validate(report.model_dump()[name])

        with mock.patch.object(ir, "write_part", side_effect=fake_write), mock.patch.object(ir, "build_context", return_value="ctx"):
            ir.write_report(TASK, registry(), previous=report, issues_by_part={"recommendations": ["x"]})
        self.assertEqual(written, ["recommendations", "brief", "technology", "blueprint", "closing"])


class SmallReviewFixes(unittest.TestCase):
    def test_replacing_a_prioritized_opportunity_supersedes_it(self):
        conv = investigation.start("Merck")
        conv.evidence.add_signals(SIGNALS)
        conv.task["adoption_checked"] = ["machine learning"]
        ctx = advisor_tools.ToolContext(conv, investigation.Controller(), lambda e: None)
        base = {"title": "AI trials", "box": 1, "business_problem": "Slow", "technology": "machine learning",
                "problem_importance": 4, "capability": 4, "feasibility": 4, "existing_adoption": "in_use", "impact": "high",
                "effort": "low", "time_to_value": "1 year", "risks": "r", "citations": ["W1"]}
        investigation.record_opportunities(ctx, {"opportunities": [base]})
        investigation.decide_opportunities(ctx, {"decisions": [{"id": "OPP1", "decision": "prioritize", "reason": "Big"}]})
        investigation.record_opportunities(ctx, {"opportunities": [{**base, "replaces": "OPP1"}]})
        old = conv.task["opportunities"][0]
        self.assertEqual((old["decision"], old["superseded_by"]), ("reject", "OPP2"))
        result = investigation.decide_opportunities(ctx, {"decisions": [{"id": "OPP1", "decision": "prioritize", "reason": "x"}]})
        self.assertIn("replaced by OPP2", result.text)
        self.assertTrue(investigation.is_superseded(old))


class TruncatedReplies(unittest.TestCase):
    def test_tool_calls_in_a_cut_off_reply_arent_run(self):
        conv = investigation.start("Merck")
        cut = SimpleNamespace(content=[tool("search_library", {"query": "x"})], stop_reason="max_tokens", usage=USAGE)
        done = reply(text("Retrying with less."))
        api = mock.Mock()
        api.create.side_effect = [cut, done]
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}), \
             mock.patch.object(advisor_tools.library, "load_library") as library:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                advisor.respond(conv, "go", None, Path(folder) / "t.db", None, "m", SimpleNamespace(messages=api))
        library.assert_not_called()
        result = api.create.call_args.kwargs["messages"][-1]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertIn("cut off", result["content"])
