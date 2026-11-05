"""Offline tests for saved businesses, tailored prompts, charts and the agent's live feed."""

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from box3_advisor import agent, charts, classify, finance, research, store, system_review, ui
from box3_advisor.business import BusinessProfile, context_block
from box3_advisor.research import ResearchBundle, Signal
from box3_advisor.schema import ClassificationResult
from tests.test_agent import FINISH, call, reply
from tests.test_level3 import CLASSIFICATION, ClaudeStub, tool_reply

PROFILE = BusinessProfile(
    name="Northwind", industry="Logistics", what_it_does="Moves freight", structure="Three regions",
    management_model="Ad hoc", objectives="Better forecasts", current_problem="Spreadsheets disagree",
)


class Temp(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "t.db"


class Businesses(Temp):
    def test_add_update_list_get_delete(self):
        business_id = store.save_business(PROFILE, db_path=self.db)
        self.assertEqual(store.get_business(business_id, self.db), PROFILE)
        store.save_business(PROFILE.model_copy(update={"name": "Southwind"}), business_id, self.db)
        listed = store.list_businesses(self.db)
        self.assertEqual([(b["name"], b["runs"]) for b in listed], [("Southwind", 0)])

        run_id = store.save_classification(
            ClassificationResult(**CLASSIFICATION), db_path=self.db, business_id=business_id, subject_kind="aspirational"
        )
        self.assertEqual(store.list_businesses(self.db)[0]["runs"], 1)
        self.assertEqual(store.get_run(run_id, self.db)["subject_kind"], "aspirational")
        self.assertEqual(len(store.list_runs(self.db, business_id)), 1)
        self.assertEqual(store.list_runs(self.db, "other"), [])
        self.assertEqual(store.list_runs(self.db)[0]["business_name"], "Southwind")

        # Deleting a business keeps its analyses, without the link.
        store.delete_business(business_id, self.db)
        self.assertIsNone(store.get_business(business_id, self.db))
        self.assertIsNone(store.list_runs(self.db)[0]["business_id"])

    def test_older_database_upgrades_and_keeps_its_runs(self):
        result = ClassificationResult(**CLASSIFICATION)
        conn = sqlite3.connect(self.db)
        conn.execute(
            "CREATE TABLE classifications (run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
            "subject TEXT NOT NULL, result_json TEXT NOT NULL, dossier_md TEXT NOT NULL DEFAULT '')"
        )
        conn.execute(
            "INSERT INTO classifications VALUES ('old', '2026-11-04T00:00:00', 'Old run', ?, '# kept')",
            (result.model_dump_json(),),
        )
        conn.commit()
        conn.close()

        runs = store.list_runs(self.db)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["subject"], "Old run")
        self.assertEqual(runs[0]["subject_kind"], "technology")
        self.assertIsNone(runs[0]["business_id"])
        self.assertEqual(store.get_run("old", self.db)["dossier_md"], "# kept")
        # Opening it twice is harmless.
        self.assertEqual(len(store.list_runs(self.db)), 1)
        store.save_classification(result, db_path=self.db, business_id=None)
        self.assertEqual(len(store.list_runs(self.db)), 2)


class Prompts(ClaudeStub):
    def test_plain_technology_scan_prompt_is_unchanged(self):
        self.assertEqual(context_block(None), "")

    def test_kind_details_and_business_reach_claude(self):
        self.script(tool_reply(CLASSIFICATION))
        bundle = ResearchBundle(query="Legacy CRM", signals=[Signal("web", "t", "s", "https://x.test")])
        classify.classify_with_evidence(
            "Legacy CRM", bundle=bundle, business=PROFILE, kind="existing_product", details="Our 2009 CRM"
        )
        user = self.messages_api.create.call_args.kwargs["messages"][0]["content"]
        for expected in ("The business already has this", "Our 2009 CRM", "Name: Northwind", "Spreadsheets disagree"):
            self.assertIn(expected, user)

    def test_aspirational_guidance_resists_hype(self):
        text = context_block(PROFILE, "aspirational")
        self.assertIn("Box 1 with better tools", text)
        self.assertIn("Enthusiasm isn't evidence", text)

    def test_review_inputs_come_from_the_profile(self):
        inputs = system_review.input_from_business(PROFILE, "Legacy CRM")
        self.assertIn("Northwind", inputs.company_or_team)
        self.assertEqual(inputs.current_structure, "Three regions")
        self.assertEqual(inputs.proposed_change, "Legacy CRM")


