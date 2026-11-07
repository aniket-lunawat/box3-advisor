"""
Builds a business-case PowerPoint from a saved run. Everything comes straight
from the stored results, with no extra AI call, so the deck says exactly what the
dashboard says. Long AI-written text flows onto extra slides rather than being cut.
"""

from __future__ import annotations

import io
import math
import re
from datetime import date

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from . import finance
from .finance import FinancialModel
from .schema import DAVENPORT_STEPS, ClassificationResult, Roadmap, SystemReviewResult

INK = RGBColor(0x12, 0x2B, 0x2E)
PINE = RGBColor(0x0F, 0x4C, 0x4A)
MINT = RGBColor(0xE3, 0xF1, 0xEC)
AMBER = RGBColor(0xE2, 0xA6, 0x3B)
MUTED = RGBColor(0x55, 0x66, 0x68)
LINE = RGBColor(0xC9, 0xD6, 0xD3)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = RGBColor(0xA6, 0x3A, 0x2E)

HEAD_FONT = "Cambria"
BODY_FONT = "Calibri"
SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN = 0.6
CONTENT_TOP = 1.6
CONTENT_W = SLIDE_W - 2 * MARGIN
CONTENT_H = SLIDE_H - CONTENT_TOP - 0.55
BODY_PT = 16

BOX_MEANING = {1: "Manage the present", 2: "Selectively abandon the past", 3: "Create the future"}
BUSINESS_CASE = {
    "make_money": "Make money",
    "save_money": "Save money",
    "both": "Make and save money",
    "unclear": "Unclear from the evidence",
}
READINESS_LABELS = dict(zip(DAVENPORT_STEPS, (
    "Understand the technology",
    "Center of excellence",
    "Portfolio and business case",
    "Scale up and change management",
)))
PHASE_LABELS = {
    "quick_win": "Quick win",
    "proof_of_concept": "Proof of concept",
    "business_case_checkin": "Business case check-in",
    "change_management": "Change management",
    "scale_up": "Scale up",
}


def clean(text: str | None) -> str:
    """Removes Markdown emphasis and characters that aren't valid in a slide file."""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]", "", text or "")
    return re.sub(r"\*\*|__", "", text).strip()


def estimated_lines(text: str, width_in: float, pt: float) -> int:
    """Conservative wrapped-line count. Calibri averages under 0.5em per character."""
    chars_per_line = max(1, int(width_in * 72 / (pt * 0.5)))
    return sum(max(1, math.ceil(len(line) / chars_per_line)) for line in text.split("\n"))


def estimated_height(items: list[str], width_in: float, pt: float, gap_pt: float = 8) -> float:
    lines = sum(estimated_lines(item, width_in, pt) for item in items)
    return (lines * pt * 1.2 + max(0, len(items) - 1) * gap_pt) / 72


def _split_long_item(item: str, width_in: float, height_in: float, pt: float) -> list[str]:
    """Splits one item too long for a page, at sentence breaks if possible."""
    if estimated_height([item], width_in, pt) <= height_in:
        return [item]
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?;])\s+|\s+", item) if len(item) else []:
        candidate = f"{current} {sentence}".strip()
        if estimated_height([candidate], width_in, pt) > height_in and current:
            pieces.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def paginate(items: list[str], width_in: float, height_in: float, pt: float = BODY_PT) -> list[list[str]]:
    """Groups items into pages that fit the given area."""
    pages: list[list[str]] = [[]]
    for item in items:
        for piece in _split_long_item(item, width_in, height_in, pt):
            if pages[-1] and estimated_height(pages[-1] + [piece], width_in, pt) > height_in:
                pages.append([])
            pages[-1].append(piece)
    return pages


