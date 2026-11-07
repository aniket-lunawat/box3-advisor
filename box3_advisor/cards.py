"""
Result cards for the Advisor chat and the Analysis page. Each card shows one
result as charts and short text, with details folded away.

Everything from Claude, the web or the user goes through ui.e() or ui.md()
before it's shown.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from . import advisor_tools, charts, finance, store, ui
from .checker import VERDICT_LABELS
from .deep_dive import PHASE_LABELS as DD_PHASE_LABELS
from .evidence import PREFIX_LABELS
from .finance import INCOME_LINE_LABELS
from .schema import ClassificationResult, Roadmap, SystemReviewResult
from .value import FACTOR_LABELS, FACTORS, TRAP_LABELS, ValueScore

BUSINESS_CASE = {"make_money": "Make money", "save_money": "Save money", "both": "Make and save money", "unclear": "Unclear so far"}
ROADMAP_LABELS = {
    "quick_win": "Quick win", "proof_of_concept": "Proof of concept", "business_case_checkin": "Finance check-in",
    "change_management": "Change management", "scale_up": "Scale up",
}
STAGE_LABELS = {"emerging": "Emerging", "growing": "Growing", "mature": "Mature", "declining": "Declining"}
HORIZON_LABELS = {"1_year": "In 1 year", "3_years": "In 3 years", "5_years": "In 5 years"}


def _key(*parts) -> str:
    return "_".join(str(p) for p in parts)


def classification_card(c: ClassificationResult) -> None:
    ui.box_cards(c.box)
    ui.render(f'<div class="verdict">{ui.e(c.justification)}</div>')
    left, right = st.columns(2)
    with left:
        ui.level_tile("Confidence in this call", c.confidence)
    with right:
        ui.tile("Business case", BUSINESS_CASE[c.business_case])
    if c.weak_signals:
        with st.expander(f"Evidence behind the call ({len(c.weak_signals)} signals)"):
            for signal in c.weak_signals:
                ui.signal_row(signal)


def value_card(score: ValueScore) -> None:
    total, weakest = st.columns([1, 2])
    with total:
        ui.tile("Value score", f"{score.total} / {score.max_total}", "Technology × adoption × alignment")
    with weakest:
        names = " and ".join(FACTOR_LABELS[f].lower() for f in score.weakest)
        ui.tile("Weakest link", names.capitalize(), score.raise_weakest_link[:160])
    st.altair_chart(charts.value_equation_chart(score), width="stretch")
    if score.traps:
        ui.render("".join(ui.badge("Trap: " + TRAP_LABELS[t.trap], charts.STATUS["outdated"]) for t in score.traps))
        for t in score.traps:
            st.caption(f"{TRAP_LABELS[t.trap]}: {ui.md(t.explanation)}")
    lines = [INCOME_LINE_LABELS[line] for line in score.income_statement_lines]
    if lines or score.value_drivers_moved:
        st.caption(
            ("Moves: " + ", ".join(score.value_drivers_moved) if score.value_drivers_moved else "")
            + (" · " if lines and score.value_drivers_moved else "")
            + ("Income statement: " + ", ".join(lines) if lines else "")
        )
    with st.expander("Why each score"):
        for f in FACTORS:
            factor = score.factor(f)
            st.markdown(f"**{FACTOR_LABELS[f]} {factor.score}/5.** {ui.md(factor.reasoning)}")


def research_card(event: dict) -> None:
    sources = "".join(
        ui.badge(f"{PREFIX_LABELS.get(prefix, prefix)}: {n}") for prefix, n in sorted(event.get("by_source", {}).items())
    )
    ui.render(f'<div class="card"><h4>Researched: {ui.e(event.get("question", ""))}</h4>'
              f'<p>{event.get("new", 0)} new pieces of evidence</p><div style="margin-top:8px">{sources}</div></div>')
    if event.get("summary"):
        with st.expander("The research agent's summary (unverified)"):
            st.write(ui.md(event["summary"]))


def trend_card(event: dict) -> None:
    st.markdown(f"**Research papers per year: {ui.md(event['topic'])}** {ui.chips([event.get('id', '')])}",
                unsafe_allow_html=True)
    st.altair_chart(charts.trend_chart(event["counts"]), width="stretch")
    st.caption("From OpenAlex. The last year is only partly counted, so it's drawn hollow.")


def review_card(r: SystemReviewResult) -> None:
    one, two, three = st.columns(3)
    with one:
        ui.level_tile("Profit potential", r.profit_potential)
    with two:
        ui.level_tile("Risk", r.risk, bad_when_high=True)
    with three:
        ui.level_tile("Likelihood of success", r.success_likelihood)
    short, rest = ui.headline(r.recommended_change, 140)
    st.markdown(f"**Recommended move:** {ui.md(short)}")
    with st.expander(f"{len(r.gaps)} gaps to close"):
        for gap in r.gaps:
            st.markdown(f"- {ui.md(gap)}")
        if rest:
            st.write(ui.md(rest))


def roadmap_card(r: Roadmap, key: str) -> None:
    labels = [ROADMAP_LABELS[p.phase] for p in r.phases]
    ui.stepper(labels, done=0)
    for label, phase in zip(labels, r.phases):
        with st.expander(label):
            st.write(ui.md(phase.description))
            if phase.owner_suggestion:
                st.markdown(f"**Owner:** {ui.md(phase.owner_suggestion)}")
            if phase.risk_notes:
                st.markdown(f"**Risks:** {ui.md(phase.risk_notes)}")


def finance_card(model: finance.FinancialModel, key: str) -> None:
    cur = model.assumptions.currency
    base = next(s for s in model.scenarios if s.name == "Base")
    a, b, c = st.columns(3)
    with a:
        ui.tile("Base NPV", finance.money(base.npv, cur))
    with b:
        ui.tile("Risk-adjusted NPV", finance.money(model.risk_adjusted_npv, cur), f"At {model.assumptions.success_probability:.0%} chance")
    with c:
        ui.tile("Payback", finance.payback_text(base.payback_year))
    rows = finance.sensitivity(model.assumptions)
    st.markdown("**What moves NPV most** (each input ±20%, ramp-up ±1 year)")
    st.altair_chart(charts.tornado_chart(rows, base.npv, cur), width="stretch")
    estimated = model.assumptions.estimated
    if estimated:
        ui.render("".join(ui.fact_badge("estimated") + f" <span class='usage'>{ui.e(finance.ASSUMPTION_LABELS[k])}: {ui.e(v)}</span><br>"
                          for k, v in estimated.items()))
    with st.expander("Cash over time"):
        st.altair_chart(charts.cash_flow_chart(model), width="stretch")
        st.caption(finance.SCENARIO_NOTE)


def deck_card(event: dict, key: str) -> None:
    path = Path(event.get("path", ""))
    try:
        inside = path.resolve().is_relative_to(advisor_tools.DECK_DIR.resolve())
    except OSError:
        inside = False
    if inside and path.exists():
        st.download_button(
            f"Download {path.name}", data=path.read_bytes(), file_name=path.name, key=_key("deck", key),
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation", type="primary",
        )
    else:
        st.caption("The deck file is no longer there. Ask the Advisor to build it again.")


def _links(evidence) -> dict[str, str]:
    return {i: item.url for i, item in evidence.items.items() if item.url}


def deep_dive_card(saved: dict, key: str) -> None:
    report, check, evidence = saved["report"], saved["check"], saved["evidence"]
    links = _links(evidence)
    ready = sum(c.ready for c in report.changes)
    status = "Checker passed" if check.passed else f"{len(check.problems())} issues flagged"
    ui.render(
        f'<div class="section-label">Deep-dive · {saved["rounds"]} draft(s) · {ui.e(status)} · '
        f'{check.share_supported():.0%} of claims supported</div>'
    )
    if report.framing.pushback:
        ui.render(f'<div class="card" style="border-left:3px solid var(--accent)"><h4>A different framing</h4>'
                  f'<p>{ui.e(report.framing.pushback)}</p></div>')
        st.write("")
    overview, changes, plan, checker_tab, sources = st.tabs(["Overview", f"Changes ({ready}/{len(report.changes)} ready)", "Plan", "Checker", "Evidence"])

    with overview:
        ui.render(
            ui.box_badge(report.overall_box) + " " + ui.badge(f"Life cycle: {STAGE_LABELS[report.current_state.lifecycle_stage]}")
            + f'<div class="verdict" style="margin-top:8px">{ui.e(report.current_state.summary)} '
            f'{ui.chips(report.current_state.citations, links)}</div>'
        )
        cols = st.columns(3)
        for col, o in zip(cols, report.outlook):
            with col:
                ui.render(f'<div class="tile"><div class="label">{HORIZON_LABELS[o.horizon]}</div>'
                          f'<div style="font-size:.88rem">{ui.e(o.outlook)} {ui.chips(o.citations, links)}</div></div>')
        st.markdown("**Weak signals**")
        for s in report.weak_signals:
            ui.render(f'<div class="signal">{ui.badge(s.strength.capitalize())} {ui.e(s.signal)} {ui.chips(s.citations, links)}</div>')
        st.markdown("**Threats**")
        for t in report.threats:
            ui.render(f'<div class="signal">{ui.e(t.threat)} {ui.chips(t.citations, links)}</div>')
        mix = [(1, report.box_mix.box_1), (2, report.box_mix.box_2), (3, report.box_mix.box_3)]
        st.markdown("**Box mix**")
        for box, text in mix:
            if text.strip():
                ui.render(f'<div class="signal">{ui.box_badge(box)} {ui.e(text)}</div>')

    with changes:
        chart = charts.impact_effort_chart(report.changes)
        if chart is not None:
            st.altair_chart(chart, width="stretch")
        for i, c in enumerate(report.changes, 1):
            state = ui.badge("Ready to start", charts.STATUS["supported"]) if c.ready else ui.badge(
                "Not ready: missing " + ", ".join(c.missing_anchors()), charts.STATUS["outdated"])
            line = INCOME_LINE_LABELS.get(c.income_statement_line, "Unknown")
            grid = "".join(
                f'<div><div class="k">{k}</div>{ui.e(v)}</div>' for k, v in (
                    ("Value driver", c.value_driver), ("Income statement", line), ("Expected size", c.expected_size),
                    ("Metric", c.metric), ("Baseline", c.baseline), ("Signs off", c.signoff),
                    ("Owner", c.owner), ("Effort", c.effort.capitalize()), ("Impact", c.impact.capitalize()),
                )
            )
            ui.render(
                f'<div class="change"><div class="top">{ui.box_badge(c.box)}{state}</div>'
                f'<h4>{i}. {ui.e(c.what)}</h4><div style="font-size:.9rem;color:var(--ink-2)">{ui.e(c.why)} '
                f'{ui.chips(c.citations, links)}</div><div class="grid">{grid}</div></div>'
            )
            with st.expander(f"How, and the first step for change {i}"):
                st.write(ui.md(c.how))
                st.markdown(f"**First step:** {ui.md(c.first_step)}")
        if report.value_traps_avoided:
            st.markdown("**Ideas dropped as low-value**")
            for d in report.value_traps_avoided:
                ui.render(f'<div class="signal">{ui.badge(TRAP_LABELS[d.trap])} {ui.e(d.idea)}: {ui.e(d.why)}</div>')

    with plan:
        labels = [DD_PHASE_LABELS[p.phase] for p in report.phases]
        ui.stepper(labels, done=0)
        for label, p in zip(labels, report.phases):
            with st.expander(f"{label} · {p.duration}"):
                for m in p.milestones:
                    st.markdown(f"- {ui.md(m)}")
                st.markdown(f"**Kill criteria:** {ui.md(p.kill_criteria)}")
        st.markdown("**Risks**")
        for r in report.risks:
            ui.render(f'<div class="signal"><b>{ui.e(r.risk)}</b> {ui.chips(r.citations, links)}<br>'
                      f'<span class="usage">Early sign: {ui.e(r.warning_sign)} · Mitigation: {ui.e(r.mitigation)}</span></div>')
        st.markdown("**Assumptions it rests on**")
        for a in report.assumptions:
            ui.render(f'<div class="signal">{ui.fact_badge(a.status)} {ui.e(a.assumption)} {ui.chips(a.citations, links)}</div>')
        if report.change_our_mind:
            st.markdown("**What would change our mind**")
            for item in report.change_our_mind:
                st.markdown(f"- {ui.md(item)}")
        if report.open_questions:
            st.markdown("**Open questions**")
            for item in report.open_questions:
                st.markdown(f"- {ui.md(item)}")

    with checker_tab:
        counts = charts.verdict_counts(check.verdicts)
        ui.render(" ".join(ui.verdict_badge(row.Key, f"{row.Verdict}: {row.Claims}") for row in counts.itertuples()))
        problems = check.problems()
        if problems:
            st.markdown("**Still flagged after the last round**")
            for p in problems:
                st.markdown(f"- {ui.md(p)}")
        else:
            st.caption("No problems left after checking.")
        with st.expander("Every claim's verdict"):
            st.dataframe(pd.DataFrame([{"Claim": v.claim_id, "Verdict": VERDICT_LABELS[v.verdict], "Note": v.note}
                                       for v in check.verdicts]), hide_index=True, width="stretch")

    with sources:
        cited = report.all_citations()
        rows = [evidence.get(i) for i in cited if evidence.get(i)]
        st.dataframe(pd.DataFrame([{"ID": r.id, "Type": r.kind, "Title": r.title, "Date": r.date, "Link": r.url}
                                   for r in rows]), hide_index=True, width="stretch",
                     column_config={"Link": st.column_config.LinkColumn("Link")})
        st.caption(f"{len(rows)} sources cited, out of {len(evidence)} gathered.")


def watch_card(report: dict) -> None:
    title = f"Watch: {report['subject']}" + (" (first check)" if report.get("first_check") else "")
    flag = ui.badge("Worth reassessing", charts.STATUS["outdated"]) if report.get("reassess") else ""
    ui.render(f'<div class="card"><h4>{ui.e(title)}</h4><p>{ui.e(report["headline"])}</p>'
              f'<div style="margin-top:8px">{flag}</div></div>')
    for s in report.get("new_signals", []):
        ui.render(f'<div class="signal">{ui.badge(s["strength"].capitalize())} {ui.e(s["signal"])} '
                  f'<span class="usage">{ui.e(s["why_it_matters"])}</span> {ui.chips(s["citations"])}</div>')
    for label, items in (("Getting stronger", report.get("getting_stronger", [])), ("Gone quiet", report.get("gone_quiet", []))):
        if items:
            st.markdown(f"**{label}**")
            for item in items:
                st.markdown(f"- {ui.md(item)}")


def render_event_card(event: dict, key: str, db_path=None) -> None:
    """Draws a card event from the Advisor."""
    kind = event.get("card")
    if kind == "research":
        research_card(event)
    elif kind == "trend":
        trend_card(event)
    elif kind == "finance":
        finance_card(finance.FinancialModel.model_validate(event["model"]), key)
    elif kind == "deck":
        deck_card(event, key)
    elif kind == "watch":
        watch_card(event["report"])
    elif kind in ("classification", "value", "review", "roadmap", "deep_dive"):
        run = store.get_run(event["run_id"], db_path)
        if run is None:
            st.caption("This analysis was deleted.")
        elif kind == "classification":
            classification_card(ClassificationResult.model_validate(event["result"]))
        elif kind == "value":
            value_card(ValueScore.model_validate(event["result"]))
        elif kind == "review":
            review_card(SystemReviewResult.model_validate(event["result"]))
        elif kind == "roadmap":
            roadmap_card(Roadmap.model_validate(event["result"]), key)
        elif run["deep_dive"]:
            deep_dive_card(run["deep_dive"], key)
