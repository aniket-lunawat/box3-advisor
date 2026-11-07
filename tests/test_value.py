"""
Offline tests for stage 2: business value fields, value scoring rules and the
finance additions. Finance numbers are checked by hand in the comments.
"""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from box3_advisor import finance, llm_client, store, value
from box3_advisor.business import BusinessProfile, context_block
from box3_advisor.evidence import EvidenceRegistry
from box3_advisor.research import Signal
from box3_advisor.schema import ClassificationResult
from tests.test_level3 import CLASSIFICATION

PROFILE = BusinessProfile(
    name="Armatech", industry="Inspection", what_it_does="Pipeline testing", structure="Four crews",
    management_model="Founder-led", objectives="Win renewals", current_problem="Slow reports",
)


def factor(score, *cites):
    return {"score": score, "reasoning": "Because.", "citations": list(cites)}


def score_data(**overrides):
    data = {
        "subject": "x", "technology": factor(4, "W1"), "adoption": factor(1, "W1"),
        "strategic_alignment": factor(2), "value_drivers_moved": [], "income_statement_lines": ["operating_expenses"],
        "traps": [], "raise_weakest_link": "Involve the crews early.",
    }
    data.update(overrides)
    return data


class BusinessValueFields(unittest.TestCase):
    def test_old_profiles_still_load_and_report_missing_fields(self):
        old_json = json.dumps({k: v for k, v in PROFILE.model_dump().items() if k in (
            "name", "industry", "what_it_does", "structure", "management_model", "objectives", "current_problem")})
        loaded = BusinessProfile.model_validate_json(old_json)
        self.assertEqual(loaded.value_drivers, [])
        self.assertEqual(len(loaded.missing_value_fields()), 4)

    def test_updates_are_labelled_and_reach_the_prompt(self):
        updated = PROFILE.with_updates({"value_drivers": ["Asset uptime"], "value_signoff": "CFO"}, "estimated")
        self.assertEqual(updated.status("value_drivers"), "estimated")
        self.assertEqual(updated.status("name"), "confirmed")
        block = context_block(updated)
        self.assertIn("Value drivers (estimated): Asset uptime", block)
        self.assertIn("Who signs off on value (estimated): CFO", block)
        self.assertNotIn("value chain", block.lower())

    def test_old_facts_become_stale(self):
        updated = PROFILE.with_updates({"value_signoff": "CFO"})
        later = datetime.now(timezone.utc) + timedelta(days=400)
        self.assertEqual(updated.status("value_signoff", now=later), "stale")