class _Deck:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width = Inches(SLIDE_W)
        self.prs.slide_height = Inches(SLIDE_H)
        self.title_only = self.prs.slide_layouts[5]

    def text(self, slide, x, y, w, h, text, pt=BODY_PT, color=INK, bold=False, font=BODY_FONT,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, name=None):
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        if name:
            box.name = name
        frame = box.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = anchor
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        paragraph = frame.paragraphs[0]
        paragraph.alignment = align
        run = paragraph.add_run()
        run.text = text
        run.font.size, run.font.name, run.font.bold = Pt(pt), font, bold
        run.font.color.rgb = color
        return box

    def bullets(self, slide, x, y, w, h, items, pt=BODY_PT, color=INK):
        """Real bullet paragraphs, so they stay editable in PowerPoint."""
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        for i, item in enumerate(items):
            paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            paragraph.space_after = Pt(8)
            properties = paragraph._p.get_or_add_pPr()
            properties.set("marL", str(Inches(0.25)))
            properties.set("indent", str(-Inches(0.25)))
            bullet = properties.makeelement(
                "{http://schemas.openxmlformats.org/drawingml/2006/main}buChar", {"char": "•"}
            )
            properties.append(bullet)
            run = paragraph.add_run()
            run.text = item
            run.font.size, run.font.name = Pt(pt), BODY_FONT
            run.font.color.rgb = color
        return box

    def shape(self, slide, kind, x, y, w, h, fill, name=None):
        shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
        shape.line.fill.background()
        shape.shadow.inherit = False
        if name:
            shape.name = name
        return shape

    def circle(self, slide, x, y, size, label, fill=PINE, color=WHITE, pt=16):
        shape = self.shape(slide, MSO_SHAPE.OVAL, x, y, size, size, fill)
        frame = shape.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        paragraph = frame.paragraphs[0]
        paragraph.alignment = PP_ALIGN.CENTER
        run = paragraph.add_run()
        run.text = label
        run.font.size, run.font.name, run.font.bold = Pt(pt), BODY_FONT, True
        run.font.color.rgb = color
        return shape

    def slide(self, title: str, dark: bool = False):
        slide = self.prs.slides.add_slide(self.title_only)
        background = slide.background.fill
        background.solid()
        background.fore_color.rgb = PINE if dark else WHITE
        heading = slide.shapes.title
        heading.left, heading.top = Inches(MARGIN), Inches(0.45)
        heading.width, heading.height = Inches(CONTENT_W), Inches(0.95)
        frame = heading.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = MSO_ANCHOR.TOP
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        paragraph = frame.paragraphs[0]
        paragraph.alignment = PP_ALIGN.LEFT
        run = paragraph.add_run()
        run.text = title
        run.font.size, run.font.name, run.font.bold = Pt(32), HEAD_FONT, True
        run.font.color.rgb = WHITE if dark else INK
        return slide

    def tile(self, slide, x, y, w, h, value, label, value_pt=30, fill=MINT, color=PINE):
        self.shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill).adjustments[0] = 0.08
        self.text(slide, x + 0.2, y + 0.18, w - 0.4, h * 0.55, value, value_pt, color, True, HEAD_FONT)
        self.text(slide, x + 0.2, y + h - 0.5, w - 0.4, 0.4, label, 13, MUTED)


def _paged_title(title: str, index: int, total: int) -> str:
    return title if total == 1 else f"{title} ({index + 1} of {total})"


def _title_slide(deck: _Deck, c: ClassificationResult, today: date, business_name: str = "") -> None:
    subject = clean(c.subject)
    if len(subject) > 90:
        subject = subject[:90].rsplit(" ", 1)[0] + "..."
    slide = deck.slide((subject[:1].upper() + subject[1:]) or "Business case", dark=True)
    slide.shapes.title.top = Inches(2.2)
    slide.shapes.title.height = Inches(1.6)
    title_run = slide.shapes.title.text_frame.paragraphs[0].runs[0]
    title_run.font.size = Pt(44)
    prepared_for = f" for {clean(business_name)}" if clean(business_name) else ""
    deck.text(slide, MARGIN, 4.0, CONTENT_W, 0.5, f"Business case{prepared_for}: Box 1/2/3 assessment and plan", 20, MINT)
    deck.text(slide, MARGIN, 6.5, CONTENT_W, 0.4,
              f"AI-assisted analysis from Box 3 Advisor, {today:%B} {today.day}, {today.year}",
              13, MINT)


