"""Offline tests for the deep-dive writer, the checker and the revision loop."""

import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from box3_advisor import checker, deep_dive, finance, llm_client, store
from box3_advisor.evidence import EvidenceRegistry
from box3_advisor.research import Signal
from box3_advisor.schema import ClassificationResult
from box3_advisor.value import ValueScore
from tests.test_level3 import CLASSIFICATION
from tests.test_value import score_data


def change(**overrides):
    data = {
        "what": "Sell drone inspection reports as a subscription.", "why": "Operators want continuous data.",
        "how": "Pilot with two operators.", "owner": "Head of operations", "first_step": "Call two operators.",
        "box": 3, "value_driver": "Recurring revenue", "income_statement_line": "new_revenue",
        "expected_size": "5-10% of revenue in year 2", "metric": "Subscription revenue", "baseline": "0",
        "signoff": "CFO", "effort": "medium", "impact": "high", "citations": ["W1"],
    }
    data.update(overrides)
    return data


def report_data(**overrides):
    cite = ["W1"]
    data = {
        "subject": "Drone inspection subscription", "overall_box": 3,
        "framing": {"framework": "Box 3", "why": "New service.", "pushback": ""},
        "current_state": {"summary": "Drones are used for pipeline inspection.", "lifecycle_stage": "growing", "citations": cite},
        "outlook": [{"horizon": h, "outlook": "More use.", "citations": cite} for h in deep_dive.HORIZONS],
        "weak_signals": [{"signal": "Operators trial drones.", "strength": "moderate", "citations": cite}],
        "threats": [{"threat": "Vendors sell it too.", "citations": cite}],
        "box_mix": {"box_1": "", "box_2": "", "box_3": "The subscription."},
        "changes": [change()],
        "value_traps_avoided": [{"idea": "A drone data dashboard", "trap": "visuals_without_decisions", "why": "No decision changes."}],
        "phases": [{"phase": p, "duration": "6 weeks", "milestones": ["m"], "kill_criteria": "k"} for p in deep_dive.PHASES],
        "risks": [{"risk": "Regulation.", "warning_sign": "New rules.", "mitigation": "Track them.", "citations": cite}],
        "assumptions": [{"assumption": "Operators will pay.", "status": "estimated", "citations": []}],
        "change_our_mind": ["Operators refuse to pay."], "open_questions": [],
    }
    data.update(overrides)
    return data


def registry():
    reg = EvidenceRegistry()
    reg.add_signal(Signal("web", "Drone inspections grow", "Operators use drones for pipelines.", "https://a.test", "2026-03-01"))
    reg.add_signal(Signal("web", "Old survey", "Drones were rare.", "https://b.test", "2018-01-01"))
    return reg


def parts(report):
    return [part.model_dump() for part in deep_dive.split_report(report).values()]


def all_supported(report):
    return {
        "verdicts": [{"claim_id": c, "verdict": "supported", "note": "ok"} for c, _, _ in report.claims()],
        "issues": [],
    }


class Schema(unittest.TestCase):
    def test_valid_report_and_section_order(self):
        report = deep_dive.DeepDive(**report_data())
        self.assertTrue(report.changes[0].ready)
        with self.assertRaisesRegex(ValueError, "outlook"):
            deep_dive.DeepDive(**report_data(outlook=list(reversed(report_data()["outlook"]))))
        with self.assertRaisesRegex(ValueError, "phases"):
            deep_dive.DeepDive(**report_data(phases=report_data()["phases"][:3]))

    def test_unanchored_changes_are_not_ready(self):
        c = deep_dive.Change(**change(baseline="unknown", signoff=" ", income_statement_line="unknown"))
        self.assertFalse(c.ready)
        self.assertEqual(c.missing_anchors(), ["income-statement line", "baseline", "sign-off"])

    def test_claims_cover_every_cited_section(self):
        ids = [c for c, _, _ in deep_dive.DeepDive(**report_data()).claims()]
        self.assertEqual(ids[:4], ["current_state", "outlook_1_year", "outlook_3_years", "outlook_5_years"])
        self.assertIn("change_1", ids)
        self.assertIn("risk_1", ids)

    def test_inline_citations_count(self):
        report = deep_dive.DeepDive(**report_data(framing={"framework": "Box 3", "why": "See W7.", "pushback": ""}))
        self.assertIn("W7", report.all_citations())

    def test_schema_works_as_a_strict_tool(self):
        text = json.dumps(llm_client.strict_schema(deep_dive.DeepDive))
        self.assertIn("scale_up_change_management", text)
        self.assertNotIn('"minimum"', text)

    def test_writer_input_has_everything(self):
        model = finance.build_model(finance.FinancialAssumptions(upfront_cost=100, annual_running_cost=0, annual_benefit_at_full_scale=60))
        text = deep_dive.build_writer_input(
            "Drones", ClassificationResult(**CLASSIFICATION), ValueScore(**score_data()), registry(),
            financial_model=model, focus="What should we change first?",
        )
        for expected in ("Box 3", "Value 8/125", "[W1] Drone inspections grow", "Base NPV", "What should we change first?",
                         "No business is given"):
            self.assertIn(expected, text)