class ValueScoring(unittest.TestCase):
    def setUp(self):
        self.registry = EvidenceRegistry()
        self.registry.add_signal(Signal("web", "Deployment", "Crews use it", "https://a.test"))

    def test_total_multiplies_and_finds_the_weakest_link(self):
        score = value.ValueScore(**score_data())
        self.assertEqual(score.total, 8)
        self.assertEqual(score.max_total, 125)
        self.assertEqual(score.weakest, ["adoption"])
        self.assertEqual(score.collapsed, ["adoption"])
        self.assertIn("Value 8/125", score.summary())

    def test_checks_reject_bad_answers(self):
        check = value.check_value_score
        with self.assertRaisesRegex(ValueError, "W9"):
            check(value.ValueScore(**score_data(technology=factor(4, "W9"))), self.registry, PROFILE)
        with self.assertRaisesRegex(ValueError, "adoption score needs"):
            check(value.ValueScore(**score_data(adoption=factor(3))), self.registry, PROFILE)
        with self.assertRaisesRegex(ValueError, "No business"):
            check(value.ValueScore(**score_data(strategic_alignment=factor(4))), self.registry, None)
        trap = {"trap": "copycat_use_case", "explanation": "Everyone buys it.", "citations": []}
        with self.assertRaisesRegex(ValueError, "only once"):
            check(value.ValueScore(**score_data(traps=[trap, trap])), self.registry, PROFILE)
        check(value.ValueScore(**score_data(traps=[trap])), self.registry, PROFILE)

    def test_schema_is_accepted_as_a_strict_tool(self):
        schema = llm_client.strict_schema(value.ValueScore)
        text = json.dumps(schema)
        self.assertNotIn('"minimum"', text)
        self.assertIn("copycat_use_case", text)

    def test_rules_cover_every_trap_and_the_same_minute_test(self):
        for label in value.TRAP_LABELS.values():
            self.assertIn(label, value.VALUE_RULES)
        self.assertIn("bottleneck", value.VALUE_RULES)
        self.assertIn("examples, not benchmarks", value.VALUE_RULES)

    def test_score_value_retries_on_a_bad_citation(self):
        bad = value.ValueScore(**score_data(technology=factor(4, "W9"))).model_dump()
        good = value.ValueScore(**score_data()).model_dump()
        api = mock.Mock()
        api.create.side_effect = [
            SimpleNamespace(stop_reason="tool_use", usage=SimpleNamespace(input_tokens=1, output_tokens=1),
                            content=[SimpleNamespace(type="tool_use", input=payload)])
            for payload in (bad, good)
        ]
        usage = []
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}), \
             mock.patch.object(llm_client.anthropic, "Anthropic", return_value=SimpleNamespace(messages=api)):
            result = value.score_value("Drones", ClassificationResult(**CLASSIFICATION), self.registry, PROFILE, usage=usage)
        self.assertEqual(result.subject, "Drones")
        self.assertEqual(api.create.call_count, 2)
        self.assertIn("W9", api.create.call_args.kwargs["messages"][0]["content"])
        self.assertEqual(len(usage), 2)
        first = api.create.call_args_list[0].kwargs
        self.assertIn("[W1] Deployment", first["messages"][0]["content"])
        self.assertIn("Value = Technology x Adoption x Strategic Alignment", first["system"])

    def test_value_scores_are_saved_with_the_run(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            db = Path(folder) / "t.db"
            run_id = store.save_classification(ClassificationResult(**CLASSIFICATION), db_path=db)
            self.assertIsNone(store.get_run(run_id, db)["value_score"])
            score = value.ValueScore(**score_data())
            store.save_value_score(score, run_id, db)
            self.assertEqual(store.get_run(run_id, db)["value_score"], score)


class FinanceAdditions(unittest.TestCase):
    # Upfront 100, running 10 a year, benefit 50 at full scale from year 1, 3 years, no discounting.
    # Base flows: -100, 40, 40, 40, so NPV = 20.
    SIMPLE = finance.FinancialAssumptions(
        upfront_cost=100, annual_running_cost=10, annual_benefit_at_full_scale=50,
        years=3, ramp_up_years=1, discount_rate=0.0,
    )

    def test_sensitivity_matches_hand_calculations(self):
        rows = {r.field: r for r in finance.sensitivity(self.SIMPLE)}
        # Benefit 40 -> 3 x 30 - 100 = -10. Benefit 60 -> 3 x 50 - 100 = 50.
        self.assertAlmostEqual(rows["annual_benefit_at_full_scale"].npv_at_low, -10)
        self.assertAlmostEqual(rows["annual_benefit_at_full_scale"].npv_at_high, 50)
        # Upfront 80 -> 40. Upfront 120 -> 0.
        self.assertAlmostEqual(rows["upfront_cost"].npv_at_low, 40)
        self.assertAlmostEqual(rows["upfront_cost"].npv_at_high, 0)
        # Running 8 -> 3 x 42 - 100 = 26. Running 12 -> 3 x 38 - 100 = 14.
        self.assertAlmostEqual(rows["annual_running_cost"].npv_at_low, 26)
        self.assertAlmostEqual(rows["annual_running_cost"].npv_at_high, 14)
        # A zero discount rate can't move by 20%.
        self.assertAlmostEqual(rows["discount_rate"].spread, 0)
        # Ramp can't go below 1 year. Ramp 2 -> benefits 25, 50, 50 -> -100 + 15 + 40 + 40 = -5.
        self.assertEqual(rows["ramp_up_years"].low_value, 1)
        self.assertAlmostEqual(rows["ramp_up_years"].npv_at_high, -5)

    def test_sensitivity_is_sorted_largest_first(self):
        spreads = [r.spread for r in finance.sensitivity(self.SIMPLE)]
        self.assertEqual(spreads, sorted(spreads, reverse=True))
        self.assertEqual(finance.sensitivity(self.SIMPLE)[0].field, "annual_benefit_at_full_scale")

    def test_benefit_lines_must_add_up(self):
        line = lambda kind, amount: finance.BenefitLine(line=kind, description="d", annual_amount_at_full_scale=amount)
        ok = self.SIMPLE.model_copy(update={}).model_dump()
        ok["benefit_lines"] = [line("operating_expenses", 30).model_dump(), line("new_revenue", 20).model_dump()]
        finance.FinancialAssumptions(**ok)
        ok["benefit_lines"][1]["annual_amount_at_full_scale"] = 5
        with self.assertRaisesRegex(ValueError, "add up to 35"):
            finance.FinancialAssumptions(**ok)

    def test_estimated_assumptions_are_labelled(self):
        estimated = self.SIMPLE.model_copy(update={"estimated": {"upfront_cost": "Vendor price list W2"}})
        self.assertEqual(estimated.source_of("upfront_cost"), "estimated")
        self.assertEqual(estimated.source_of("years"), "confirmed")
        with self.assertRaisesRegex(ValueError, "Unknown assumptions"):
            finance.FinancialAssumptions(**{**self.SIMPLE.model_dump(), "estimated": {"vibes": "x"}})

    def test_old_saved_models_still_load(self):
        old = finance.build_model(self.SIMPLE).model_dump()
        del old["assumptions"]["estimated"], old["assumptions"]["benefit_lines"]
        loaded = finance.FinancialModel.model_validate(old)
        self.assertEqual(loaded.assumptions.benefit_lines, [])


if __name__ == "__main__":
    unittest.main()