def _call_slide(deck: _Deck, c: ClassificationResult) -> None:
    slide = deck.slide(f"This is a Box {c.box} call: {BOX_MEANING[c.box].lower()}")
    deck.shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, MARGIN, CONTENT_TOP, 3.6, 3.6, PINE).adjustments[0] = 0.05
    deck.text(slide, MARGIN, CONTENT_TOP + 0.75, 3.6, 1.2, f"Box {c.box}", 60, WHITE, True, HEAD_FONT, PP_ALIGN.CENTER)
    deck.text(slide, MARGIN + 0.2, CONTENT_TOP + 2.2, 3.2, 0.9, BOX_MEANING[c.box], 16, MINT, align=PP_ALIGN.CENTER)
    deck.text(slide, 4.7, CONTENT_TOP, 8.0, 3.6, clean(c.justification), 20)
    y = CONTENT_TOP + 3.9
    deck.tile(slide, MARGIN, y, 5.9, 1.25, c.confidence.capitalize(), "Confidence in this call", 24)
    deck.tile(slide, 6.83, y, 5.9, 1.25, BUSINESS_CASE[c.business_case], "Business case", 24)


def _evidence_slides(deck: _Deck, c: ClassificationResult) -> None:
    signals = [clean(s) for s in c.weak_signals if clean(s)]
    if not signals:
        return
    pages = paginate(signals, CONTENT_W - 0.25, CONTENT_H)
    for i, page in enumerate(pages):
        slide = deck.slide(_paged_title("The weak signals behind it", i, len(pages)))
        deck.bullets(slide, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page)


def _readiness_slide(deck: _Deck, c: ClassificationResult) -> None:
    slide = deck.slide("Davenport readiness: evidence so far")
    width = 5.9
    for i, step in enumerate(DAVENPORT_STEPS):
        found = c.davenport_readiness.get(step, False)
        y = CONTENT_TOP + i * 0.95
        deck.circle(slide, MARGIN, y, 0.6, "✓" if found else str(i + 1), PINE if found else LINE, WHITE if found else INK)
        deck.text(slide, MARGIN + 0.8, y, width - 0.8, 0.6, READINESS_LABELS[step], 18, anchor=MSO_ANCHOR.MIDDLE)
    deck.text(slide, MARGIN, CONTENT_TOP + 4.0, width, 0.5, "A check means the research found evidence of this step.", 12, MUTED)
    changing = clean(c.whats_changing)
    if changing:
        panel_x = MARGIN + width + 0.4
        panel_w = SLIDE_W - MARGIN - panel_x
        deck.shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, panel_x, CONTENT_TOP, panel_w, CONTENT_H, MINT).adjustments[0] = 0.03
        deck.text(slide, panel_x + 0.3, CONTENT_TOP + 0.25, panel_w - 0.6, 0.4, "What's changing", 18, PINE, True, HEAD_FONT)
        pages = paginate([changing], panel_w - 0.6, CONTENT_H - 1.0)
        deck.text(slide, panel_x + 0.3, CONTENT_TOP + 0.8, panel_w - 0.6, CONTENT_H - 1.0, pages[0][0])
        for i, page in enumerate(pages[1:], start=1):
            more = deck.slide(_paged_title("What's changing", i, len(pages)))
            deck.bullets(more, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page)


def _review_slides(deck: _Deck, r: SystemReviewResult) -> None:
    slide = deck.slide("Where the organization stands today")
    deck.text(slide, MARGIN, 1.1, CONTENT_W, 0.35, clean(r.company_or_team)[:120], 14, MUTED)
    tile_w, gap = 3.9, 0.215
    for i, (value, label) in enumerate((
        (r.profit_potential, "Profit potential"),
        (r.risk, "Risk"),
        (r.success_likelihood, "Likelihood of success"),
    )):
        deck.tile(slide, MARGIN + i * (tile_w + gap), CONTENT_TOP, tile_w, 1.25, value.capitalize(), label, 26)
    area = CONTENT_H - 1.55
    current = [clean(r.current_state_summary)]
    pages = paginate(current, CONTENT_W, area)
    deck.text(slide, MARGIN, CONTENT_TOP + 1.55, CONTENT_W, area, pages[0][0])
    extra = [item for page in pages[1:] for item in page] + [f"Management model: {clean(r.management_model)}"]
    pages = paginate(extra, CONTENT_W - 0.25, CONTENT_H)
    for i, page in enumerate(pages):
        more = deck.slide(_paged_title("Current state and management model", i, len(pages)))
        deck.bullets(more, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page)

    gaps = [clean(g) for g in r.gaps if clean(g)]
    if gaps:
        pages = paginate(gaps, CONTENT_W - 0.25, CONTENT_H)
        for i, page in enumerate(pages):
            more = deck.slide(_paged_title("Gaps to close first", i, len(pages)))
            deck.bullets(more, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page)

    pages = paginate([clean(r.recommended_change)], CONTENT_W, CONTENT_H, 18)
    for i, page in enumerate(pages):
        more = deck.slide(_paged_title("Recommended change", i, len(pages)))
        deck.text(more, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, "\n".join(page), 18)


