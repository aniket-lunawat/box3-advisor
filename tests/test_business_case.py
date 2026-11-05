"""Offline tests for document reading, the financial model and the deck. No key needed."""

import io
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pptx import Presentation
from pypdf import PdfWriter

from box3_advisor import deck, documents, finance, store
from box3_advisor.finance import FinancialAssumptions
from box3_advisor.schema import ClassificationResult, Roadmap, SystemReviewResult
from tests.test_level3 import CLASSIFICATION, REVIEW, ROADMAP


def text_pdf(*pages: str) -> bytes:
    """A minimal real PDF with one text page per string, with a valid cross-reference table."""
    count = len(pages)
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(count))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode()]
    font = 3 + count * 2
    for i, page in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({page}) Tj ET".encode()
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + i * 2} 0 R "
            f"/Resources << /Font << /F1 {font} 0 R >> >> >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (number, body))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


class Documents(unittest.TestCase):
    def test_reads_pdf_text_with_page_markers(self):
        text = documents.read_document("report.pdf", text_pdf("Gartner says LQMs matter", "Second page"))
        self.assertIn("[Page 1]\nGartner says LQMs matter", text)
        self.assertIn("[Page 2]\nSecond page", text)

    def test_scan_with_no_text_gets_a_clear_error(self):
        writer = PdfWriter()
        writer.add_blank_page(612, 792)
        data = io.BytesIO()
        writer.write(data)
        with self.assertRaisesRegex(documents.DocumentError, "may be a scan"):
            documents.read_document("scan.pdf", data.getvalue())

    def test_password_protected_pdf_gets_a_clear_error(self):
        writer = PdfWriter()
        writer.add_blank_page(612, 792)
        writer.encrypt("secret")
        data = io.BytesIO()
        writer.write(data)
        with self.assertRaisesRegex(documents.DocumentError, "password-protected"):
            documents.read_document("locked.pdf", data.getvalue())

    def test_corrupt_pdf_gets_a_clear_error(self):
        with self.assertRaisesRegex(documents.DocumentError, "couldn't be read"):
            documents.read_document("bad.pdf", b"this is not a pdf")

    def test_text_empty_and_unsupported_files(self):
        self.assertEqual(documents.read_document("a.md", "﻿hello".encode()), "hello")
        with self.assertRaisesRegex(documents.DocumentError, "empty"):
            documents.read_document("a.txt", b"  ")
        with self.assertRaisesRegex(documents.DocumentError, "supported"):
            documents.read_document("a.docx", b"x")

    def test_combines_files_and_flags_anything_cut(self):
        text, warnings = documents.combine_documents([("a.txt", b"one"), ("b.txt", b"two")])
        self.assertIn("Supplied file: a.txt", text)
        self.assertIn("Supplied file: b.txt", text)
        self.assertEqual(warnings, [])
        self.assertEqual(documents.combine_documents([]), ("", []))

        text, warnings = documents.combine_documents([("big.txt", b"x" * (documents.MAX_TOTAL_CHARS + 10))])
        self.assertEqual(len(warnings), 1)
        self.assertIn("[Cut off:", text)


