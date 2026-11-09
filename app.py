"""
Box 3 Advisor dashboard. The Advisor page is the agent you talk to. The other
pages let you work step by step, and browse what the agent has made.

Run with: streamlit run app.py
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from box3_advisor import advisor, cards, charts, control, deck, documents, dossier, finance, insights, investigation, library, llm_client, store, ui, watch
from box3_advisor import classify as classify_step
from box3_advisor import roadmap as roadmap_step
from box3_advisor import system_review as review_step
from box3_advisor.business import KIND_LABELS, VALUE_FIELDS, BusinessProfile
from box3_advisor.schema import DAVENPORT_STEPS, ClassificationResult

st.set_page_config(page_title="Box 3 Advisor", page_icon="◆", layout="wide")

PAGES = ["Discover", "Advisor", "Businesses", "Analysis", "History", "About"]
VIEWS = ["Result", "Review", "Roadmap", "Business case", "Deep-dive"]
BUSINESS_CASE = {
    "make_money": "Make money",
    "save_money": "Save money",
    "both": "Make and save money",
    "unclear": "Unclear so far",
}
DAVENPORT_LABELS = dict(zip(DAVENPORT_STEPS, (
    "Understand the technology",
    "Center of excellence",
    "Portfolio and business case",
    "Scale up and change management",
)))
PHASE_LABELS = {
    "quick_win": "Quick win",
    "proof_of_concept": "Proof of concept",
    "business_case_checkin": "Finance check-in",
    "change_management": "Change management",
    "scale_up": "Scale up",
}
TOOL_ACTIONS = {
    "search_web": "Searched the web",
    "search_sec_filings": "Searched SEC filings",
    "search_arxiv": "Searched research papers",
    "read_document": "Read",
}
RUN_STATE = ("run_id", "classification", "dossier_md", "review_id", "system_review", "roadmap",
             "financial_model", "run_business_id", "run_kind", "deep_dive", "value_score")
SUGGESTIONS = [
    "Is drone pipeline inspection a Box 3 bet for an inspection services firm?",
    "Which box are large quantitative models in?",
    "Should we retire our fax-based ordering system?",
]
NO_BUSINESS = "No business (technology scan)"
NO_BUSINESS_ID = "none"  # A real value, because a select box shows None as "Choose an option".


# Navigation --------------------------------------------------------------------------------

def go_to(page: str, view: str | None = None) -> None:
    st.session_state["page"] = page
    if view:
        st.session_state["analysis_view"] = view


def open_run(run_id: str) -> None:
    run = store.get_run(run_id)
    st.session_state.update({
        "run_id": run["run_id"],
        "classification": run["classification"],
        "dossier_md": run["dossier_md"],
        "review_id": run["system_review_run_id"],
        "system_review": run["system_review"],
        "roadmap": run["roadmap"],
        "financial_model": run["financial_model"],
        "run_business_id": run["business_id"],
        "run_kind": run["subject_kind"],
        "deep_dive": run["deep_dive"],
        "value_score": run["value_score"],
    })
    if run["business_id"]:
        st.session_state["active_business"] = run["business_id"]
    go_to("Analysis", "Result")


def clear_run() -> None:
    for key in RUN_STATE:
        st.session_state.pop(key, None)
    st.session_state["analysis_view"] = "Result"


def start_for_business(business_id: str | None) -> None:
    clear_run()
    st.session_state["active_business"] = business_id
    go_to("Analysis")


def active_business() -> tuple[str | None, BusinessProfile | None]:
    business_id = st.session_state.get("active_business")
    if not business_id or business_id == NO_BUSINESS_ID:
        return None, None
    profile = store.get_business(business_id)
    return (business_id, profile) if profile else (None, None)


def sidebar() -> None:
    with st.sidebar:
        ui.render('<div class="brand"><span class="mark">◆</span> Box 3 Advisor</div>'
                  '<div class="brand-sub">Autonomous Business &amp; Technology Intelligence</div>')
        st.radio("Go to", PAGES, key="page", label_visibility="collapsed")
        st.divider()
        businesses = store.list_businesses()
        ids = [NO_BUSINESS_ID] + [b["business_id"] for b in businesses]
        names = {b["business_id"]: b["name"] for b in businesses}
        if st.session_state.get("active_business") not in ids:
            st.session_state["active_business"] = NO_BUSINESS_ID
        st.selectbox(
            "Working for",
            ids,
            format_func=lambda i: names.get(i, NO_BUSINESS),
            key="active_business",
        )
        if st.session_state.get("page") == "Advisor":
            advisor_sidebar()
        st.caption(f"Advisor: {llm_client.agent_model()} · Steps: {llm_client.current_model()}")


# Discover: name-only investigations --------------------------------------------------------

def new_investigation() -> None:
    st.session_state.pop("investigation", None)
    st.session_state.pop("investigation_error", None)
    st.query_params.pop("investigation", None)


def discover_page(can_call_api: bool) -> None:
    # A saved investigation can be opened by link: ?investigation=<conversation id>
    linked = st.query_params.get("investigation")
    if linked and st.session_state.get("linked_investigation") != linked:
        st.session_state["linked_investigation"] = linked  # Opened once per link, so other choices still work
        found = store.get_conversation(linked)
        if found and found.mode == "investigation":
            st.session_state["investigation"] = found
    conv = st.session_state.get("investigation")
    if conv is None:
        submitted = insights.discover(can_call_api)
        if not submitted:
            return
        name, typed, files = submitted
        context = typed.strip()
        try:
            if files:
                text, warnings = documents.combine_documents([(f.name, f.getvalue()) for f in files])
                context = "\n\n".join(x for x in (context, text) if x)
                for warning in warnings:
                    st.warning(warning)
        except documents.DocumentError as e:
            st.error(str(e))
            return
        conv = investigation.start(name, context)
        store.save_conversation(conv)
        st.session_state["investigation"] = conv
        error = insights.run_live(conv, investigation.opening_message(name), advisor.respond)
        st.session_state["investigation_error"] = error
        st.rerun()
        return

    top, action = st.columns([5, 1.4], vertical_alignment="center")
    action.button("New investigation", on_click=new_investigation, width="stretch")
    error = st.session_state.get("investigation_error")
    if error:
        st.error(f"The investigation stopped: {error.rstrip('. ')}. Everything gathered so far is saved; you can continue below.")
    saved = store.get_intelligence_report(conv.task.get("report_run_id") or "")
    insights.workspace(conv, saved)

    st.markdown('<div class="section-label">Ask about this report</div>', unsafe_allow_html=True)
    turns = group_turns(conv.events)
    # The first two turns are the investigation itself, shown above as the report and its activity.
    for i, (role, events) in enumerate(turns[2:], start=2):
        render_turn(conv, role, events, i, i == len(turns) - 1)
    if any(e["type"] == "notice" and "Stopped at" in e["text"] for e in conv.events[-6:]) or error:
        st.button("Continue the investigation", type="primary",
                  on_click=queue_message, args=("Continue the investigation from where you stopped.",))
    message = st.chat_input("Ask a follow-up, e.g. how to implement recommendation 2...", disabled=not can_call_api)
    message = message or st.session_state.pop("queued_message", None)
    if message and can_call_api:
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(ui.md(message))
        with st.chat_message("assistant", avatar=":material/insights:"):
            st.session_state["investigation_error"] = insights.run_live(conv, message.strip(), advisor.respond)
        st.rerun()


# Advisor ---------------------------------------------------------------------------------

def current_conversation() -> advisor.Conversation:
    conv = st.session_state.get("conversation")
    if conv is None:
        business_id, _ = active_business()
        conv = advisor.Conversation(business_id=business_id)
        st.session_state["conversation"] = conv
    elif not conv.events:
        conv.business_id, _ = active_business()  # Until it starts, follow the sidebar.
    return conv


def new_conversation() -> None:
    st.session_state.pop("conversation", None)
    st.session_state.pop("queued_message", None)


def open_conversation(conversation_id: str) -> None:
    conv = store.get_conversation(conversation_id)
    if conv:
        st.session_state["conversation"] = conv
        if conv.business_id:
            st.session_state["active_business"] = conv.business_id
        go_to("Advisor")


def queue_message(text: str) -> None:
    st.session_state["queued_message"] = text


def advisor_sidebar() -> None:
    st.divider()
    st.button("New conversation", on_click=new_conversation, width="stretch")
    conv = st.session_state.get("conversation")
    if conv and conv.events:
        last = next((e for e in reversed(conv.events) if e["type"] == "usage"), None)
        if last:
            m = last["message"]
            ui.usage_meter(m["weighted"], m["limit"], f"Last message used {m['weighted'] / m['limit']:.0%} of its cap")
        u = conv.usage
        st.caption(f"This conversation: {u.get('input', 0):,} tokens in, {u.get('output', 0):,} out, {u.get('cache_read', 0):,} from cache.")
    watches = watch.list_watches(business_id=st.session_state.get("active_business"))
    if watches:
        st.markdown("**Watchlist**")
        for w in watches:
            checked = f" · checked {w['last_checked'][:10]}" if w["last_checked"] else " · not checked yet"
            st.caption(ui.md(f"{w['subject']}{checked}"))
        st.button("Check my watchlist", on_click=queue_message,
                  args=("Check my watchlist and tell me what's new.",), width="stretch")
    recent = store.list_conversations(limit=6)
    if recent:
        st.markdown("**Recent conversations**")
        for row in recent:
            st.button(row["title"][:40], key=f"conv_{row['conversation_id']}", on_click=open_conversation,
                      args=(row["conversation_id"],), width="stretch")


def group_turns(events: list[dict]) -> list[tuple[str, list[dict]]]:
    turns: list[tuple[str, list[dict]]] = []
    for event in events:
        if event["type"] == "text" and event["role"] == "user":
            turns.append(("user", [event]))
        elif event["type"] == "resolved":
            continue
        else:
            if not turns or turns[-1][0] != "assistant":
                turns.append(("assistant", []))
            turns[-1][1].append(event)
    return turns


def confirm_card(conv: advisor.Conversation, action: dict) -> None:
    payload = action["payload"]
    with st.form(f"confirm_{action['id']}"):
        st.markdown(f"**{ui.md(action['summary'])}**")
        st.caption("Nothing is saved until you click Save. Edit anything that's wrong first.")
        edits = {}
        if action["kind"] == "business_profile":
            estimated = set(payload.get("estimated", []))
            for name, value in payload["fields"].items():
                label = name.replace("_", " ").capitalize() + (" (the Advisor's estimate)" if name in estimated else "")
                shown = "\n".join(value) if isinstance(value, list) else str(value)
                new = st.text_area(label, shown, height=68, key=f"edit_{action['id']}_{name}")
                if new != shown:
                    edits[name] = [v.strip() for v in new.splitlines() if v.strip()][:5] if isinstance(value, list) else new.strip()
        elif action["kind"] == "watch":
            new = st.text_input("Subject to watch", payload["subject"], key=f"edit_{action['id']}")
            if new != payload["subject"]:
                edits["subject"] = new.strip()
            st.caption(f"Why: {ui.md(payload.get('why', ''))}")
        else:
            shown = "\n".join(payload["value"]) if isinstance(payload["value"], list) else str(payload["value"])
            new = st.text_area(payload["field"].replace("_", " ").capitalize(), shown, key=f"edit_{action['id']}")
            if new != shown:
                edits["value"] = new.strip()
            st.caption(f"Source: {ui.md(payload.get('source', ''))}")
        save, decline = st.columns(2)
        approved = save.form_submit_button("Save", type="primary", width="stretch")
        declined = decline.form_submit_button("Not now", width="stretch")
    if approved or declined:
        note = advisor.resolve_pending(conv, action["id"], bool(approved), edits or None)
        if approved and conv.business_id:
            st.session_state["pending_business"] = conv.business_id
        queue_message(note)
        st.rerun()


def render_turn(conv: advisor.Conversation, role: str, events: list[dict], index: int, is_last: bool) -> None:
    if role == "user":
        with st.chat_message("user", avatar=":material/person:"):
            text = events[0]["text"]
            st.markdown(ui.md(text[1:-1] if text.startswith("[I ") and text.endswith("]") else text))
        return
    with st.chat_message("assistant", avatar=":material/insights:"):
        steps = [e for e in events if e["type"] == "step"]
        plans = [e for e in events if e["type"] == "plan"]
        if steps or plans:
            with st.expander(f"Worked through {len(steps)} step{'s' if len(steps) != 1 else ''}"):
                if plans:
                    ui.plan(plans[-1]["steps"])
                    if plans[-1].get("missing"):
                        st.caption(f"Still missing: {ui.md(plans[-1]['missing'])}")
                ui.step_rows(steps)
        for n, event in enumerate(events):
            kind = event["type"]
            if kind == "text":
                st.markdown(ui.md(event["text"]))
            elif kind == "card":
                cards.render_event_card(event, f"{index}_{n}")
            elif kind == "notice":
                st.caption(ui.md(event["text"]))
            elif kind == "ask" and is_last:
                options = event.get("options") or []
                if options:
                    cols = st.columns(min(len(options), 3))
                    for i, option in enumerate(options):
                        cols[i % len(cols)].button(option, key=f"opt_{index}_{n}_{i}", on_click=queue_message,
                                                   args=(option,), width="stretch")
            elif kind == "ask":
                st.markdown(f"_{ui.md(event['question'])}_")
            elif kind == "confirm":
                action = next((p for p in conv.pending if p["id"] == event["action"]["id"]), event["action"])
                if action["status"] == "pending":
                    confirm_card(conv, action)
                else:
                    st.caption(f"{'Saved' if action['status'] == 'approved' else 'Not saved'}: {ui.md(action['summary'])}")


def run_turn(conv: advisor.Conversation, message: str) -> None:
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(ui.md(message[1:-1] if message.startswith("[I ") and message.endswith("]") else message))
    with st.chat_message("assistant", avatar=":material/insights:"):
        status = st.status("Thinking...", expanded=True)
        counter = {"steps": 0}

        def on_event(event: dict) -> None:
            kind = event["type"]
            if kind == "step":
                counter["steps"] += 1
                status.update(label=f"Working: step {counter['steps']}, {event['tool']}", expanded=True)
                with status:
                    ui.step_rows([event])
            elif kind == "plan":
                with status:
                    ui.plan(event["steps"])
            elif kind == "text" and event["role"] == "assistant":
                with status:
                    st.markdown(ui.md(event["text"]))

        try:
            advisor.respond(conv, message, on_event)
            status.update(label="Done", state="complete", expanded=False)
        except RuntimeError as e:
            status.update(label="That didn't work", state="error")
            st.error(f"That didn't work: {e}")
            return
    if conv.business_id and conv.business_id != st.session_state.get("active_business"):
        st.session_state["pending_business"] = conv.business_id
    st.rerun()


def advisor_page(can_call_api: bool) -> None:
    conv = current_conversation()
    if not conv.events:
        _, profile = active_business()
        ui.hero(
            f"What should {profile.name} do next?" if profile else "What should you do next?",
            "Ask about a technology, a product you have, or an idea. The Advisor researches it, checks it "
            "against the course frameworks, and tells you what to change and how, with every claim cited.",
            eyebrow="Box 3 Advisor",
        )
        st.markdown('<div class="section-label">Try asking</div>', unsafe_allow_html=True)
        for i, suggestion in enumerate(SUGGESTIONS):
            st.button(suggestion, key=f"suggest_{i}", on_click=queue_message, args=(suggestion,), disabled=not can_call_api)
        st.markdown('<div class="section-label">Or work step by step</div>', unsafe_allow_html=True)
        left, right = st.columns(2, gap="medium")
        left.button("Scan a technology", on_click=start_for_business, args=(None,), width="stretch")
        right.button("Set up my business", on_click=go_to, args=("Businesses",), width="stretch")
        lib = library.load_library()
        course = [e for e in lib.entries() if e["kind"] == "course"]
        st.caption(
            f"Knowledge library: {len(course)} course document{'s' if len(course) != 1 else ''} and "
            f"{len(lib.entries()) - len(course)} built-in summaries. Add course material on the About page."
        )
    else:
        title, _ = st.columns([5, 1])
        title.markdown(f"### {ui.md(conv.title)}")
        if conv.business_id:
            profile = store.get_business(conv.business_id)
            if profile:
                st.caption(f"For {profile.name}")
        turns = group_turns(conv.events)
        for i, (role, events) in enumerate(turns):
            render_turn(conv, role, events, i, i == len(turns) - 1)

    message = st.chat_input("Ask the Advisor...", disabled=not can_call_api or bool(conv.open_pending()))
    if conv.open_pending():
        st.caption("Save or skip the proposal above to continue.")
    queued = st.session_state.pop("queued_message", None)
    message = message or queued
    if message and can_call_api:
        run_turn(conv, message.strip())


# Businesses --------------------------------------------------------------------------------

def business_form(existing: BusinessProfile | None, business_id: str | None) -> None:
    key = business_id or "new"
    with st.form(f"business_form_{key}"):
        first, second = st.columns(2)
        name = first.text_input("Business name", value=existing.name if existing else "")
        industry = second.text_input("Industry", value=existing.industry if existing else "", placeholder="Logistics, retail, banking...")
        what = st.text_input("What it does, in a sentence", value=existing.what_it_does if existing else "")
        structure = st.text_area("How it's organized", value=existing.structure if existing else "", placeholder="Teams and who reports to whom", height=80)
        model = st.text_input("How decisions get made", value=existing.management_model if existing else "", placeholder="Centralized, center of excellence, ad hoc...")
        third, fourth = st.columns(2)
        objectives = third.text_area("Main goals", value=existing.objectives if existing else "", height=90)
        problem = fourth.text_area("Biggest problem right now", value=existing.current_problem if existing else "", height=90)
        st.markdown('<div class="section-label">Where value comes from (optional, from the course article)</div>', unsafe_allow_html=True)
        fifth, sixth = st.columns(2)
        drivers = fifth.text_area("Value drivers, one per line", value="\n".join(existing.value_drivers) if existing else "",
                                  placeholder="Asset uptime\nCrew utilization", height=90)
        position = sixth.text_input("Position in the value chain", value=existing.value_chain_position if existing else "",
                                    placeholder="Specialist service provider to operators")
        signoff = sixth.text_input("Who signs off on value", value=existing.value_signoff if existing else "", placeholder="CFO")
        lines = st.text_input("Main income-statement lines", value=existing.income_statement_lines if existing else "",
                              placeholder="Services revenue 90%; field labor about 55% of revenue")
        submitted = st.form_submit_button("Save business", type="primary")
    if not submitted:
        return
    values = (name, industry, what, structure, model, objectives, problem)
    if not all(v.strip() for v in values):
        st.error("Please fill in every field. The advice can only use what you describe.")
        return
    fields = dict(
        name=name.strip(), industry=industry.strip(), what_it_does=what.strip(), structure=structure.strip(),
        management_model=model.strip(), objectives=objectives.strip(), current_problem=problem.strip(),
        value_drivers=[d.strip() for d in drivers.splitlines() if d.strip()][:5],
        value_chain_position=position.strip(), income_statement_lines=lines.strip(), value_signoff=signoff.strip(),
    )
    if existing:
        changed = {k: v for k, v in fields.items() if getattr(existing, k) != v}
        profile = existing.with_updates(changed, "confirmed") if changed else existing
    else:
        profile = BusinessProfile(**fields)
    st.session_state["pending_business"] = store.save_business(profile, business_id)
    st.rerun()


def businesses_page() -> None:
    st.title("Your businesses")
    st.caption("Saved on this computer. When you run an analysis, these details are sent to Claude to tailor it.")
    businesses = store.list_businesses()
    business_id, profile = active_business()

    if profile is None:
        if businesses:
            st.info("Choose a business under **Working for** in the sidebar, or add a new one here.")
        st.subheader("Add a business")
        business_form(None, None)
        return

    runs = store.list_runs(business_id=business_id)
    title, action = st.columns([4, 1.4], vertical_alignment="center")
    title.subheader(profile.name)
    action.button("Assess something new", on_click=start_for_business, args=(business_id,), type="primary", width="stretch")

    one, two, three = st.columns(3)
    with one:
        ui.tile("Industry", profile.industry)
    with two:
        ui.tile("Initiatives assessed", str(len(runs)))
    with three:
        ui.tile("Box 3 bets", str(sum(1 for r in runs if r["box"] == 3)))

    filled = [(label, getattr(profile, name)) for name, label in VALUE_FIELDS.items() if getattr(profile, name)]
    if filled:
        st.markdown('<div class="section-label">Where value comes from</div>', unsafe_allow_html=True)
        for (label, value), name in zip(filled, [n for n in VALUE_FIELDS if getattr(profile, n)]):
            shown = "; ".join(value) if isinstance(value, list) else value
            ui.render(f'<div class="signal">{ui.fact_badge(profile.status(name))} <b>{ui.e(label)}:</b> {ui.e(shown)}</div>')
    else:
        st.caption("Add value drivers and income-statement lines under Edit business details, or let the Advisor ask you.")

    st.subheader("Your three-box board")
    ui.board({b: [r for r in runs if r["box"] == b] for b in (1, 2, 3)}, KIND_LABELS)

    if runs:
        balance, risk_map = st.columns(2, gap="medium")
        with balance:
            st.markdown("**Where your attention is**")
            st.altair_chart(charts.box_balance_chart(runs), width="stretch")
        with risk_map:
            st.markdown("**Risk against profit**")
            chart = charts.opportunity_map(runs)
            if chart is None:
                st.caption("Appears once an initiative has a system review.")
            else:
                st.altair_chart(chart, width="stretch")

        st.markdown("**Open an initiative**")
        for run in runs:
            text, button = st.columns([5, 1])
            text.markdown(f"{ui.md(run['subject'])} · Box {run['box']}")
            button.button("Open", key=f"biz_open_{run['run_id']}", on_click=open_run, args=(run["run_id"],))

    with st.expander("Edit business details"):
        business_form(profile, business_id)
    with st.expander("Add another business"):
        business_form(None, None)
    with st.expander("Delete this business"):
        st.caption("Removes the saved details. Its past analyses stay in History.")
        confirmed = st.checkbox(f"Yes, delete {profile.name}", key=f"confirm_delete_{business_id}")
        if st.button("Delete business", disabled=not confirmed):
            store.delete_business(business_id)
            st.session_state["pending_business"] = None
            st.rerun()


# Analysis: starting a run ------------------------------------------------------------------

def describe_step(step) -> str:
    action = TOOL_ACTIONS.get(step.tool, step.tool)
    icon = "⚠️" if step.outcome.startswith(("Failed", "Skipped")) else ("📄" if step.tool == "read_document" else "🔎")
    return f"{icon} {action}: `{step.target[:80]}` — {step.outcome[:90]}"


def run_step_1(subject: str, supplied: str, use_agent: bool, business_id, profile, kind: str, details: str) -> None:
    clear_run()
    with st.status("Working on it...", expanded=True) as status:
        if use_agent:
            st.write("Claude is deciding what to look for. You'll see each step here.")
            feed = st.container()
            count = {"n": 0}

            def on_step(step) -> None:
                count["n"] += 1
                limit = classify_step.agent.MAX_TOOL_CALLS
                status.update(label=f"Researching: step {count['n']} of up to {limit}", expanded=True)
                with feed:
                    st.markdown(ui.md(describe_step(step)))

            result, dossier_md = classify_step.classify_with_agent(
                subject, supplied, business=profile, kind=kind, details=details, on_step=on_step
            )
        else:
            st.write("Searching web, SEC filings and research papers...")
            result, dossier_md = classify_step.classify_with_evidence(
                subject, supplied, business=profile, kind=kind, details=details
            )
        status.update(label="Done", state="complete", expanded=False)
    run_id = store.save_classification(result, dossier_md, business_id=business_id, subject_kind=kind)
    st.session_state.update({
        "run_id": run_id, "classification": result, "dossier_md": dossier_md,
        "run_business_id": business_id, "run_kind": kind,
    })
    st.rerun()


def new_analysis_form(can_call_api: bool) -> None:
    business_id, profile = active_business()
    if profile:
        ui.hero(f"What should {profile.name} look at?", "Assess something you have, are considering, or dream of building.")
        kind = st.radio(
            "What is it?",
            list(KIND_LABELS),
            format_func=KIND_LABELS.get,
            horizontal=True,
            key="kind_choice",
        )
    else:
        ui.hero("Scan a technology", "Name it, and the research agent gathers the evidence and makes the call.")
        kind = "technology"

    placeholders = {
        "technology": "large quantitative models",
        "existing_product": "our legacy on-premise CRM",
        "aspirational": "drone delivery for rural customers",
    }
    subject = st.text_input("Name", placeholder=placeholders[kind], key="subject_input")
    st.caption("This name is sent to web search, so describe secret ideas in general terms.")
    details = ""
    if kind != "technology":
        details = st.text_input("In a sentence, what is it? (optional)", key="details_input")
    with st.expander("Add reports or change research options"):
        uploads = st.file_uploader(
            "Reports you have access to, such as Gartner or Bloomberg (PDF or text)",
            type=documents.SUPPORTED_TYPES,
            accept_multiple_files=True,
        )
        use_agent = st.toggle(
            "Let Claude direct the research (agent)",
            value=True,
            help="On: Claude chooses what to search and read. Thorough, and a few minutes. "
            "Off: a fixed search. Faster and cheaper.",
        )
    if st.button("Analyze", type="primary", disabled=not can_call_api):
        if not subject.strip():
            st.error("Enter a name first.")
            return
        try:
            supplied, warnings = documents.combine_documents([(f.name, f.getvalue()) for f in uploads or []])
            for warning in warnings:
                st.warning(warning)
            run_step_1(subject.strip(), supplied, use_agent, business_id, profile, kind, details)
        except documents.DocumentError as e:
            st.error(str(e))
        except RuntimeError as e:
            st.error(f"That didn't work: {e}")


# Analysis: viewing a run -------------------------------------------------------------------

def result_view(c: ClassificationResult, dossier_md: str) -> None:
    ui.box_cards(c.box)
    ui.render(f'<div class="verdict">{ui.e(c.justification)}</div>')

    confidence, case = st.columns(2)
    with confidence:
        ui.level_tile("Confidence in this call", c.confidence)
    with case:
        ui.tile("Business case", BUSINESS_CASE[c.business_case])

    st.write("")
    evidence_col, side_col = st.columns([3, 2], gap="large")
    with evidence_col:
        st.subheader("Key evidence")
        for signal in c.weak_signals[:3]:
            ui.signal_row(signal)
        if len(c.weak_signals) > 3:
            with st.expander(f"See all {len(c.weak_signals)} signals"):
                for signal in c.weak_signals[3:]:
                    ui.signal_row(signal)
        if not c.weak_signals:
            st.caption("No signals cited.")
    with side_col:
        chart = charts.signal_source_chart(c.weak_signals)
        if chart is not None:
            st.subheader("Where it came from")
            st.altair_chart(chart, width="stretch")
        if c.box == 3:
            st.subheader("Readiness")
            ui.readiness([(label, c.davenport_readiness.get(step, False)) for step, label in DAVENPORT_LABELS.items()])

    if c.whats_changing:
        with st.expander("What's changing"):
            st.write(ui.md(c.whats_changing))
    if dossier_md:
        with st.expander("Full research evidence and agent steps"):
            st.markdown(ui.md(dossier_md))


def run_review(inputs, classification) -> None:
    try:
        with st.spinner("Reviewing the organization..."):
            result = review_step.review(inputs, classification)
    except RuntimeError as e:
        st.error(f"The review didn't work: {e}")
        return
    review_id = store.save_system_review(result, st.session_state["run_id"])
    st.session_state.update({"review_id": review_id, "system_review": result})
    st.session_state.pop("roadmap", None)
    st.rerun()


def review_form(classification, can_call_api: bool) -> None:
    with st.form("system_review_form"):
        company = st.text_input("Team or company")
        structure = st.text_area("How it's organized", height=80)
        model = st.text_input("How decisions get made")
        objectives = st.text_area("Main goals", height=80)
        problem = st.text_area("Biggest problem right now", height=80)
        change = st.text_input("Change being considered", value=classification.subject)
        submitted = st.form_submit_button("Run review", type="primary", disabled=not can_call_api)
    if not submitted:
        return
    if not all(v.strip() for v in (company, structure, model, objectives, problem)):
        st.error("Please answer every question. The review can only assess what you describe.")
        return
    run_review(review_step.SystemReviewInput(
        company_or_team=company, current_structure=structure, current_management_model=model,
        objectives=objectives, current_problem=problem, proposed_change=change,
    ), classification)


def review_view(c: ClassificationResult, can_call_api: bool) -> None:
    result = st.session_state.get("system_review")
    if result is None:
        business_id = st.session_state.get("run_business_id")
        profile = store.get_business(business_id) if business_id else None
        if profile:
            ui.render(
                f'<div class="card"><h4>Ready to review {ui.e(profile.name)}</h4>'
                "<p>Uses your saved business details to find the gaps, risk and upside.</p></div>"
            )
            st.write("")
            if st.button("Run review", type="primary", disabled=not can_call_api):
                run_review(review_step.input_from_business(profile, c.subject), c)
            return
        if c.box != 3:
            st.info(
                f"This came back as Box {c.box}. System reviews are for Box 3 candidates, or for any "
                "subject assessed for a saved business. Set one up under **Businesses**."
            )
            return
        st.subheader("Tell us about the organization")
        review_form(c, can_call_api)
        return

    profit, risk, success = st.columns(3)
    with profit:
        ui.level_tile("Profit potential", result.profit_potential)
    with risk:
        ui.level_tile("Risk", result.risk, bad_when_high=True)
    with success:
        ui.level_tile("Likelihood of success", result.success_likelihood)
    st.write("")

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Recommended move")
        short, rest = ui.headline(result.recommended_change, 140)
        st.markdown(f"**{ui.md(short)}**")
        if rest:
            with st.expander("Full recommendation"):
                st.write(ui.md(rest))
        st.subheader(f"{len(result.gaps)} gaps to close")
        for gap in result.gaps:
            short, rest = ui.headline(gap)
            if rest:
                with st.expander(ui.md(short)):
                    st.write(ui.md(rest))
            else:
                st.markdown(f"- {ui.md(short)}")
    with right:
        st.subheader("Risk against profit")
        chart = charts.opportunity_map([{
            "subject": c.subject, "box": c.box, "risk": result.risk, "profit_potential": result.profit_potential,
        }], height=280)
        st.altair_chart(chart, width="stretch")
    with st.expander("Current state and how decisions get made"):
        st.write(ui.md(result.current_state_summary))
        st.markdown(f"**Decisions:** {ui.md(result.management_model)}")


def roadmap_view(c: ClassificationResult, can_call_api: bool) -> None:
    result = st.session_state.get("roadmap")
    if c.box != 3:
        st.info(f"Roadmaps follow Davenport's adoption sequence, which is for Box 3 bets. This came back as Box {c.box}, so see the recommended move under **Review**.")
        return
    if st.session_state.get("system_review") is None:
        st.info("Run the **Review** first. The roadmap is built from its gaps.")
        return
    if result is None:
        ui.render(
            '<div class="card"><h4>Ready to build your roadmap</h4>'
            "<p>Five phases, from a quick win to scale-up, specific to this review.</p></div>"
        )
        st.write("")
        if st.button("Build roadmap", type="primary", disabled=not can_call_api):
            try:
                with st.spinner("Building the roadmap..."):
                    roadmap = roadmap_step.generate_roadmap(c, st.session_state["system_review"])
            except RuntimeError as e:
                st.error(f"The roadmap didn't work: {e}")
                return
            store.save_roadmap(roadmap, st.session_state["review_id"])
            st.session_state["roadmap"] = roadmap
            st.rerun()
        return

    labels = [PHASE_LABELS[p.phase] for p in result.phases]
    chosen = st.radio("Phase", labels, horizontal=True, key="roadmap_phase", label_visibility="collapsed")
    index = labels.index(chosen)
    ui.stepper(labels, done=index, active=index)
    phase = result.phases[index]
    short, rest = ui.headline(phase.description, 150)
    st.subheader(chosen)
    st.markdown(f"**{ui.md(short)}**")
    if rest:
        st.write(ui.md(rest))
    owner, risks = st.columns(2, gap="medium")
    with owner:
        if phase.owner_suggestion:
            st.markdown("**Who owns it**")
            st.write(ui.md(phase.owner_suggestion))
    with risks:
        if phase.risk_notes:
            st.markdown("**What could go wrong**")
            st.write(ui.md(phase.risk_notes))


def live_financial_model(c: ClassificationResult) -> finance.FinancialModel | None:
    run_id = st.session_state["run_id"]
    saved = st.session_state.get("financial_model")
    start = saved.assumptions if saved else None
    review = st.session_state.get("system_review")
    suggested = finance.DEFAULT_PROBABILITY[review.success_likelihood] if review else 0.5
    currencies = ["USD", "INR", "EUR", "GBP"]

    money_col, dial_col = st.columns(2, gap="large")
    with money_col:
        currency = st.selectbox("Currency", currencies, index=currencies.index(start.currency) if start else 0, key=f"cur_{run_id}")
        upfront = st.number_input("Upfront cost", min_value=0.0, step=10000.0, value=start.upfront_cost if start else 0.0, key=f"up_{run_id}")
        running = st.number_input("Running cost per year", min_value=0.0, step=10000.0, value=start.annual_running_cost if start else 0.0, key=f"run_{run_id}")
        benefit = st.number_input("Yearly benefit at full scale", min_value=0.0, step=10000.0, value=start.annual_benefit_at_full_scale if start else 0.0, key=f"ben_{run_id}", help="New revenue or savings per year")
    with dial_col:
        years = st.slider("Years to model", 1, 15, start.years if start else 5, key=f"yrs_{run_id}")
        ramp = st.slider("Years to reach full scale", 1, 15, start.ramp_up_years if start else 2, key=f"ramp_{run_id}")
        rate = st.slider("Discount rate (%)", 0, 40, round((start.discount_rate if start else 0.1) * 100), key=f"rate_{run_id}")
        chance = st.slider(
            "Chance of success (%)", 0, 100, round((start.success_probability if start else suggested) * 100), key=f"chance_{run_id}",
            help="Starts from the review's rating (low 25%, medium 50%, high 75%). Use your own judgment.",
        )
    if upfront == 0 and running == 0 and benefit == 0:
        return None
    return finance.build_model(finance.FinancialAssumptions(
        currency=currency, upfront_cost=upfront, annual_running_cost=running, annual_benefit_at_full_scale=benefit,
        years=years, ramp_up_years=ramp, discount_rate=rate / 100, success_probability=chance / 100,
    ))


def business_case_view(c: ClassificationResult) -> None:
    st.caption("Your numbers, not Claude's. Everything updates as you change them. This is arithmetic, not a forecast.")
    model = live_financial_model(c)
    saved = st.session_state.get("financial_model")
    if model is None:
        st.info("Enter a cost or a benefit to see the numbers.")
    else:
        cur = model.assumptions.currency
        base = next(s for s in model.scenarios if s.name == "Base")
        st.write("")
        npv, adjusted, payback, breakeven = st.columns(4)
        with npv:
            ui.tile("Base NPV", finance.money(base.npv, cur))
        with adjusted:
            ui.tile("Risk-adjusted NPV", finance.money(model.risk_adjusted_npv, cur), f"At {model.assumptions.success_probability:.0%} chance of success")
        with payback:
            ui.tile("Payback", finance.payback_text(base.payback_year))
        with breakeven:
            value = model.breakeven_annual_benefit
            ui.tile("Break-even benefit", finance.money(value, cur) if value is not None else "n/a", "Per year at full scale")
        st.write("")
        cash, scenarios = st.columns([3, 2], gap="large")
        with cash:
            st.markdown("**Cumulative cash: payback is where a line crosses zero**")
            st.altair_chart(charts.cash_flow_chart(model), width="stretch")
        with scenarios:
            st.markdown("**NPV by scenario**")
            st.altair_chart(charts.npv_chart(model), width="stretch")
            st.caption(finance.SCENARIO_NOTE)
        with st.expander("See the numbers as a table"):
            st.dataframe(pd.DataFrame([{
                "Scenario": s.name,
                "NPV": finance.money(s.npv, cur),
                "Payback": finance.payback_text(s.payback_year),
                "ROI over horizon": finance.roi_text(s.roi),
            } for s in model.scenarios]), hide_index=True, width="stretch")

        unsaved = saved is None or saved != model
        if st.button("Save these numbers", type="primary" if unsaved else "secondary", disabled=not unsaved):
            store.save_financial_model(model, st.session_state["run_id"])
            st.session_state["financial_model"] = model
            st.rerun()
        if unsaved:
            st.caption("Not saved yet, so these numbers won't be in the deck or History.")

    st.divider()
    st.subheader("Take it to the room")
    review = st.session_state.get("system_review")
    roadmap = st.session_state.get("roadmap")
    included = ["the call and evidence"] + (["review"] if review else []) + (["roadmap"] if roadmap else []) + (["saved numbers"] if saved else [])
    st.caption(f"PowerPoint with {', '.join(included)}.")
    business_id = st.session_state.get("run_business_id")
    profile = store.get_business(business_id) if business_id else None
    slug = "".join(ch if ch.isalnum() else "-" for ch in c.subject.lower()).strip("-")[:50]
    st.download_button(
        "Download business-case deck",
        data=deck.build_deck(c, review, roadmap, saved, business_name=profile.name if profile else ""),
        file_name=f"{slug or 'business-case'}-business-case.pptx",
        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )


def deep_dive_view() -> None:
    score = st.session_state.get("value_score")
    saved = st.session_state.get("deep_dive")
    if score is None and saved is None:
        st.info("The Advisor writes deep-dives: what to change, why and how, checked claim by claim. "
                "Ask it on the **Advisor** page.")
        st.button("Go to the Advisor", on_click=go_to, args=("Advisor",))
        return
    if score is not None:
        st.subheader("Is it worth it?")
        cards.value_card(score)
    if saved is not None:
        st.subheader("What to change, and how")
        cards.deep_dive_card(saved, "analysis")


def analysis_page(can_call_api: bool) -> None:
    c = st.session_state.get("classification")
    if c is None:
        new_analysis_form(can_call_api)
        return

    title, action = st.columns([5, 1.2], vertical_alignment="center")
    title.title(c.subject[:1].upper() + c.subject[1:])
    action.button("New analysis", on_click=start_for_business, args=(st.session_state.get("active_business"),), width="stretch")
    business_id = st.session_state.get("run_business_id")
    profile = store.get_business(business_id) if business_id else None
    if profile:
        st.caption(f"For {profile.name} · {KIND_LABELS.get(st.session_state.get('run_kind'), '')}")

    done = 1 + bool(st.session_state.get("system_review"))
    done += bool(st.session_state.get("roadmap")) if done == 2 else 0
    done += bool(st.session_state.get("financial_model")) if done == 3 else 0
    ui.stepper(["Call made", "Review", "Roadmap", "Business case"], done=done, active=done if done < 4 else None)

    st.radio("View", VIEWS, horizontal=True, key="analysis_view", label_visibility="collapsed")
    view = st.session_state["analysis_view"]
    if view == "Result":
        result_view(c, st.session_state.get("dossier_md", ""))
    elif view == "Review":
        review_view(c, can_call_api)
    elif view == "Roadmap":
        roadmap_view(c, can_call_api)
    elif view == "Deep-dive":
        deep_dive_view()
    else:
        business_case_view(c)


# History and About -------------------------------------------------------------------------

def history_page() -> None:
    st.title("History")
    conversations, analyses = st.tabs(["Conversations", "Analyses"])
    with conversations:
        rows = store.list_conversations()
        if not rows:
            st.info("Conversations with the Advisor appear here.")
        for row in rows:
            text, action = st.columns([5, 1])
            text.markdown(f"**{ui.md(row['title'])}**  \n{row['updated_at'][:16].replace('T', ' ')} UTC"
                          + (f" · {ui.md(row['business_name'])}" if row["business_name"] else ""))
            action.button("Open", key=f"hist_conv_{row['conversation_id']}", on_click=open_conversation,
                          args=(row["conversation_id"],))
            conv = store.get_conversation(row["conversation_id"])
            if conv and conv.activity:
                with st.expander(f"Activity log: {len(conv.activity)} tool calls"):
                    st.dataframe(pd.DataFrame([{
                        "When (UTC)": a["at"][11:19], "Tool": a["tool"], "Tier": control.TIER_LABELS[a["tier"]].split(":")[0],
                        "On": a["target"], "Result": a["outcome"], "OK": "yes" if a["ok"] else "no",
                    } for a in conv.activity]), hide_index=True, width="stretch")
    with analyses:
        analyses_history()


def analyses_history() -> None:
    runs = store.list_runs()
    if not runs:
        st.info("Nothing yet. Your analyses appear here.")
        return
    businesses = sorted({r["business_name"] for r in runs if r["business_name"]})
    if businesses:
        choice = st.selectbox("Show", ["All analyses"] + businesses)
        if choice != "All analyses":
            runs = [r for r in runs if r["business_name"] == choice]

    table, chart = st.columns([3, 2], gap="large")
    with table:
        st.dataframe(pd.DataFrame([{
            "When (UTC)": r["created_at"][:16].replace("T", " "),
            "Subject": r["subject"],
            "For": r["business_name"] or "-",
            "Box": r["box"],
            "Confidence": r["confidence"],
        } for r in runs]), hide_index=True, width="stretch")
    with chart:
        st.markdown("**Across the three boxes**")
        st.altair_chart(charts.box_balance_chart(runs), width="stretch")

    labels = {f"{r['created_at'][:16].replace('T', ' ')} | {r['subject']}": r["run_id"] for r in runs}
    choice = st.selectbox("Reopen", list(labels))
    st.button("Open this analysis", on_click=open_run, args=(labels[choice],), type="primary")


def about_page() -> None:
    st.title("How it works")
    ui.box_cards(0)
    st.markdown(
        "- **Evidence:** web search, SEC filings, research papers, and any reports you upload. "
        "Paywalled sources can't be fetched, and scanned PDFs can't be read.\n"
        "- **The call:** Claude applies the rules below. It's an AI judgment, so check the evidence.\n"
        "- **Ratings:** profit, risk and likelihood are qualitative.\n"
        "- **Numbers:** plain arithmetic on what you enter. Claude doesn't set them.\n"
        "- **Your data:** saved on this computer. Business details go to Claude to tailor the "
        "analysis, and the subject's name goes to search services."
    )
    with st.expander("The exact rules given to Claude"):
        st.text(dossier.FRAMEWORK_PRIMER)

    st.subheader("Knowledge library")
    lib = library.load_library()
    st.caption("The Advisor searches course material first, then built-in summaries. Course files stay on this "
               "computer, in a folder git ignores. Built-in summaries are written by the tool, not course material.")
    st.dataframe(pd.DataFrame([{
        "Document": e["title"], "Type": "Course material" if e["kind"] == "course" else "Built-in summary",
        "Passages": e["passages"],
    } for e in lib.entries()]), hide_index=True, width="stretch")
    for error in lib.errors:
        st.warning(error)
    upload = st.file_uploader("Add course material (PDF, Markdown or text)", type=list(library.COURSE_TYPES), key="course_upload")
    if upload is not None and st.button("Add to library", type="primary"):
        try:
            added = library.add_course_file(upload.name, upload.getvalue())
            st.success(f"Added {upload.name}: {added} passages.")
        except documents.DocumentError as e:
            st.error(str(e))
    st.caption("Based on NYU Tandon's Global Innovation course (MG_GY_7953): Govindarajan's Three-Box Solution, Webb's weak-signal scanning, Davenport & Ronanki's adoption sequence.")


def main() -> None:
    ui.inject_css()
    if st.session_state.get("page") not in PAGES:
        st.session_state["page"] = "Discover"
    if "analysis_view" not in st.session_state:
        st.session_state["analysis_view"] = "Result"
    # A just-saved business becomes the active one. This has to happen before its widget is drawn.
    if "pending_business" in st.session_state:
        st.session_state["active_business"] = st.session_state.pop("pending_business")
    sidebar()

    can_call_api = llm_client.has_api_key()
    if not can_call_api:
        st.warning("No API key found, so new analyses are off. Add `ANTHROPIC_API_KEY` to the `.env` file, then refresh.")

    page = st.session_state["page"]
    if page == "Discover":
        discover_page(can_call_api)
    elif page == "Advisor":
        advisor_page(can_call_api)
    elif page == "Businesses":
        businesses_page()
    elif page == "Analysis":
        analysis_page(can_call_api)
    elif page == "History":
        history_page()
    else:
        about_page()


main()