class CodeChecks(unittest.TestCase):
    CLASS = ClassificationResult(**CLASSIFICATION)  # Box 3

    def test_clean_report_passes(self):
        issues = checker.code_checks(deep_dive.DeepDive(**report_data()), registry(), self.CLASS, today=date(2026, 11, 1))
        self.assertEqual(issues, [])

    def test_catches_each_problem(self):
        bad = deep_dive.DeepDive(**report_data(
            overall_box=1,
            current_state={"summary": "Drones are rare.", "lifecycle_stage": "emerging", "citations": ["W2", "W9"]},
            changes=[change(citations=[])],
            risks=[{"risk": "r", "warning_sign": "w", "mitigation": "m", "citations": []}],
        ))
        issues = " | ".join(checker.code_checks(bad, registry(), self.CLASS, today=date(2026, 11, 1)))
        self.assertIn("doesn't exist: W9", issues)
        self.assertIn("says Box 1, but the classification is Box 3", issues)
        self.assertIn("change_1 has no citations", issues)
        self.assertIn("risk_1 has no citations", issues)
        self.assertIn("W2 from 2018", issues)

    def test_old_source_is_fine_when_the_report_says_how_old(self):
        ok = deep_dive.DeepDive(**report_data(current_state={
            "summary": "A 2018 survey found drones were rare.", "lifecycle_stage": "emerging", "citations": ["W2"]}))
        self.assertEqual(checker.code_checks(ok, registry(), self.CLASS, today=date(2026, 11, 1)), [])

    def test_npv_must_match_the_financial_model(self):
        model = finance.build_model(finance.FinancialAssumptions(
            upfront_cost=100_000, annual_running_cost=0, annual_benefit_at_full_scale=60_000, years=3, ramp_up_years=1, discount_rate=0))
        # Base NPV is -100,000 + 3 x 60,000 = 80,000.
        right = deep_dive.DeepDive(**report_data(open_questions=["Base NPV is 80,000 USD on these numbers."]))
        wrong = deep_dive.DeepDive(**report_data(open_questions=["The NPV of 250,000 looks good."]))
        self.assertEqual(checker.code_checks(right, registry(), self.CLASS, model, date(2026, 11, 1)), [])
        self.assertIn("NPV of 250,000", " ".join(checker.code_checks(wrong, registry(), self.CLASS, model, date(2026, 11, 1))))


def response(payload):
    return SimpleNamespace(stop_reason="tool_use", usage=SimpleNamespace(input_tokens=10, output_tokens=5),
                           content=[SimpleNamespace(type="tool_use", input=payload)])