def _roadmap_slides(deck: _Deck, roadmap: Roadmap) -> None:
    slide = deck.slide("The adoption roadmap, in Davenport's sequence")
    count = len(roadmap.phases)
    column = CONTENT_W / count
    size = 0.8
    y = CONTENT_TOP + 0.5
    line = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(MARGIN + column / 2), Inches(y + size / 2),
        Inches(MARGIN + column * (count - 0.5)), Inches(y + size / 2),
    )
    line.line.color.rgb = LINE
    line.line.width = Pt(2.5)
    for i, phase in enumerate(roadmap.phases):
        x = MARGIN + i * column
        deck.circle(slide, x + (column - size) / 2, y, size, str(i + 1), AMBER if i == 2 else PINE, INK if i == 2 else WHITE, 22)
        deck.text(slide, x + 0.1, y + 1.05, column - 0.2, 0.8, PHASE_LABELS[phase.phase], 17, INK, True, align=PP_ALIGN.CENTER)
    deck.text(slide, MARGIN, y + 2.2, CONTENT_W, 0.8,
              "Phase 3 is the finance gate: nothing scales until the business case holds up.", 18, PINE)
    deck.text(slide, MARGIN, y + 3.0, CONTENT_W, 0.5, "The next slides give the detail for each phase.", 14, MUTED)

    for number, phase in enumerate(roadmap.phases, start=1):
        items = [clean(phase.description)]
        if phase.owner_suggestion:
            items.append(f"Suggested owner: {clean(phase.owner_suggestion)}")
        if phase.risk_notes:
            items.append(f"Risks: {clean(phase.risk_notes)}")
        pages = paginate(items, CONTENT_W - 0.9, CONTENT_H)
        for i, page in enumerate(pages):
            more = deck.slide(_paged_title(f"Phase {number}: {PHASE_LABELS[phase.phase]}", i, len(pages)))
            deck.circle(more, MARGIN, CONTENT_TOP, 0.6, str(number), AMBER if number == 3 else PINE, INK if number == 3 else WHITE)
            deck.bullets(more, MARGIN + 0.9, CONTENT_TOP, CONTENT_W - 0.9, CONTENT_H, page)