class AgentContext(unittest.TestCase):
    def script(self, *replies):
        self.api = mock.Mock()
        self.api.create.side_effect = list(replies)
        for patcher in (
            mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}),
            mock.patch.object(agent.anthropic, "Anthropic", return_value=SimpleNamespace(messages=self.api)),
            mock.patch.dict(agent._SEARCHES, {"search_web": mock.Mock(return_value=[Signal("web", "A", "s", "https://x.test")])}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_live_feed_gets_every_step_as_it_happens(self):
        self.script(reply(call("search_web", {"query": "a"})), reply(call("search_web", {"query": "b"})), FINISH)
        seen = []
        agent.run_research("x", on_step=lambda step: seen.append(step.target))
        self.assertEqual(seen, ["a", "b"])

    def test_business_name_never_goes_to_a_search(self):
        self.script(reply(call("search_web", {"query": "Northwind freight strategy"})), FINISH)
        run = agent.run_research("drone delivery", business=PROFILE, kind="aspirational")
        agent._SEARCHES["search_web"].assert_not_called()
        self.assertIn("must stay private", run.steps[0].outcome)

    def test_name_is_allowed_when_the_user_put_it_in_the_subject(self):
        self.script(reply(call("search_web", {"query": "Northwind CRM"})), FINISH)
        agent.run_research("Northwind CRM", business=PROFILE, kind="existing_product")
        agent._SEARCHES["search_web"].assert_called_once()

    def test_agent_gets_business_context_and_kind(self):
        self.script(FINISH)
        agent.run_research("drone delivery", business=PROFILE, kind="aspirational", details="For rural customers")
        first = self.api.create.call_args.kwargs["messages"][0]["content"]
        self.assertIn("For rural customers", first)
        self.assertIn("Logistics", first)
        self.assertIn("Enthusiasm isn't evidence", first)


class Charts(unittest.TestCase):
    MODEL = finance.build_model(finance.FinancialAssumptions(
        upfront_cost=100, annual_running_cost=10, annual_benefit_at_full_scale=90, years=3, ramp_up_years=1,
    ))
    RUNS = [
        {"subject": "A", "box": 3, "risk": "high", "profit_potential": "high"},
        {"subject": "B", "box": 3, "risk": "high", "profit_potential": "high"},
        {"subject": "C", "box": 1, "risk": None, "profit_potential": None},
    ]

    def test_cumulative_cash_adds_up_for_each_scenario(self):
        data = charts.cumulative_cash_data(self.MODEL)
        base = data[data["Scenario"] == "Base"]["Cumulative cash"].tolist()
        self.assertEqual(base, [-100, -20, 60, 140])
        self.assertEqual(set(data["Scenario"]), {"Downside", "Base", "Upside"})

    def test_box_balance_counts_every_box_even_empty(self):
        data = charts.box_balance_data(self.RUNS)
        self.assertEqual(data["Initiatives"].tolist(), [1, 0, 2])

    def test_map_skips_unrated_and_separates_overlapping_points(self):
        data = charts.opportunity_map_data(self.RUNS)
        self.assertEqual(data["Subject"].tolist(), ["A", "B"])
        self.assertNotEqual(data["x"].iloc[0], data["x"].iloc[1])
        self.assertIsNone(charts.opportunity_map([self.RUNS[2]]))

    def test_source_counts_read_the_citation_tags(self):
        data = charts.signal_sources(["(web) a", "(WEB) b", "(sec_edgar) c", "(supplied) d", "untagged"])
        counts = dict(zip(data["Source"], data["Signals"]))
        self.assertEqual(counts, {"Web and news": 2, "SEC filings": 1, "Your reports": 1, "Other": 1})
        self.assertIsNone(charts.signal_source_chart([]))

    def test_every_chart_builds_a_valid_spec(self):
        built = [
            charts.cash_flow_chart(self.MODEL),
            charts.npv_chart(self.MODEL),
            charts.box_balance_chart(self.RUNS),
            charts.opportunity_map(self.RUNS),
            charts.signal_source_chart(["(web) a"]),
        ]
        for chart in built:
            self.assertIn("layer", chart.to_dict())


class UiHelpers(unittest.TestCase):
    def test_untrusted_text_is_escaped(self):
        self.assertEqual(ui.e("<script>x</script>"), "&lt;script&gt;x&lt;/script&gt;")

    def test_dollars_are_not_read_as_math(self):
        self.assertEqual(ui.md("From $5M to $9M"), "From \\$5M to \\$9M")

    def test_headline_splits_for_skimming(self):
        self.assertEqual(ui.headline("No owner: nobody runs forecasting."), ("No owner", "nobody runs forecasting."))
        self.assertEqual(ui.headline("Short point"), ("Short point", ""))
        short, rest = ui.headline("word " * 60)
        self.assertTrue(short.endswith("..."))
        self.assertIn("word", rest)


if __name__ == "__main__":
    unittest.main()