class Loop(unittest.TestCase):
    def run_loop(self, *payloads, max_revisions=2):
        api = mock.Mock()
        api.create.side_effect = [response(p) for p in payloads]
        usage, progress = [], []
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}), \
             mock.patch.object(llm_client.anthropic, "Anthropic", return_value=SimpleNamespace(messages=api)):
            result = checker.write_checked_deep_dive(
                "writer input", registry(), ClassificationResult(**CLASSIFICATION), "Drones",
                max_revisions=max_revisions, usage=usage, on_progress=progress.append,
            )
        return result, api, usage, progress

    def test_passes_first_time(self):
        report = deep_dive.DeepDive(**report_data())
        result, api, usage, progress = self.run_loop(*parts(report), all_supported(report))
        self.assertTrue(result.check.passed)
        self.assertEqual(result.rounds, 1)
        self.assertEqual(result.report, report.model_copy(update={"subject": "Drones"}))
        self.assertEqual(len(usage), 4)
        self.assertEqual(progress, ["Writing the first draft", "Checking draft 1"])
        # Each part is its own strict schema, and later parts see the earlier ones.
        schemas = [c.kwargs["tools"][0] for c in api.create.call_args_list[:3]]
        self.assertTrue(all(s["strict"] for s in schemas))
        self.assertIn("overall_box", json.dumps(schemas[0]["input_schema"]))
        self.assertIn("value_traps_avoided", json.dumps(schemas[1]["input_schema"]))
        self.assertIn("kill_criteria", json.dumps(schemas[2]["input_schema"]))
        third = api.create.call_args_list[2].kwargs["messages"][0]["content"]
        self.assertIn("Parts of the report written so far", third)
        self.assertIn("Sell drone inspection reports", third)

    def test_revises_only_the_parts_with_problems(self):
        draft = deep_dive.DeepDive(**report_data())
        verdicts = all_supported(draft)
        verdicts["verdicts"][0] = {"claim_id": "current_state", "verdict": "not_supported", "note": "W1 doesn't say that."}
        verdicts["issues"] = [{"kind": "value_trap", "severity": "blocking", "target": "change_1", "problem": "It's a dashboard.", "fix": "Drop it."}]
        situation, changes, _ = parts(draft)
        result, api, _, _ = self.run_loop(*parts(draft), verdicts, situation, changes, all_supported(draft))
        self.assertTrue(result.check.passed)
        self.assertEqual(result.rounds, 2)
        self.assertEqual(api.create.call_count, 7)  # 3 parts, check, 2 revised parts, check
        revision_prompt = api.create.call_args_list[4].kwargs["messages"][0]["content"]
        self.assertIn("current_state: Not supported. W1 doesn't say that.", revision_prompt)
        self.assertIn("change_1 (value trap): It's a dashboard.", revision_prompt)
        self.assertEqual(len(result.history), 2)

    def test_flags_what_is_left_after_the_last_round(self):
        draft = deep_dive.DeepDive(**report_data())
        bad = all_supported(draft)
        bad["issues"] = [{"kind": "generic", "severity": "blocking", "target": "change_1", "problem": "Fits anyone.", "fix": "Be specific."}]
        result, api, _, _ = self.run_loop(*parts(draft), bad, parts(draft)[1], bad, max_revisions=1)
        self.assertTrue(result.flagged)
        self.assertEqual(result.rounds, 2)
        self.assertEqual(api.create.call_count, 6)

    def test_checker_must_cover_every_claim(self):
        draft = deep_dive.DeepDive(**report_data())
        partial = all_supported(draft)
        partial["verdicts"] = partial["verdicts"][:2]
        result, api, _, _ = self.run_loop(*parts(draft), partial, all_supported(draft))
        self.assertTrue(result.check.passed)
        retry = api.create.call_args_list[4].kwargs["messages"][0]["content"]
        self.assertIn("Give exactly one verdict per claim id", retry)

    def test_checker_sees_the_cited_excerpts(self):
        draft = deep_dive.DeepDive(**report_data())
        _, api, _, _ = self.run_loop(*parts(draft), all_supported(draft))
        prompt = api.create.call_args_list[3].kwargs["messages"][0]["content"]
        self.assertIn("### current_state", prompt)
        self.assertIn("Operators use drones for pipelines.", prompt)
        self.assertIn("Copycat use case", api.create.call_args_list[3].kwargs["system"])

    def test_a_part_citing_unknown_evidence_is_retried(self):
        draft = deep_dive.DeepDive(**report_data())
        situation, changes, plan = parts(draft)
        bad_changes = json.loads(json.dumps(changes))
        bad_changes["changes"][0]["citations"] = ["W42"]
        result, api, _, _ = self.run_loop(situation, bad_changes, changes, plan, all_supported(draft))
        self.assertTrue(result.check.passed)
        self.assertIn("W42", api.create.call_args_list[2].kwargs["messages"][0]["content"])