def _financial_slide(deck: _Deck, model: FinancialModel) -> None:
    a = model.assumptions
    cur = a.currency
    base = next(s for s in model.scenarios if s.name == "Base")
    slide = deck.slide("The numbers rest on these assumptions")
    tile_w, gap = 3.9, 0.215
    for i, (value, label) in enumerate((
        (finance.money(base.npv, cur), f"Base NPV at {a.discount_rate:.0%} discount rate"),
        (finance.money(model.risk_adjusted_npv, cur), f"Risk-adjusted NPV at {a.success_probability:.0%} success"),
        (finance.payback_text(base.payback_year), "Base payback"),
    )):
        deck.tile(slide, MARGIN + i * (tile_w + gap), CONTENT_TOP, tile_w, 1.25, value, label, 24)

    rows = [("Scenario", "NPV", "Payback", "ROI over horizon")] + [
        (s.name, finance.money(s.npv, cur), finance.payback_text(s.payback_year), finance.roi_text(s.roi))
        for s in model.scenarios
    ]
    table_shape = slide.shapes.add_table(
        len(rows), 4, Inches(MARGIN), Inches(CONTENT_TOP + 1.5), Inches(CONTENT_W), Inches(1.6)
    )
    table_shape.name = "Scenario results"
    table = table_shape.table
    for r, row in enumerate(rows):
        for col, value in enumerate(row):
            cell = table.cell(r, col)
            cell.fill.solid()
            cell.fill.fore_color.rgb = PINE if r == 0 else (MINT if row[0] == "Base" else WHITE)
            paragraph = cell.text_frame.paragraphs[0]
            run = paragraph.add_run()
            run.text = value
            run.font.size, run.font.name, run.font.bold = Pt(14), BODY_FONT, r == 0
            run.font.color.rgb = WHITE if r == 0 else INK

    breakeven = (
        finance.money(model.breakeven_annual_benefit, cur)
        if model.breakeven_annual_benefit is not None else "n/a"
    )
    deck.text(slide, MARGIN, CONTENT_TOP + 3.3, CONTENT_W, 0.45,
              f"For the base case to break even, the benefit at full scale must reach {breakeven} a year.", 16, PINE, True)
    deck.text(slide, MARGIN, CONTENT_TOP + 3.8, CONTENT_W, 0.65,
              f"User-entered assumptions: upfront {finance.money(a.upfront_cost, cur)}; running "
              f"{finance.money(a.annual_running_cost, cur)} a year; benefit at full scale "
              f"{finance.money(a.annual_benefit_at_full_scale, cur)} a year; {a.years}-year horizon; "
              f"{a.ramp_up_years}-year ramp-up. {finance.SCENARIO_NOTE} If the bet fails, the upfront cost is lost.",
              12, MUTED)


def _value_slide(deck: _Deck, score) -> None:
    from .value import FACTOR_LABELS, FACTORS, TRAP_LABELS

    slide = deck.slide(f"Is it worth it? Value {score.total} out of {score.max_total}")
    deck.text(slide, MARGIN, 1.1, CONTENT_W, 0.35,
              "Value = Technology x Adoption x Strategic Alignment (Rogers & Sankaranarayanan, HBR 2026). "
              "The factors multiply, so the weakest one sets the ceiling.", 13, MUTED)
    tile_w, gap = 3.9, 0.215
    weakest = set(score.weakest)
    for i, name in enumerate(FACTORS):
        label = FACTOR_LABELS[name] + (" (weakest link)" if name in weakest else "")
        deck.tile(slide, MARGIN + i * (tile_w + gap), CONTENT_TOP, tile_w, 1.25, f"{score.factor(name).score} / 5", label, 26,
                  fill=MINT if name not in weakest else LINE)
    items = [f"{FACTOR_LABELS[n]}: {clean(score.factor(n).reasoning)}" for n in FACTORS]
    items.append(f"To raise the weakest link: {clean(score.raise_weakest_link)}")
    items += [f"Value trap: {TRAP_LABELS[t.trap]}. {clean(t.explanation)}" for t in score.traps]
    pages = paginate(items, CONTENT_W - 0.25, CONTENT_H - 1.55, 14)
    deck.bullets(slide, MARGIN, CONTENT_TOP + 1.55, CONTENT_W, CONTENT_H - 1.55, pages[0], 14)
    for i, page in enumerate(pages[1:], start=1):
        more = deck.slide(_paged_title("Is it worth it?", i, len(pages)))
        deck.bullets(more, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page, 14)


