"""
The investigation screens: Discover (enter a name), Investigate (the agent's live
activity) and Insights (the finished report as a workspace, with follow-ups).

Every activity row shown here comes from a real runtime event, and every chart
from the agent's recorded opportunities and report. Untrusted text is escaped
(ui.e, ui.md) before it's shown.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from . import charts, deck, finance, intelligence_report as ir, investigation, store, ui
from .intelligence_report import ADOPTION_LABELS, CLAIM_TYPE_LABELS, ROADMAP_LABELS

ACTIVITY_LABELS = {
    "update_plan": "Planning the investigation",
    "identify_entity": "Identifying the business",
    "recall_investigations": "Checking earlier investigations",
    "research": "Researching",
    "research_trend": "Measuring technology maturity",
    "search_library": "Consulting the strategy library",
    "read_library_entry": "Reading the strategy library",
    "record_findings": "Recording findings",
    "note_gaps": "Noting research gaps",
    "check_existing_adoption": "Checking existing technology use",
    "record_opportunities": "Evaluating opportunities",
    "decide_opportunities": "Prioritizing opportunities",
    "calculate_finance": "Modelling the financials",
    "write_intelligence_report": "Writing and verifying the report",
    "get_report_section": "Reading the report",
    "record_user_decision": "Recording your decision",
    "report": "Writing and verifying the report",
}


def activity_label(tool: str) -> str:
    if tool.startswith("research ·"):
        return "Researching: " + tool.split("·", 1)[1].strip().replace("_", " ")
    return ACTIVITY_LABELS.get(tool, tool.replace("_", " ").capitalize())


# --- Discover ------------------------------------------------------------------------

def discover(can_call_api: bool) -> tuple[str, str, list] | None:
    """The homepage. Returns (name, typed context, uploaded files) when the user submits."""
    _, middle, _ = st.columns([1, 6, 1])
    with middle:
        ui.render(
            '<div class="discover"><div class="product">BOX 3 ADVISOR</div>'
            '<div class="tagline">Autonomous Business &amp; Technology Intelligence</div>'
            "<h1>Discover what's next for your business.</h1>"
            "<p>Enter a company or product name to uncover emerging technologies, strategic opportunities, "
            "and actionable implementation plans.</p></div>"
        )
        with st.form("discover_form", border=False):
            name = st.text_input("Company or product", placeholder="Enter a company or product name...",
                                 label_visibility="collapsed")
            with st.expander("+ Add Business Context (optional)"):
                st.caption("Confidential context improves the analysis. It's sent to Claude, but never to search "
                           "services. Nothing here is required.")
                typed = st.text_area("Context", height=110, placeholder="Goals, challenges, existing systems, figures...",
                                     label_visibility="collapsed")
                files = st.file_uploader("Documents (PDF, Markdown or text)", type=["pdf", "md", "txt"],
                                         accept_multiple_files=True)
            submitted = st.form_submit_button("Generate AI Insights →", type="primary", width="stretch",
                                              disabled=not can_call_api)
        if submitted:
            if not name.strip():
                st.error("Enter a company or product name.")
                return None
            return name.strip(), typed, files or []
        recent = store.list_intelligence_reports()[:4]
        if recent:
            st.markdown('<div class="section-label">Recent investigations</div>', unsafe_allow_html=True)
            for row in recent:
                st.button(f"{row['entity_name']} · {row['created_at'][:10]}", key=f"recent_{row['report_id']}",
                          on_click=_open_report_conversation, args=(row["conversation_id"],), width="stretch")
    return None


def _open_report_conversation(conversation_id: str | None) -> None:
    conv = store.get_conversation(conversation_id) if conversation_id else None
    if conv:
        st.session_state["investigation"] = conv
        st.query_params.pop("investigation", None)


# --- Investigate (live) ----------------------------------------------------------------

def run_live(conv, message: str, respond) -> str | None:
    """Runs one agent message, showing its real activity as it happens. Returns an error, if any."""
    status = st.status("Starting the investigation...", expanded=True)
    counter = {"n": 0}

    def on_event(event: dict) -> None:
        kind = event["type"]
        with status:
            if kind == "step":
                counter["n"] += 1
                label = activity_label(event["tool"])
                status.update(label=f"{label}  ·  step {counter['n']}", expanded=True)
                mark = "✓" if event["ok"] else "✗"
                detail = f" — {event['target'][:90]}" if event.get("target") else ""
                st.markdown(f"{mark} **{ui.md(label)}**{ui.md(detail)}")
            elif kind == "plan":
                ui.plan(event["steps"])
            elif kind == "card" and event["card"] == "entity":
                e = event["entity"]
                st.markdown(f"**Identified:** {ui.md(e['canonical_name'])} ({e['kind']}, {e['confidence']} confidence)")
            elif kind == "text" and event["role"] == "assistant":
                st.caption(ui.md(event["text"][:400]))
            elif kind == "notice":
                st.warning(ui.md(event["text"]))

    try:
        respond(conv, message, on_event)
    except RuntimeError as e:
        status.update(label="The investigation stopped", state="error", expanded=True)
        return str(e)
    status.update(label="Investigation complete", state="complete", expanded=False)
    return None


# --- Insights --------------------------------------------------------------------------

def _claim(c: ir.Claim, links: dict, verdicts: dict) -> str:
    verdict = verdicts.get(id(c))
    flag = ' <span class="claim-tag flag">✗ not supported by its sources</span>' if verdict in ("not_supported", "outdated") else ""
    check = ' <span class="claim-tag">✓ checked</span>' if verdict == "supported" else ""
    return (f'{ui.e(c.text)} <span class="claim-tag">{CLAIM_TYPE_LABELS[c.claim_type]}</span>'
            f'{ui.chips(c.citations, links)}{check}{flag}')


def _claims(items, links, verdicts) -> None:
    for c in items:
        ui.render(f'<div class="signal">{_claim(c, links, verdicts)}</div>')


def activity_view(conv) -> None:
    plans = [e for e in conv.events if e["type"] == "plan"]
    if plans:
        st.markdown("**Plan, as it changed**")
        for n, p in enumerate(plans, 1):
            with st.expander(f"Plan version {n}", expanded=n == len(plans)):
                ui.plan(p["steps"])
    st.markdown("**Every action the agent took**")
    rows = [e for e in conv.events if e["type"] == "step" and not e["tool"].startswith("research ·")]
    for n, e in enumerate(rows, 1):
        label = f"{n}. {activity_label(e['tool'])}{' — ' + e['target'][:70] if e.get('target') else ''}"
        with st.expander(("✓ " if e["ok"] else "✗ ") + label):
            if e.get("why"):
                st.markdown(f"**Why:** {ui.md(e['why'])}")
            st.markdown(f"**Result:** {ui.md(e['outcome'])}")
    sub = [e for e in conv.events if e["type"] == "step" and e["tool"].startswith("research ·")]
    if sub:
        with st.expander(f"All {len(sub)} research sub-steps (searches and documents read)"):
            st.dataframe(pd.DataFrame([{"Action": e["tool"].split("·", 1)[1].strip(), "On": e["target"],
                                        "Result": e["outcome"], "OK": "yes" if e["ok"] else "no"} for e in sub]),
                         hide_index=True, width="stretch")


def workspace(conv, saved: dict | None) -> None:
    """The finished investigation: report tabs, charts, downloads and the activity record."""
    task = conv.task
    entity = task.get("entity") or {}
    title = entity.get("canonical_name") or task.get("objective", "Investigation")
    status = task.get("report_status", "not_started")
    pill = {"verified": '<span class="status-pill ok">✓ Verified by the checker</span>',
            "flagged": '<span class="status-pill">Some claims flagged by the checker</span>'}.get(
        status, '<span class="status-pill">No report yet</span>')
    ui.render(f'<div class="eyebrow">Intelligence report</div><h1 style="margin:0">{ui.e(title)}</h1>'
              f'<div style="margin:8px 0 4px">{pill}</div>')
    if entity.get("alternatives"):
        st.caption("This name could also mean: " + "; ".join(entity["alternatives"]) + ". Investigate one of those "
                   "from Discover if this isn't the one you meant.")

    opps = [o for o in task.get("opportunities", []) if not investigation.is_superseded(o)]
    check = saved["check"] if saved else None
    metrics = [
        ("Findings", str(len(task.get("findings", []))), "Each with a claim type"),
        ("Evidence", str(len(conv.evidence)), "Sources gathered"),
        ("Opportunities", f"{sum(o['decision'] == 'prioritize' for o in opps)} of {len(opps)}", "Prioritized"),
        ("Claims supported", f"{check.share_supported():.0%}" if check else "—",
         f"{len(check.verdicts)} checked" if check else "Not checked yet"),
    ]
    ui.render('<div class="metric-row">' + "".join(
        f'<div class="tile ambient-glow-card"><div class="label">{ui.e(a)}</div><div class="value">{ui.e(b)}</div>'
        f'<div class="hint">{ui.e(c)}</div></div>' for a, b, c in metrics) + "</div>")

    if not saved:
        st.info("The agent hasn't written a report yet. Ask it to continue below.")
        activity_view(conv)
        return

    report, evidence = saved["report"], saved["evidence"]
    links = {i: item.url for i, item in evidence.items.items() if item.url}
    verdicts = ir.verdict_index(report, check)
    b, t, r, cl = report.brief, report.technology, report.recommendations, report.closing

    tabs = st.tabs(["Executive brief", "Business", "Technology", "Opportunities", "Recommendations",
                    "Implementation", "Roadmap", "Sources & checks", "Agent activity"])
    with tabs[0]:
        ui.render(f'<div class="card ambient-glow-border"><p style="font-size:1.02rem;color:var(--ink)">'
                  f'{_claim(b.overview, links, verdicts)}</p></div>')
        st.markdown("**Recommended priorities**")
        for p in b.priorities:
            st.markdown(f"- {ui.md(p)}")
        st.markdown("**Most important challenges**")
        _claims(b.challenges, links, verdicts)
        st.markdown("**Final recommendation**")
        st.write(ui.md(cl.final_recommendation))
    with tabs[1]:
        for label, items in (("Where it stands", b.current_position), ("Business model", b.business_model),
                             ("Products and operations", b.products_and_operations),
                             ("Customers and markets", b.customers_and_markets), ("Competitors", b.competitors),
                             ("Financial snapshot", b.financial_snapshot)):
            if items:
                st.markdown(f"**{label}**")
                _claims(items, links, verdicts)
    with tabs[2]:
        chart = charts.maturity_chart(t.technologies)
        if chart is not None:
            st.markdown("**Technology maturity, and whether it's already in use** (filled = in use or partly)")
            st.altair_chart(chart, width="stretch")
        for tech in t.technologies:
            with st.expander(f"{tech.name} · {tech.maturity} · {ADOPTION_LABELS[tech.existing_adoption]}"):
                ui.render(_claim(tech.relevance, links, verdicts))
                st.caption(f"Limitations: {ui.md(tech.limitations)}")
    with tabs[3]:
        ranking = charts.opportunity_ranking_chart(opps)
        if ranking is not None:
            st.markdown("**Opportunity quality = problem importance × technology capability × feasibility** (each 1 to 5)")
            st.altair_chart(ranking, width="stretch")
            matrix = charts.opportunity_matrix(opps)
            st.markdown("**Impact against effort** (filled = prioritized)")
            st.altair_chart(matrix, width="stretch")
        st.markdown("**The three-box map**")
        for box, items in ((1, t.opportunity_map.box_1), (2, t.opportunity_map.box_2), (3, t.opportunity_map.box_3)):
            for item in items:
                ui.render(f'<div class="signal">{ui.box_badge(box)} {ui.e(item)}</div>')
        with st.expander("Why each opportunity was prioritized, put off or rejected"):
            for o in opps:
                st.markdown(f"**{o['id']} {ui.md(o['title'])}**: {charts.DECISION_LABELS.get(o['decision'])}. "
                            f"{ui.md(o['decision_reason'])}")
    with tabs[4]:
        if r.no_major_investment:
            ui.render(f'<div class="card ambient-glow-border"><h4>No major technology investment is justified now</h4>'
                      f'<p>{ui.e(r.no_investment_reason)}</p></div>')
        for rec in r.recommendations:
            ui.render(
                f'<div class="change {"ambient-glow-border" if rec.rank == 1 else ""}"><div class="top">{ui.box_badge(rec.box)}'
                f'{ui.badge("Feasibility " + rec.feasibility)}{ui.badge("Confidence " + rec.confidence)}</div>'
                f'<h4>{rec.rank}. {ui.e(rec.title)}</h4><div style="font-size:.86rem;color:var(--muted)">{ui.e(rec.technology)}</div>'
                f'<div style="margin-top:8px"><b>Problem:</b> {_claim(rec.business_problem, links, verdicts)}</div>'
                f'<div style="margin-top:6px"><b>Rationale:</b> {_claim(rec.rationale, links, verdicts)}</div>'
                f'<div style="margin-top:6px"><b>Expected benefits:</b> {ui.e(rec.expected_benefits)}</div>'
                f'<div style="margin-top:6px"><b>Risks:</b> {ui.e("; ".join(rec.risks))}</div></div>'
            )
        if r.rejected:
            with st.expander(f"{len(r.rejected)} alternatives rejected or put off"):
                for x in r.rejected:
                    st.markdown(f"- **{ui.md(x.title)}**: {ui.md(x.reason)}")
    with tabs[5]:
        if not report.blueprints:
            st.caption("No implementation blueprint: no recommendation was made.")
        for bp in report.blueprints:
            rec = next((x for x in r.recommendations if x.rank == bp.recommendation_rank), None)
            st.markdown(f"### {bp.recommendation_rank}. {ui.md(rec.title if rec else '')}")
            grid = [("What", bp.what), ("Where", bp.where), ("When", bp.when), ("Who", bp.who), ("Cost", bp.cost),
                    ("Benefit", bp.benefit)]
            for label, value in grid:
                st.markdown(f"**{label}:** {ui.md(value)}")
            with st.expander("How it works, and what it needs"):
                for label, value in (("How it works", bp.how_it_works), ("Infrastructure", bp.infrastructure),
                                     ("Data", bp.data_requirements), ("Integration", bp.integration),
                                     ("Skills", bp.skills),
                                     ("Build, buy or partner", f"{bp.build_buy_partner.choice}: {bp.build_buy_partner.reason}")):
                    st.markdown(f"**{label}:** {ui.md(value)}")
            with st.expander("Pilot, testing, deployment and scaling"):
                for label, value in (("Pilot design", bp.pilot_design), ("Testing", bp.testing),
                                     ("Deployment", bp.deployment), ("Scaling", bp.scaling), ("Risk", bp.risk)):
                    st.markdown(f"**{label}:** {ui.md(value)}")
            st.caption("Proposed design. Assumptions not verified: " + "; ".join(bp.assumptions))
        if report.financial_model:
            st.markdown("### Illustrative financials (the agent's stated assumptions)")
            from .cards import finance_card

            finance_card(finance.FinancialModel.model_validate(report.financial_model), "intel")
    with tabs[6]:
        labels = [ROADMAP_LABELS[p.phase] for p in cl.roadmap]
        ui.stepper(labels, done=0, active=0)
        for label, p in zip(labels, cl.roadmap):
            with st.expander(label):
                for m in p.milestones:
                    st.markdown(f"- {ui.md(m)}")
                st.markdown(f"**Owner:** {ui.md(p.owner)} · **Depends on:** {ui.md(p.dependencies)}")
                st.markdown(f"**Success metrics:** {ui.md(p.success_metrics)}")
                st.markdown(f"**Risks:** {ui.md(p.risks)}")
                st.markdown(f"**Go / no-go:** {ui.md(p.go_no_go)}")
        st.markdown("**Outlook** (forecasts, not facts)")
        for o in cl.outlook:
            st.markdown(f"- **{o.horizon.replace('_', ' ')}:** {ui.md(o.scenario)}")
    with tabs[7]:
        counts = charts.verdict_counts(check.verdicts) if check else pd.DataFrame()
        if not counts.empty:
            ui.render(" ".join(ui.verdict_badge(row.Key, f"{row.Verdict}: {row.Claims}") for row in counts.itertuples()))
        for p in check.problems() if check else []:
            st.warning(ui.md(p))
        st.markdown("**Limitations**")
        for x in cl.limitations:
            st.markdown(f"- {ui.md(x)}")
        cited = [evidence.get(i) for i in report.all_citations() if evidence.get(i)]
        st.markdown(f"**{len(cited)} sources cited** (of {len(evidence)} gathered)")
        st.dataframe(pd.DataFrame([{"ID": i.id, "Type": i.kind, "Title": i.title, "Date": i.date, "Link": i.url} for i in cited]),
                     hide_index=True, width="stretch", column_config={"Link": st.column_config.LinkColumn("Link")})
    with tabs[8]:
        activity_view(conv)

    slug = "".join(ch if ch.isalnum() else "-" for ch in title.lower()).strip("-")[:40] or "report"
    one, two, three = st.columns(3)
    one.download_button("Download report (Markdown)", ir.to_markdown(report, evidence, check), f"{slug}-report.md",
                        "text/markdown", width="stretch")
    two.download_button("Download deck (PowerPoint)", deck.build_intelligence_deck(report, check), f"{slug}-insights.pptx",
                        "application/vnd.openxmlformats-officedocument.presentationml.presentation", width="stretch")
    three.download_button("Download agent trace", investigation.trace_markdown(conv), f"{slug}-trace.md", "text/markdown",
                          width="stretch")