class Parts(unittest.TestCase):
    def test_problems_map_to_parts(self):
        self.assertEqual(deep_dive.parts_for_problems(["current_state: Not supported."]), ["situation"])
        self.assertEqual(deep_dive.parts_for_problems(["change_2 has no citations."]), ["changes"])
        self.assertEqual(deep_dive.parts_for_problems(["risk_1 has no citations.", "framing (framing): x"]),
                         ["situation", "plan"])
        self.assertEqual(deep_dive.parts_for_problems(["Something unplaceable."]), list(deep_dive.PARTS))

    def test_split_and_join_round_trip(self):
        report = deep_dive.DeepDive(**report_data())
        self.assertEqual(deep_dive.join_parts(report.subject, deep_dive.split_report(report)), report)

    def test_full_report_is_never_sent_as_one_schema(self):
        # The combined schema is too large for strict mode on the live API.
        for part in deep_dive.PARTS.values():
            self.assertLess(len(json.dumps(llm_client.strict_schema(part))),
                            len(json.dumps(llm_client.strict_schema(deep_dive.DeepDive))))


class Saving(unittest.TestCase):
    def test_saved_with_check_and_evidence(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            db = Path(folder) / "t.db"
            run_id = store.save_classification(ClassificationResult(**CLASSIFICATION), db_path=db)
            report = deep_dive.DeepDive(**report_data())
            check = checker.CheckResult(verdicts=[checker.ClaimVerdict(claim_id="current_state", verdict="supported", note="ok")])
            store.save_deep_dive(checker.CheckedDeepDive(report, check, 1), registry(), run_id, db)
            saved = store.get_run(run_id, db)["deep_dive"]
            self.assertEqual(saved["report"], report)
            self.assertTrue(saved["check"].passed)
            self.assertEqual(saved["evidence"].get("W1").title, "Drone inspections grow")


if __name__ == "__main__":
    unittest.main()


class Convergence(unittest.TestCase):
    """Live runs never passed until advisory notes stopped blocking and business facts became citable."""

    def test_advisory_notes_dont_block(self):
        note = checker.ReportIssue(kind="missing_evidence", severity="advisory", target="current_state",
                                   problem="More client data would help.", fix="Add it.")
        result = checker.CheckResult(issues=[note])
        self.assertTrue(result.passed)
        self.assertEqual(result.problems(), [])
        self.assertEqual(result.notes(), ["current_state: More client data would help."])

    def test_estimated_assumptions_arent_fact_checked(self):
        data = report_data(assumptions=[
            {"assumption": "Operators will pay.", "status": "estimated", "citations": []},
            {"assumption": "Labor is 55% of revenue.", "status": "confirmed", "citations": ["B1"]},
        ])
        ids = [c for c, _, _ in deep_dive.DeepDive(**data).claims()]
        self.assertNotIn("assumption_1", ids)
        self.assertIn("assumption_2", ids)

    def test_business_profile_is_citable_evidence(self):
        from box3_advisor.business import BusinessProfile

        reg = registry()
        biz = BusinessProfile(name="Pipe Co", industry="Inspection", what_it_does="Inspects", structure="Crews",
                              management_model="Founder", objectives="Recurring revenue", current_problem="Lumpy income",
                              income_statement_lines="Labor 55% of revenue")
        text = deep_dive.build_writer_input("x", ClassificationResult(**CLASSIFICATION), ValueScore(**score_data()), reg, biz)
        self.assertIn("The business profile is evidence B1", text)
        self.assertIn("income statement lines (confirmed): Labor 55% of revenue", reg.get("B1").excerpt)
        self.assertEqual(reg.add_business(biz), "B1")
        self.assertEqual(reg.unknown_citations(["Cites B1"]), [])