def _deep_dive_slides(deck: _Deck, report) -> None:
    from .deep_dive import PHASE_LABELS as DD_PHASES
    from .finance import INCOME_LINE_LABELS

    framing = [clean(report.current_state.summary)]
    if report.framing.pushback:
        framing.insert(0, f"Framing: {clean(report.framing.pushback)}")
    framing += [f"{o.horizon.replace('_', ' ')}: {clean(o.outlook)}" for o in report.outlook]
    pages = paginate(framing, CONTENT_W - 0.25, CONTENT_H)
    for i, page in enumerate(pages):
        slide = deck.slide(_paged_title(f"Today and where it's heading ({report.current_state.lifecycle_stage})", i, len(pages)))
        deck.bullets(slide, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page)
    for number, c in enumerate(report.changes, start=1):
        status = "Ready to start" if c.ready else "Not ready: missing " + ", ".join(c.missing_anchors())
        items = [
            f"Why: {clean(c.why)}", f"How: {clean(c.how)}", f"First step: {clean(c.first_step)}",
            f"Value driver: {clean(c.value_driver)}. Income statement: {INCOME_LINE_LABELS.get(c.income_statement_line, 'unknown')}. "
            f"Expected size: {clean(c.expected_size)}.",
            f"Metric: {clean(c.metric)} (baseline {clean(c.baseline)}). Signs off: {clean(c.signoff)}. Owner: {clean(c.owner)}.",
            f"Box {c.box} · effort {c.effort} · impact {c.impact} · {status}",
        ]
        pages = paginate(items, CONTENT_W - 0.25, CONTENT_H - 0.6, 14)
        for i, page in enumerate(pages):
            slide = deck.slide(_paged_title(f"Change {number}: {clean(c.what)[:70]}", i, len(pages)))
            deck.bullets(slide, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page, 14)
    plan = [f"{DD_PHASES[p.phase]} ({clean(p.duration)}): {'; '.join(clean(m) for m in p.milestones)}. "
            f"Kill criteria: {clean(p.kill_criteria)}" for p in report.phases]
    plan += [f"Risk: {clean(r.risk)} Early sign: {clean(r.warning_sign)}" for r in report.risks]
    pages = paginate(plan, CONTENT_W - 0.25, CONTENT_H, 14)
    for i, page in enumerate(pages):
        slide = deck.slide(_paged_title("How to implement it, and what could go wrong", i, len(pages)))
        deck.bullets(slide, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page, 14)


def _closing_slide(deck: _Deck, has_financials: bool) -> None:
    slide = deck.slide("Before relying on this", dark=True)
    items = [
        "This is an AI-assisted judgment on the evidence found, not a verified finding. Check the sources.",
        "Profit, risk and likelihood are qualitative ratings.",
        (
            "Financial figures are arithmetic on the assumptions shown, not a forecast. Have finance check them."
            if has_financials else "No financial model is included. Run one before the finance check-in."
        ),
        "Paywalled sources are included only if someone supplied them.",
    ]
    deck.bullets(slide, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, items, 20, WHITE)


def build_deck(
    classification: ClassificationResult,
    system_review: SystemReviewResult | None = None,
    roadmap: Roadmap | None = None,
    financial_model: FinancialModel | None = None,
    today: date | None = None,
    business_name: str = "",
    value_score=None,
    deep_dive=None,
) -> bytes:
    """
    Returns the .pptx file's bytes. Sections without results are left out.
    `value_score` is a value.ValueScore and `deep_dive` a deep_dive.DeepDive, when the Advisor made them.
    """
    deck = _Deck()
    _title_slide(deck, classification, today or date.today(), business_name)
    _call_slide(deck, classification)
    _evidence_slides(deck, classification)
    if value_score is not None:
        _value_slide(deck, value_score)
    if deep_dive is not None:
        _deep_dive_slides(deck, deep_dive)
    if classification.box == 3:
        _readiness_slide(deck, classification)
    if system_review:
        _review_slides(deck, system_review)
    if roadmap:
        _roadmap_slides(deck, roadmap)
    if financial_model:
        _financial_slide(deck, financial_model)
    _closing_slide(deck, financial_model is not None)
    output = io.BytesIO()
    deck.prs.save(output)
    return output.getvalue()