class Finance(unittest.TestCase):
    def test_hand_checked_example(self):
        # Year 0: -100. Years 1 and 2: benefit 100 at full scale - running 20 = 80.
        a = FinancialAssumptions(
            upfront_cost=100, annual_running_cost=20, annual_benefit_at_full_scale=100,
            years=2, ramp_up_years=1, discount_rate=0.1, success_probability=0.5,
        )
        model = finance.build_model(a)
        base = model.scenarios[1]
        self.assertEqual(base.name, "Base")
        self.assertEqual(base.cash_flows, [-100, 80, 80])
        self.assertAlmostEqual(base.npv, -100 + 80 / 1.1 + 80 / 1.21, places=6)
        self.assertEqual(base.payback_year, 2)
        self.assertAlmostEqual(base.roi, (200 - 140) / 140)
        self.assertAlmostEqual(model.risk_adjusted_npv, 0.5 * base.npv + 0.5 * -100)

    def test_breakeven_really_gives_zero_npv(self):
        a = FinancialAssumptions(
            upfront_cost=500_000, annual_running_cost=80_000, annual_benefit_at_full_scale=1,
            years=5, ramp_up_years=3, discount_rate=0.12,
        )
        breakeven = finance.build_model(a).breakeven_annual_benefit
        check = a.model_copy(update={"annual_benefit_at_full_scale": breakeven})
        self.assertAlmostEqual(finance.build_model(check).scenarios[1].npv, 0, places=4)

    def test_ramp_up_is_a_straight_line(self):
        a = FinancialAssumptions(
            upfront_cost=0, annual_running_cost=0, annual_benefit_at_full_scale=90,
            years=4, ramp_up_years=3, discount_rate=0,
        )
        self.assertEqual(finance.build_model(a).scenarios[1].cash_flows, [0, 30, 60, 90, 90])

    def test_scenarios_are_ordered_and_multipliers_apply(self):
        a = FinancialAssumptions(
            upfront_cost=100, annual_running_cost=10, annual_benefit_at_full_scale=100,
            years=3, ramp_up_years=1,
        )
        low, base, high = finance.build_model(a).scenarios
        self.assertLess(low.npv, base.npv)
        self.assertLess(base.npv, high.npv)
        self.assertEqual(low.cash_flows[0], -125)
        self.assertEqual(low.cash_flows[1], 50 - 12.5)

    def test_no_payback_no_costs_and_invalid_inputs(self):
        losing = FinancialAssumptions(upfront_cost=100, annual_running_cost=10, annual_benefit_at_full_scale=0, years=2, ramp_up_years=1)
        self.assertIsNone(finance.build_model(losing).scenarios[1].payback_year)
        free = FinancialAssumptions(upfront_cost=0, annual_running_cost=0, annual_benefit_at_full_scale=10, ramp_up_years=1)
        self.assertIsNone(finance.build_model(free).scenarios[1].roi)
        with self.assertRaises(ValueError):
            FinancialAssumptions(upfront_cost=-1, annual_running_cost=0, annual_benefit_at_full_scale=0)

    def test_formatting(self):
        self.assertEqual(finance.money(-1_500_000, "USD"), "-USD 1.50M")
        self.assertEqual(finance.money(1234, "INR"), "INR 1,234")
        self.assertEqual(finance.money(2_000_000_000, "EUR"), "EUR 2.00B")
        self.assertEqual(finance.payback_text(None), "Not within horizon")
        self.assertEqual(finance.roi_text(0.256), "26%")

    def test_saved_and_read_back_with_a_run(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        db = Path(folder.name) / "f.db"
        run_id = store.save_classification(ClassificationResult(**CLASSIFICATION), db_path=db)
        model = finance.build_model(FinancialAssumptions(upfront_cost=1, annual_running_cost=1, annual_benefit_at_full_scale=1))
        store.save_financial_model(model, run_id, db)
        self.assertEqual(store.get_run(run_id, db)["financial_model"], model)
        self.assertTrue(store.list_runs(db)[0]["has_financials"])


class Deck(unittest.TestCase):
    MODEL = finance.build_model(FinancialAssumptions(
        upfront_cost=500_000, annual_running_cost=100_000, annual_benefit_at_full_scale=400_000,
    ))

    def slides(self, data):
        return list(Presentation(io.BytesIO(data)).slides)

    def all_text(self, data):
        return "\n".join(
            shape.text_frame.text for s in self.slides(data) for shape in s.shapes if shape.has_text_frame
        )

    def test_full_deck_includes_every_section_and_exact_figures(self):
        data = deck.build_deck(
            ClassificationResult(**CLASSIFICATION), SystemReviewResult(**REVIEW), Roadmap(**ROADMAP),
            self.MODEL, date(2026, 11, 5),
        )
        text = self.all_text(data)
        for expected in ("Box 3", "Gartner lists it", "No center of excellence", "Form a small team",
                         "Phase 3: Business case check-in", "November 5, 2026",
                         finance.money(self.MODEL.scenarios[1].npv, "USD")):
            self.assertIn(expected, text)
        self.assertTrue(all(s.shapes.title.text_frame.text for s in self.slides(data)))

    def test_sections_without_results_are_left_out(self):
        text = self.all_text(deck.build_deck(ClassificationResult(**CLASSIFICATION)))
        self.assertNotIn("Gaps to close", text)
        self.assertNotIn("Phase 1", text)
        self.assertIn("No financial model is included", text)

    def test_box_1_has_no_readiness_slide(self):
        c = ClassificationResult(**{**CLASSIFICATION, "box": 1})
        self.assertNotIn("Davenport readiness", self.all_text(deck.build_deck(c)))

    def test_long_ai_text_flows_across_slides_without_losing_any(self):
        marker_gaps = [f"Gap number {i}. " + "This is a long explanation of the gap. " * 8 for i in range(30)]
        review = SystemReviewResult(**{
            **REVIEW,
            "gaps": marker_gaps,
            "recommended_change": "Recommendation sentence here. " * 200,
        })
        data = deck.build_deck(ClassificationResult(**CLASSIFICATION), review)
        text = self.all_text(data)
        for i in range(30):
            self.assertIn(f"Gap number {i}.", text)
        self.assertEqual(text.count("Recommendation sentence here."), 200)
        self.assertIn("Gaps to close first (1 of", text)

    def test_pages_fit_their_area(self):
        items = ["A long sentence that keeps going. " * 40, "Short.", "Medium item. " * 10]
        for page in deck.paginate(items, 10.0, 3.0):
            self.assertLessEqual(deck.estimated_height(page, 10.0, deck.BODY_PT), 3.0)

    def test_nothing_goes_past_the_slide_edges(self):
        data = deck.build_deck(
            ClassificationResult(**CLASSIFICATION), SystemReviewResult(**REVIEW), Roadmap(**ROADMAP), self.MODEL,
        )
        prs = Presentation(io.BytesIO(data))
        for number, slide in enumerate(prs.slides, start=1):
            for shape in slide.shapes:
                with self.subTest(slide=number, shape=shape.name):
                    self.assertLessEqual(shape.left + shape.width, prs.slide_width)
                    self.assertLessEqual(shape.top + shape.height, prs.slide_height)

    def test_strips_markdown_and_invalid_characters(self):
        c = ClassificationResult(**{**CLASSIFICATION, "justification": "**Bold** claim\x0b here"})
        text = self.all_text(deck.build_deck(c))
        self.assertIn("Bold claim here", text)
        self.assertNotIn("**", text)


if __name__ == "__main__":
    unittest.main()
