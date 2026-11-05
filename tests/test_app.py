"""
Drives the real dashboard script offline with Streamlit's test harness. The step
functions are simulated, so this tests the dashboard's flow, not Claude.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from box3_advisor import classify, llm_client, roadmap, store, system_review
from box3_advisor.business import BusinessProfile
from box3_advisor.schema import ClassificationResult, Roadmap, SystemReviewResult
from tests.test_level3 import CLASSIFICATION, REVIEW, ROADMAP

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PROFILE = BusinessProfile(
    name="Northwind", industry="Logistics", what_it_does="Moves freight", structure="Three regions",
    management_model="Ad hoc", objectives="Better forecasts", current_problem="Spreadsheets disagree",
)


def button(at, label):
    return next(b for b in at.button if b.label == label)


def text(at):
    return " ".join(m.value for m in at.markdown)


class Dashboard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        env = mock.patch.dict(os.environ, {"BOX3_DB_PATH": str(Path(folder.name) / "app.db")})
        env.start()
        self.addCleanup(env.stop)

    def open_app(self, has_key=True, page=None):
        patcher = mock.patch.object(llm_client, "has_api_key", return_value=has_key)
        patcher.start()
        self.addCleanup(patcher.stop)
        at = AppTest.from_file(APP, default_timeout=30)
        if page:
            at.session_state["page"] = page
        at.run()
        self.assertFalse(at.exception)
        return at

    def analyze(self, at, subject="LQMs", box=3, kind_patch="classify_with_evidence"):
        result = ClassificationResult(**{**CLASSIFICATION, "subject": subject, "box": box})
        at.session_state["page"] = "Analysis"
        at.run()
        at.text_input(key="subject_input").set_value(subject)
        at.toggle[0].set_value(False)
        with mock.patch.object(classify, kind_patch, return_value=(result, "# dossier")) as run:
            button(at, "Analyze").click().run()
        self.assertFalse(at.exception)
        return run

    def test_home_loads_with_both_ways_in(self):
        at = self.open_app()
        self.assertIn("Scan a technology", [b.label for b in at.button])
        self.assertIn("Set up my business", [b.label for b in at.button])

    def test_sidebar_always_shows_a_real_choice(self):
        at = self.open_app()
        self.assertEqual(at.sidebar.selectbox[0].value, "none")
        button(at, "Scan a technology").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.sidebar.selectbox[0].value, "none")
        self.assertEqual(at.session_state["page"], "Analysis")

    def test_no_key_still_opens_with_analysis_off(self):
        at = self.open_app(has_key=False, page="Analysis")
        self.assertIn("No API key found", at.warning[0].value)
        self.assertTrue(button(at, "Analyze").disabled)

    def test_every_page_loads(self):
        at = self.open_app()
        for page in ("Businesses", "Analysis", "History", "About", "Home"):
            with self.subTest(page):
                at.session_state["page"] = page
                at.run()
                self.assertFalse(at.exception)

    def test_empty_subject_is_rejected(self):
        at = self.open_app(page="Analysis")
        button(at, "Analyze").click().run()
        self.assertIn("Enter a name", at.error[0].value)

    def test_agent_is_on_by_default_and_used(self):
        result = ClassificationResult(**{**CLASSIFICATION, "subject": "LQMs"})
        at = self.open_app(page="Analysis")
        at.text_input(key="subject_input").set_value("LQMs")
        self.assertTrue(at.toggle[0].value)
        with mock.patch.object(classify, "classify_with_agent", return_value=(result, "# d")) as run:
            button(at, "Analyze").click().run()
        self.assertFalse(at.exception)
        run.assert_called_once()
        self.assertEqual(store.list_runs()[0]["subject"], "LQMs")

    def test_step_failure_shows_an_error_not_a_crash(self):
        at = self.open_app(page="Analysis")
        at.text_input(key="subject_input").set_value("x")
        at.toggle[0].set_value(False)
        with mock.patch.object(classify, "classify_with_evidence", side_effect=llm_client.LLMError("key was rejected")):
            button(at, "Analyze").click().run()
        self.assertFalse(at.exception)
        self.assertIn("key was rejected", at.error[0].value)
        self.assertEqual(store.list_runs(), [])

    def test_technology_flow_box_3_through_to_roadmap(self):
        at = self.open_app()
        self.analyze(at)
        self.assertEqual(at.session_state["analysis_view"], "Result")

        at.radio(key="analysis_view").set_value("Review").run()
        # A partial form is rejected before any call.
        with mock.patch.object(system_review, "review") as review:
            button(at, "Run review").click().run()
        review.assert_not_called()
        self.assertTrue(any("answer every question" in e.value for e in at.error))

        for widget in at.text_input:
            if widget.key != "subject_input" and not widget.value:
                widget.set_value("answer")
        for widget in at.text_area:
            widget.set_value("answer")
        with mock.patch.object(system_review, "review", return_value=SystemReviewResult(**REVIEW)):
            button(at, "Run review").click().run()
        self.assertFalse(at.exception)
        self.assertIn("Form a small team", text(at))

        at.radio(key="analysis_view").set_value("Roadmap").run()
        with mock.patch.object(roadmap, "generate_roadmap", return_value=Roadmap(**ROADMAP)):
            button(at, "Build roadmap").click().run()
        self.assertFalse(at.exception)
        self.assertIn("Do quick_win", text(at))
        at.radio(key="roadmap_phase").set_value("Scale up").run()
        self.assertIn("Do scale_up", text(at))

        run = store.list_runs()[0]
        self.assertTrue(run["has_review"] and run["has_roadmap"])

    def test_box_1_without_a_business_stops_after_the_call(self):
        at = self.open_app()
        self.analyze(at, "LLM chatbots", box=1)
        at.radio(key="analysis_view").set_value("Review").run()
        self.assertTrue(any("This came back as Box 1" in i.value for i in at.info))
        self.assertFalse([b for b in at.button if b.label == "Run review"])
        at.radio(key="analysis_view").set_value("Roadmap").run()
        self.assertTrue(any("for Box 3 bets" in i.value for i in at.info))

    def test_saving_a_business_makes_it_active(self):
        at = self.open_app(page="Businesses")
        button(at, "Save business").click().run()
        self.assertTrue(any("fill in every field" in e.value for e in at.error))

        for widget in list(at.text_input) + list(at.text_area):
            widget.set_value("Acme" if "name" in widget.label.lower() else "something")
        button(at, "Save business").click().run()
        self.assertFalse(at.exception)
        businesses = store.list_businesses()
        self.assertEqual(businesses[0]["name"], "Acme")
        self.assertEqual(at.session_state["active_business"], businesses[0]["business_id"])
        self.assertIn("Assess something new", [b.label for b in at.button])

    def test_business_flow_existing_product_box_2_gets_a_one_click_review(self):
        business_id = store.save_business(PROFILE)
        at = AppTest.from_file(APP, default_timeout=30)
        at.session_state["active_business"] = business_id
        at.session_state["page"] = "Analysis"
        patcher = mock.patch.object(llm_client, "has_api_key", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        at.run()
        self.assertFalse(at.exception)

        at.radio(key="kind_choice").set_value("existing_product").run()
        at.text_input(key="subject_input").set_value("Legacy CRM")
        at.text_input(key="details_input").set_value("Our 2009 CRM")
        at.toggle[0].set_value(False)
        result = ClassificationResult(**{**CLASSIFICATION, "subject": "Legacy CRM", "box": 2})
        with mock.patch.object(classify, "classify_with_evidence", return_value=(result, "# d")) as run:
            button(at, "Analyze").click().run()
        self.assertFalse(at.exception)
        kwargs = run.call_args.kwargs
        self.assertEqual(kwargs["kind"], "existing_product")
        self.assertEqual(kwargs["details"], "Our 2009 CRM")
        self.assertEqual(kwargs["business"].name, "Northwind")

        saved = store.list_runs()[0]
        self.assertEqual(saved["business_id"], business_id)
        self.assertEqual(saved["subject_kind"], "existing_product")

        at.radio(key="analysis_view").set_value("Review").run()
        with mock.patch.object(system_review, "review", return_value=SystemReviewResult(**REVIEW)) as review:
            button(at, "Run review").click().run()
        self.assertFalse(at.exception)
        inputs = review.call_args.args[0]
        self.assertIn("Northwind", inputs.company_or_team)
        self.assertEqual(inputs.current_problem, "Spreadsheets disagree")

        # The board and map show it on the business's page.
        at.session_state["page"] = "Businesses"
        at.run()
        self.assertFalse(at.exception)
        self.assertIn("Legacy CRM", text(at))

    def test_business_case_updates_saves_and_offers_a_deck(self):
        at = self.open_app()
        self.analyze(at)
        at.radio(key="analysis_view").set_value("Business case").run()
        self.assertTrue(any("Enter a cost" in i.value for i in at.info))
        self.assertEqual(len(at.get("download_button")), 1)

        fields = {n.label: n for n in at.number_input}
        fields["Upfront cost"].set_value(100000.0)
        fields["Running cost per year"].set_value(10000.0)
        fields["Yearly benefit at full scale"].set_value(90000.0).run()
        self.assertFalse(at.exception)
        self.assertIn("Base NPV", text(at))

        button(at, "Save these numbers").click().run()
        self.assertFalse(at.exception)
        run = store.get_run(store.list_runs()[0]["run_id"])
        self.assertEqual(run["financial_model"].assumptions.upfront_cost, 100000.0)

    def test_reopening_from_history_restores_every_view(self):
        run_id = store.save_classification(ClassificationResult(**{**CLASSIFICATION, "subject": "LQMs"}), "# d")
        review_id = store.save_system_review(SystemReviewResult(**REVIEW), run_id)
        store.save_roadmap(Roadmap(**ROADMAP), review_id)
        at = self.open_app(page="History")
        button(at, "Open this analysis").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["page"], "Analysis")
        self.assertEqual(at.session_state["roadmap"], Roadmap(**ROADMAP))
        at.radio(key="analysis_view").set_value("Roadmap").run()
        self.assertIn("Do quick_win", text(at))


if __name__ == "__main__":
    unittest.main()