def build_intelligence_deck(report, check=None, today: date | None = None) -> bytes:
    """
    The investigation's report as slides. `report` is an intelligence_report.IntelligenceReport.
    It repeats the stored report without another AI call; long text flows onto extra slides.
    """
    from .intelligence_report import ADOPTION_LABELS, CLAIM_TYPE_LABELS, ROADMAP_LABELS

    def claim(c) -> str:
        return f"{clean(c.text)} [{CLAIM_TYPE_LABELS[c.claim_type]}{': ' + ', '.join(c.citations) if c.citations else ''}]"

    def bullet_slides(title: str, items: list[str], pt: int = 14) -> None:
        items = [i for i in items if i]
        if not items:
            return
        pages = paginate(items, CONTENT_W - 0.25, CONTENT_H, pt)
        for i, page in enumerate(pages):
            slide = deck.slide(_paged_title(title, i, len(pages)))
            deck.bullets(slide, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, page, pt)

    deck = _Deck()
    b, t, r, cl = report.brief, report.technology, report.recommendations, report.closing
    slide = deck.slide(f"{clean(b.entity_name)}: strategic intelligence", dark=True)
    deck.text(slide, MARGIN, CONTENT_TOP, CONTENT_W, 1.0, "Box 3 Advisor · Autonomous Business & Technology Intelligence", 18, WHITE)
    deck.text(slide, MARGIN, CONTENT_TOP + 1.0, CONTENT_W, 0.6, (today or date.today()).strftime("%B %d, %Y").replace(" 0", " "), 14, MINT)
    if check is not None:
        deck.text(slide, MARGIN, CONTENT_TOP + 1.7, CONTENT_W, 0.6,
                  f"{len(check.verdicts)} claims checked against their sources; {check.share_supported():.0%} fully supported.", 14, MINT)
    bullet_slides("Executive brief", [claim(b.overview)] + [f"Priority: {clean(p)}" for p in b.priorities]
                  + [claim(c) for c in b.challenges])
    bullet_slides("The business today", [claim(c) for c in b.current_position + b.business_model + b.products_and_operations
                                         + b.customers_and_markets + b.competitors + b.financial_snapshot])
    bullet_slides("Technology landscape", [
        f"{clean(x.name)} ({x.maturity}; {ADOPTION_LABELS[x.existing_adoption].lower()}): {claim(x.relevance)}"
        for x in t.technologies])
    bullet_slides("Strategic opportunity map", [f"Box 1 (improve the present): {clean(i)}" for i in t.opportunity_map.box_1]
                  + [f"Box 2 (abandon): {clean(i)}" for i in t.opportunity_map.box_2]
                  + [f"Box 3 (create the future): {clean(i)}" for i in t.opportunity_map.box_3])
    if r.no_major_investment:
        bullet_slides("No major technology investment is justified now", [clean(r.no_investment_reason)], 18)
    for rec in r.recommendations:
        bullet_slides(f"Recommendation {rec.rank}: {clean(rec.title)[:60]}", [
            f"Box {rec.box} · {clean(rec.technology)} · feasibility {rec.feasibility} · confidence {rec.confidence}",
            f"Problem: {claim(rec.business_problem)}", f"Rationale: {claim(rec.rationale)}",
            f"Expected benefits: {clean(rec.expected_benefits)}", f"Risks: {'; '.join(clean(x) for x in rec.risks)}",
        ])
    for bp in report.blueprints:
        bullet_slides(f"How to implement recommendation {bp.recommendation_rank}", [
            f"What: {clean(bp.what)}", f"Where: {clean(bp.where)}", f"How it works: {clean(bp.how_it_works)}",
            f"When: {clean(bp.when)}", f"Who: {clean(bp.who)}", f"Cost: {clean(bp.cost)}", f"Benefit: {clean(bp.benefit)}",
            f"Build, buy or partner: {bp.build_buy_partner.choice}. {clean(bp.build_buy_partner.reason)}",
            f"Pilot: {clean(bp.pilot_design)}", f"Assumptions (not verified): {'; '.join(clean(a) for a in bp.assumptions)}",
        ], 12)
    bullet_slides("Implementation roadmap", [
        f"{ROADMAP_LABELS[p.phase]}: {'; '.join(clean(m) for m in p.milestones)}. Owner: {clean(p.owner)}. "
        f"Go/no-go: {clean(p.go_no_go)}" for p in cl.roadmap], 13)
    bullet_slides("Outlook (forecasts, not facts)", [f"{o.horizon.replace('_', ' ')}: {clean(o.scenario)}" for o in cl.outlook])
    bullet_slides("Limitations", [clean(x) for x in cl.limitations]
                  + ([f"Still flagged by the checker: {clean(p)}" for p in check.problems()] if check else []))
    slide = deck.slide("Final recommendation", dark=True)
    deck.bullets(slide, MARGIN, CONTENT_TOP, CONTENT_W, CONTENT_H, [clean(cl.final_recommendation)], 20, WHITE)
    output = io.BytesIO()
    deck.prs.save(output)
    return output.getvalue()
