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

from box3_advisor import classify, finance, llm_client, roadmap, store, system_review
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

    def test_discover_is_the_first_page(self):
        at = self.open_app()
        self.assertEqual(at.session_state["page"], "Discover")
        self.assertIn("Discover what's next for your business.", text(at))
        self.assertIn("Generate AI Insights →", [b.label for b in at.button])

    def test_advisor_page_has_both_manual_ways_in(self):
        at = self.open_app(page="Advisor")
        self.assertIn("Scan a technology", [b.label for b in at.button])
        self.assertIn("Set up my business", [b.label for b in at.button])
        self.assertEqual(len(at.chat_input), 1)

    def test_sidebar_always_shows_a_real_choice(self):
        at = self.open_app(page="Advisor")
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
        for page in ("Businesses", "Analysis", "History", "About", "Advisor", "Discover"):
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


class AdvisorPage(unittest.TestCase):
    """The chat page, with the Advisor's reply simulated."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        for patcher in (
            mock.patch.dict(os.environ, {"BOX3_DB_PATH": str(Path(folder.name) / "app.db")}),
            mock.patch.object(llm_client, "has_api_key", return_value=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def app(self, conv=None):
        at = AppTest.from_file(APP, default_timeout=30)
        at.session_state["page"] = "Advisor"
        if conv is not None:
            at.session_state["conversation"] = conv
        at.run()
        self.assertFalse(at.exception)
        return at

    def test_sending_a_message_runs_the_advisor(self):
        from box3_advisor import advisor

        def fake_respond(conv, message, on_event=None, *args, **kwargs):
            for event in ({"type": "text", "role": "user", "text": message},
                          {"type": "step", "tool": "search_library", "target": "box 2", "outcome": "3 passages", "ok": True},
                          {"type": "text", "role": "assistant", "text": "Box 2 means retiring the past."}):
                conv.events.append(event)
                if on_event:
                    on_event(event)
            conv.title = "Box 2"
            store.save_conversation(conv)

        at = self.app()
        with mock.patch.object(advisor, "respond", side_effect=fake_respond) as respond:
            at.chat_input[0].set_value("What is Box 2?").run()
        self.assertFalse(at.exception)
        respond.assert_called_once()
        self.assertIn("Box 2 means retiring the past.", text(at))
        self.assertTrue(any("Worked through 1 step" in e.label for e in at.expander))
        self.assertEqual(store.list_conversations()[0]["title"], "Box 2")

    def test_suggestion_buttons_send_their_text(self):
        from box3_advisor import advisor

        at = self.app()
        with mock.patch.object(advisor, "respond") as respond:
            button(at, "Which box are large quantitative models in?").click().run()
        self.assertEqual(respond.call_args.args[1], "Which box are large quantitative models in?")

    def test_confirm_card_saves_only_on_click_and_tells_the_advisor(self):
        from box3_advisor import advisor

        conv = advisor.Conversation()
        action = {"id": "a1", "kind": "business_profile", "status": "pending", "summary": "Save the business profile for Acme",
                  "payload": {"fields": {"name": "Acme", "industry": "Retail", "what_it_does": "Sells", "structure": "Stores",
                                         "management_model": "Central", "objectives": "Grow", "current_problem": "Margins"},
                              "estimated": ["objectives"], "business_id": None}}
        conv.pending.append(action)
        conv.events += [{"type": "text", "role": "user", "text": "We're Acme"}, {"type": "confirm", "action": action}]
        at = self.app(conv)
        self.assertTrue(at.chat_input[0].disabled)
        self.assertEqual(store.list_businesses(), [])
        with mock.patch.object(advisor, "respond") as respond:
            button(at, "Save").click().run()
        self.assertFalse(at.exception)
        saved = store.list_businesses()
        self.assertEqual(saved[0]["name"], "Acme")
        self.assertEqual(store.get_business(saved[0]["business_id"]).status("objectives"), "estimated")
        self.assertIn("I confirmed", respond.call_args.args[1])

    def test_every_card_type_renders(self):
        from box3_advisor import advisor, checker, deep_dive, value
        from box3_advisor.evidence import EvidenceRegistry
        from tests.test_deep_dive import registry as evidence_registry
        from tests.test_deep_dive import report_data
        from tests.test_value import score_data

        result = ClassificationResult(**CLASSIFICATION)
        run_id = store.save_classification(result, "# d")
        score = value.ValueScore(**score_data())
        store.save_value_score(score, run_id)
        report = deep_dive.DeepDive(**report_data())
        check = checker.CheckResult(verdicts=[checker.ClaimVerdict(claim_id="current_state", verdict="partly_supported", note="Narrower.")])
        store.save_deep_dive(checker.CheckedDeepDive(report, check, 2), evidence_registry(), run_id)
        model = finance.build_model(finance.FinancialAssumptions(upfront_cost=100, annual_running_cost=10, annual_benefit_at_full_scale=60))
        conv = advisor.Conversation(title="Drones")
        conv.events = [
            {"type": "text", "role": "user", "text": "Analyze drones"},
            {"type": "plan", "steps": [{"step": "Research", "status": "done"}], "missing": ""},
            {"type": "card", "card": "research", "question": "Adoption?", "new": 3, "by_source": {"W": 3}, "summary": "s"},
            {"type": "card", "card": "trend", "topic": "drones", "counts": {"2024": 5, "2025": 9, "2026": 2}, "id": "O1"},
            {"type": "card", "card": "classification", "run_id": run_id, "result": result.model_dump()},
            {"type": "card", "card": "value", "run_id": run_id, "result": score.model_dump()},
            {"type": "card", "card": "deep_dive", "run_id": run_id},
            {"type": "card", "card": "finance", "model": model.model_dump(), "sensitivity": []},
            {"type": "card", "card": "deck", "path": "C:/not/allowed.pptx", "name": "allowed.pptx"},
            {"type": "text", "role": "assistant", "text": "Here is the analysis."},
        ]
        at = self.app(conv)
        page = text(at)
        for expected in ("Researched: Adoption?", "Value score", "Sell drone inspection reports", "Here is the analysis."):
            self.assertIn(expected, page)
        self.assertIn("The deck file is no longer there", " ".join(c.value for c in at.caption))
        self.assertEqual(len(at.tabs), 5)

    def test_options_from_a_question_become_buttons(self):
        from box3_advisor import advisor

        conv = advisor.Conversation()
        conv.events = [{"type": "text", "role": "user", "text": "Help"},
                       {"type": "ask", "question": "What do you sell?", "options": ["Services", "Products"]}]
        at = self.app(conv)
        with mock.patch.object(advisor, "respond") as respond:
            button(at, "Services").click().run()
        self.assertEqual(respond.call_args.args[1], "Services")

    def test_history_lists_and_reopens_conversations(self):
        from box3_advisor import advisor

        conv = advisor.Conversation(title="Drone subscription")
        conv.events = [{"type": "text", "role": "user", "text": "hi"}]
        conv.activity = [{"at": "2026-11-06T10:00:00", "tool": "research", "tier": "record", "target": "drones",
                          "outcome": "8 results", "ok": True, "why": ""}]
        store.save_conversation(conv)
        at = AppTest.from_file(APP, default_timeout=30)
        at.session_state["page"] = "History"
        at.run()
        self.assertFalse(at.exception)
        self.assertIn("Drone subscription", text(at))
        next(b for b in at.button if b.label == "Open" and "hist_conv" in b.key).click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["page"], "Advisor")
        self.assertEqual(at.session_state["conversation"].title, "Drone subscription")


class DiscoverPage(unittest.TestCase):
    """Name-only investigations in the dashboard, with the agent simulated."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        for patcher in (
            mock.patch.dict(os.environ, {"BOX3_DB_PATH": str(Path(folder.name) / "app.db")}),
            mock.patch.object(llm_client, "has_api_key", return_value=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_name_only_submission_starts_an_investigation(self):
        from box3_advisor import advisor

        def fake_respond(conv, message, on_event=None, *a, **k):
            for event in ({"type": "text", "role": "user", "text": message},
                          {"type": "step", "tool": "identify_entity", "target": "Merck", "outcome": "Identified", "ok": True, "why": "w"},
                          {"type": "text", "role": "assistant", "text": "Done."}):
                conv.events.append(event)
                on_event(event)
            conv.task["entity"] = {"canonical_name": "Merck & Co.", "kind": "company", "confidence": "high", "alternatives": ["Merck KGaA"]}
            store.save_conversation(conv)

        at = AppTest.from_file(APP, default_timeout=30)
        at.run()
        at.text_input[0].set_value("Merck")
        with mock.patch.object(advisor, "respond", side_effect=fake_respond) as respond:
            next(b for b in at.button if b.label == "Generate AI Insights →").click().run()
        self.assertFalse(at.exception)
        conv = respond.call_args.args[0]
        self.assertEqual(conv.mode, "investigation")
        self.assertIn('Investigate "Merck"', respond.call_args.args[1])
        self.assertIn("Merck &amp; Co.", text(at))
        self.assertIn("could also mean: Merck KGaA", " ".join(c.value for c in at.caption))

    def test_empty_name_is_rejected(self):
        at = AppTest.from_file(APP, default_timeout=30)
        at.run()
        next(b for b in at.button if b.label == "Generate AI Insights →").click().run()
        self.assertIn("Enter a company or product name", at.error[0].value)

    def test_finished_report_renders_with_tabs_charts_and_downloads(self):
        from box3_advisor import intelligence_report as ir, investigation
        from tests.test_investigation import SIGNALS, report_data

        conv = investigation.start("Merck")
        conv.evidence.add_signals(SIGNALS)
        conv.task["entity"] = {"canonical_name": "Merck & Co.", "kind": "company", "confidence": "high", "alternatives": []}
        conv.task["opportunities"] = [{
            "id": "OPP1", "title": "Scale AI trial design", "box": 1, "business_problem": "Slow", "technology": "ML",
            "problem_importance": 5, "capability": 4, "feasibility": 4, "quality": 80, "existing_adoption": "in_use",
            "adoption_citations": [], "impact": "high", "effort": "medium", "time_to_value": "1y", "risks": "r",
            "citations": ["W1"], "decision": "prioritize", "decision_reason": "Biggest lever"}]
        report = ir.IntelligenceReport(**report_data())
        check = ir.ReportCheckResult(verdicts=[ir.ClaimVerdict(claim_id="overview", verdict="supported", note="ok")])
        conv.task["report_run_id"] = store.save_intelligence_report(ir.CheckedReport(report, check, 1), conv.evidence, conv.task, conv.conversation_id)
        conv.task["report_status"] = "verified"
        conv.events = [{"type": "text", "role": "user", "text": "Investigate Merck"},
                       {"type": "step", "tool": "research", "target": "Merck", "outcome": "ok", "ok": True, "why": "Start broad"}]
        store.save_conversation(conv)
        at = AppTest.from_file(APP, default_timeout=30)
        at.session_state["investigation"] = conv
        at.run()
        self.assertFalse(at.exception)
        page = text(at)
        for expected in ("Merck &amp; Co.", "Verified by the checker", "Scale AI trial design", "Final recommendation"):
            self.assertIn(expected, page)
        self.assertEqual(len(at.tabs), 9)
        self.assertEqual(len(at.get("download_button")), 3)
