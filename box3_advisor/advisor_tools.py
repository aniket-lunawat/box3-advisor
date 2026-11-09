"""
The Advisor's tools: their definitions for Claude, and the code that runs them.

Every call goes through the control layer first (control.Controller.before).
Each handler returns plain text for Claude and may emit events for the chat
page: steps, cards and confirmation requests. Confirm-tier tools never change
data themselves. They create a pending action that only the user's click
applies (see advisor.resolve_pending).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from pydantic import ValidationError

from . import agent, checker, deck, deep_dive, finance, library, llm_client, research, roadmap, store, system_review, value, watch
from .business import KIND_LABELS, VALUE_FIELDS, BusinessProfile
from .classify import NoEvidenceError, classify_with_evidence
from .control import PrivacyGuard
from .research import ResearchBundle

if TYPE_CHECKING:
    from .advisor import Conversation
    from .control import Controller

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DECK_DIR = PROJECT_ROOT / "output" / "decks"
RESEARCH_TOOL_CALLS = 12
SHOWN_NEW_EVIDENCE = 15
PROFILE_FIELDS = (
    "name", "industry", "what_it_does", "structure", "management_model", "objectives", "current_problem",
    *VALUE_FIELDS,
)
REQUIRED_PROFILE_FIELDS = PROFILE_FIELDS[:7]


@dataclass
class ToolResult:
    text: str
    ok: bool = True
    ends_turn: bool = False
    # Whether a failure counts toward "this exact call failed twice". A refusal because
    # something else must happen first isn't the call failing: retrying later is right.
    strike: bool = True


@dataclass
class ToolContext:
    conversation: "Conversation"
    controller: "Controller"
    emit: Callable[[dict], None]
    db_path: Path | None = None

    @property
    def business(self) -> BusinessProfile | None:
        bid = self.conversation.business_id
        return store.get_business(bid, self.db_path) if bid else None

    def run(self) -> dict | None:
        rid = self.controller.state.run_id
        return store.get_run(rid, self.db_path) if rid else None

    def track(self, usage: list) -> None:
        for u in usage:
            self.controller.budget.add(u)


def _short(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _obj(properties: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": properties, "required": required or [], "additionalProperties": False}


STR = {"type": "string"}
KIND = {"type": "string", "enum": list(KIND_LABELS), "description": "; ".join(f"{k}: {v}" for k, v in KIND_LABELS.items())}

TOOLS: list[dict] = [
    {
        "name": "update_plan",
        "description": "Write or update your visible plan. Call it at the start of multi-step work and as steps finish.",
        "input_schema": _obj({
            "steps": {"type": "array", "items": _obj({
                "step": STR, "status": {"type": "string", "enum": ["todo", "doing", "done", "failed", "skipped"]},
            }, ["step", "status"])},
            "missing": {"type": "string", "description": "Evidence still missing, if any."},
        }, ["steps"]),
    },
    {
        "name": "ask_user",
        "description": "Ask the user a question and end your turn. Offer short answer options when they help.",
        "input_schema": _obj({"question": STR, "options": {"type": "array", "items": STR}}, ["question"]),
    },
    {
        "name": "search_library",
        "description": (
            "Search the Box 3 knowledge library: course material first (C), then built-in summaries (L). "
            "Returns passages with evidence IDs. Rephrase if a search finds nothing."
        ),
        "input_schema": _obj({"query": STR}, ["query"]),
    },
    {
        "name": "read_library_entry",
        "description": "Read a library passage in full, by its evidence ID (like C2 or L5).",
        "input_schema": _obj({"id": STR}, ["id"]),
    },
    {
        "name": "research",
        "description": (
            "Give the research sub-agent one research question about a subject. It searches the web, news, "
            "SEC filings and arXiv, and returns findings with evidence IDs. Never include the business's "
            "name or private details: describe the industry in general terms."
        ),
        "input_schema": _obj({
            "subject": {"type": "string", "description": "The technology, product or idea, in general terms."},
            "question": {"type": "string", "description": "What to find out, in one sentence."},
            "why": {"type": "string", "description": "Why you need this, shown to the user."},
        }, ["subject", "question"]),
    },
    {
        "name": "research_trend",
        "description": "Research papers per year on a topic, from OpenAlex. Shows where it sits on its S-curve.",
        "input_schema": _obj({"topic": STR}, ["topic"]),
    },
    {
        "name": "get_business",
        "description": "Read the active business's profile, with each field marked confirmed, estimated or stale.",
        "input_schema": _obj({}),
    },
    {
        "name": "list_businesses",
        "description": "List the businesses saved on this computer.",
        "input_schema": _obj({}),
    },
    {
        "name": "propose_business_profile",
        "description": (
            "Show the user a filled-in business profile to confirm or edit. Nothing is saved until they "
            "click. Use it to create a business, or to update the active one. End your turn after."
        ),
        "input_schema": _obj({
            **{name: STR for name in REQUIRED_PROFILE_FIELDS},
            "value_drivers": {"type": "array", "items": STR, "description": "Up to 5."},
            "value_chain_position": STR, "income_statement_lines": STR, "value_signoff": STR,
            "estimated_fields": {"type": "array", "items": STR, "description": "Fields you inferred rather than the user telling you."},
        }, list(REQUIRED_PROFILE_FIELDS)),
    },
    {
        "name": "propose_fact",
        "description": "Suggest adding or correcting one field of the active business's profile. Saved only if the user clicks.",
        "input_schema": _obj({
            "field": {"type": "string", "enum": list(PROFILE_FIELDS)},
            "value": STR, "source": {"type": "string", "description": "Where this came from."},
        }, ["field", "value", "source"]),
    },
    {
        "name": "classify",
        "description": "Make the Box 1, 2 or 3 call for a subject from the evidence gathered so far. Research first.",
        "input_schema": _obj({
            "subject": STR, "kind": KIND,
            "details": {"type": "string", "description": "What the user says the subject is, if anything."},
        }, ["subject", "kind"]),
    },
    {
        "name": "score_value",
        "description": "Score the value equation (technology x adoption x strategic alignment) for the current subject.",
        "input_schema": _obj({}),
    },
    {
        "name": "system_review",
        "description": "Review the active business's readiness for the current subject. Needs a business.",
        "input_schema": _obj({}),
    },
    {
        "name": "build_roadmap",
        "description": "Build the Davenport adoption roadmap. Only for Box 3, after the system review.",
        "input_schema": _obj({}),
    },
    {
        "name": "write_deep_dive",
        "description": (
            "Write the full deep-dive report (current state, future, what to change and how), checked "
            "claim by claim by the checker. Needs the classification and value score. Takes a few minutes."
        ),
        "input_schema": _obj({"focus": {"type": "string", "description": "What the user most wants answered."}}),
    },
    {
        "name": "calculate_finance",
        "description": (
            "NPV, payback, scenarios and sensitivity from assumptions. Use the user's numbers. If you suggest "
            "a number yourself, list it in estimated with its source, and tell the user it's an estimate."
        ),
        "input_schema": _obj({
            "currency": {"type": "string", "enum": ["USD", "INR", "EUR", "GBP"]},
            "upfront_cost": {"type": "number"}, "annual_running_cost": {"type": "number"},
            "annual_benefit_at_full_scale": {"type": "number"},
            "years": {"type": "integer"}, "ramp_up_years": {"type": "integer"},
            "discount_rate": {"type": "number", "description": "0.1 means 10%."},
            "success_probability": {"type": "number", "description": "0 to 1."},
            "estimated": {"type": "object", "description": "Field name to where the estimate came from.",
                          "additionalProperties": STR},
            "benefit_lines": {"type": "array", "items": _obj({
                "line": {"type": "string", "enum": list(finance.INCOME_LINE_LABELS)},
                "description": STR, "annual_amount_at_full_scale": {"type": "number"},
            }, ["line", "description", "annual_amount_at_full_scale"])},
        }, ["upfront_cost", "annual_running_cost", "annual_benefit_at_full_scale"]),
    },
    {
        "name": "build_deck",
        "description": "Make a PowerPoint of the current analysis for the user to download.",
        "input_schema": _obj({}),
    },
    {
        "name": "list_past_runs",
        "description": "List earlier analyses, for the active business if there is one.",
        "input_schema": _obj({}),
    },
    {
        "name": "get_run",
        "description": "Open an earlier analysis by its run id, and continue working on it.",
        "input_schema": _obj({"run_id": STR}, ["run_id"]),
    },
    {
        "name": "watch_subject",
        "description": (
            "Propose adding a subject to the watchlist, so its weak signals are re-checked over time. "
            "Added only if the user clicks. End your turn after."
        ),
        "input_schema": _obj({"subject": {"type": "string", "description": "In general terms, no private details."},
                              "why": STR}, ["subject", "why"]),
    },
    {
        "name": "check_watchlist",
        "description": "Re-check watched subjects and report what's new, stronger or gone quiet since last time.",
        "input_schema": _obj({"subject": {"type": "string", "description": "Optional: check only this one."}}),
    },
]


# --- Handlers -------------------------------------------------------------------------

def update_plan(ctx: ToolContext, args: dict) -> ToolResult:
    steps = [{"step": _short(s.get("step", ""), 120), "status": s.get("status", "todo")} for s in args.get("steps", [])][:12]
    ctx.conversation.plan = steps
    ctx.conversation.plan_missing = _short(args.get("missing", ""), 300)
    ctx.emit({"type": "plan", "steps": steps, "missing": ctx.conversation.plan_missing})
    return ToolResult("Plan updated.")


def ask_user(ctx: ToolContext, args: dict) -> ToolResult:
    ctx.emit({"type": "ask", "question": args.get("question", ""), "options": [o for o in args.get("options", [])][:5]})
    return ToolResult("The question is shown to the user. End your turn now and wait for their answer.", ends_turn=True)


def search_library(ctx: ToolContext, args: dict) -> ToolResult:
    lib = library.load_library()
    hits = lib.search(args.get("query", ""), 5)
    lines = []
    for p in hits:
        item_id = ctx.conversation.evidence.add_passage(p)
        lines.append(f"[{item_id}] {p.label}\n  {_short(p.text, 450)}")
    if not hits:
        entries = "; ".join(e["title"] for e in lib.entries())
        return ToolResult(f"No matches. Try other words. The library has: {entries}")
    return ToolResult("\n".join(lines) + "\nRead a passage in full with read_library_entry.")


def read_library_entry(ctx: ToolContext, args: dict) -> ToolResult:
    item = ctx.conversation.evidence.get(str(args.get("id", "")).strip())
    if not item or item.kind not in ("course material", "built-in summary"):
        return ToolResult("That isn't a library evidence ID from your searches. Use an ID like C2 or L5.", ok=False)
    passage = library.load_library().get(item.source)
    text = passage.text if passage else item.excerpt
    return ToolResult(f"[{item.id}] {item.title}\n{text[:5000]}")


def run_research(ctx: ToolContext, args: dict) -> ToolResult:
    subject = args.get("subject", "").strip() or ctx.controller.state.subject
    question = args.get("question", "").strip()
    business = ctx.business
    # Nothing private is allowed in a search, whoever wrote it.
    guard = ctx.controller.privacy if ctx.conversation.mode == "investigation" else PrivacyGuard(business, "")
    blocked = guard.check(subject)
    if blocked:
        return ToolResult(blocked, ok=False)

    def on_step(step):
        ctx.emit({"type": "step", "tool": f"research · {step.tool}", "target": step.target, "outcome": step.outcome,
                  "ok": not step.outcome.startswith(("Failed", "Skipped"))})

    investigating = ctx.conversation.mode == "investigation"
    run = agent.run_research(
        subject, "" if investigating else ctx.conversation.supplied_text, business=business,
        kind=ctx.conversation.kind, on_step=on_step, question=question, privacy=guard,
        max_tool_calls=RESEARCH_TOOL_CALLS,
        system_prompt=agent.INVESTIGATION_PROMPT if investigating else None,
    )
    ctx.controller.budget.add_counts(run.input_tokens, run.output_tokens)
    before = set(ctx.conversation.evidence.items)
    ids = ctx.conversation.evidence.add_signals(run.bundle.signals)
    known = {(s.source, s.url, s.title) for s in ctx.conversation.signals}
    ctx.conversation.signals.extend(s for s in run.bundle.signals if (s.source, s.url, s.title) not in known)
    new = [i for i in dict.fromkeys(ids) if i not in before]
    if new:
        ctx.controller.failures.clear()  # New evidence, so earlier failed steps may work now.
    lines = [f"Research summary (the sub-agent's own, unverified): {run.summary or 'none given'}"]
    lines.append(f"{len(new)} new evidence items, {len(ids)} found in all.")
    for item_id in new[:SHOWN_NEW_EVIDENCE]:
        item = ctx.conversation.evidence.get(item_id)
        lines.append(f"[{item.id}] {_short(item.title, 90)} ({item.date or 'no date'}): {_short(item.excerpt, 180)}")
    if len(new) > SHOWN_NEW_EVIDENCE:
        lines.append(f"...and {len(new) - SHOWN_NEW_EVIDENCE} more, all available to the later steps.")
    if run.stopped_by_limit:
        lines.append("The sub-agent stopped at its limit, so this may be incomplete.")
    if run.bundle.errors:
        lines.append("Problems: " + "; ".join(_short(e, 120) for e in run.bundle.errors[:4]))
    counts: dict[str, int] = {}
    for item_id in new:
        counts[item_id[0]] = counts.get(item_id[0], 0) + 1
    ctx.emit({"type": "card", "card": "research", "question": question, "new": len(new), "by_source": counts,
              "summary": run.summary})
    return ToolResult("\n".join(lines), ok=bool(ids) or not run.bundle.errors)


def research_trend(ctx: ToolContext, args: dict) -> ToolResult:
    topic = args.get("topic", "").strip()
    blocked = ctx.controller.privacy.check(topic) or PrivacyGuard(ctx.business, "").check(topic)
    if blocked:
        return ToolResult(blocked, ok=False)
    counts, signal = research.search_openalex_trend(topic)
    item_id = ctx.conversation.evidence.add_signal(signal)
    ctx.conversation.trends[topic] = {str(y): n for y, n in counts.items()}
    ctx.emit({"type": "card", "card": "trend", "topic": topic, "counts": ctx.conversation.trends[topic], "id": item_id})
    return ToolResult(f"[{item_id}] {signal.snippet}")


def get_business(ctx: ToolContext, args: dict) -> ToolResult:
    b = ctx.business
    if not b:
        return ToolResult("No business is active. Ask the user about their business, then use propose_business_profile.")
    lines = [f"{name}: {getattr(b, name) or '(empty)'} [{b.status(name)}]" for name in PROFILE_FIELDS]
    missing = b.missing_value_fields()
    if missing:
        lines.append("Missing value fields (ask the user): " + ", ".join(missing))
    return ToolResult("\n".join(lines))


def list_businesses(ctx: ToolContext, args: dict) -> ToolResult:
    rows = store.list_businesses(ctx.db_path)
    if not rows:
        return ToolResult("No businesses are saved yet.")
    active = ctx.conversation.business_id
    return ToolResult("\n".join(
        f"- {r['name']} ({r['runs']} analyses){' [active]' if r['business_id'] == active else ''}" for r in rows
    ))


def _pending(ctx: ToolContext, kind: str, payload: dict, summary: str) -> ToolResult:
    action = {"id": uuid.uuid4().hex[:10], "kind": kind, "payload": payload, "summary": summary, "status": "pending"}
    ctx.conversation.pending.append(action)
    ctx.emit({"type": "confirm", "action": action})
    return ToolResult(
        "Shown to the user to confirm or edit. Nothing is saved yet. End your turn now: you'll be told what they decide.",
        ends_turn=True,
    )


def propose_business_profile(ctx: ToolContext, args: dict) -> ToolResult:
    fields = {name: args.get(name) for name in PROFILE_FIELDS if args.get(name) not in (None, "", [])}
    estimated = [f for f in args.get("estimated_fields", []) if f in PROFILE_FIELDS]
    try:
        BusinessProfile(**{**{n: "" for n in VALUE_FIELDS if n != "value_drivers"}, **fields})
    except ValidationError as e:
        return ToolResult(f"That profile isn't valid: {e.errors()[0]['msg']}. Fill every required field.", ok=False)
    payload = {"fields": fields, "estimated": estimated, "business_id": ctx.conversation.business_id}
    verb = "Update" if ctx.conversation.business_id else "Save"
    return _pending(ctx, "business_profile", payload, f"{verb} the business profile for {fields.get('name')}")


def propose_fact(ctx: ToolContext, args: dict) -> ToolResult:
    if not ctx.conversation.business_id:
        return ToolResult("No business is active. Propose a full profile first.", ok=False)
    name, value_ = args.get("field"), args.get("value", "")
    if name not in PROFILE_FIELDS:
        return ToolResult(f"Unknown field {name!r}.", ok=False)
    if name == "value_drivers":
        value_ = [v.strip() for v in re.split(r"[;\n]", value_) if v.strip()][:5]
    payload = {"field": name, "value": value_, "source": args.get("source", ""), "business_id": ctx.conversation.business_id}
    return _pending(ctx, "fact", payload, f"Set {name.replace('_', ' ')} to: {value_}")


def classify(ctx: ToolContext, args: dict) -> ToolResult:
    subject = args.get("subject", "").strip()
    if not subject:
        return ToolResult("Give the subject to classify.", ok=False)
    kind = args.get("kind") if args.get("kind") in KIND_LABELS else "technology"
    conv = ctx.conversation
    bundle = ResearchBundle(query=subject, signals=list(conv.signals))
    usage: list = []
    try:
        result, dossier_md = classify_with_evidence(
            subject, conv.supplied_text, bundle, business=ctx.business, kind=kind,
            details=args.get("details", ""), usage=usage,
        )
    except NoEvidenceError:
        return ToolResult("There's no evidence yet. Use research first.", ok=False)
    finally:
        ctx.track(usage)
    run_id = store.save_classification(result, dossier_md, ctx.db_path, conv.business_id, kind)
    state = ctx.controller.state
    state.run_id, state.subject, state.box = run_id, subject, result.box
    state.has_value_score = state.has_review = False
    conv.kind, conv.details = kind, args.get("details", "")
    conv.financial_model = None
    if conv.title == "New conversation":
        conv.title = _short(subject, 60)
    ctx.emit({"type": "card", "card": "classification", "run_id": run_id, "result": result.model_dump()})
    return ToolResult(
        f"Box {result.box}, {result.confidence} confidence. {result.justification}\n"
        f"Business case: {result.business_case}. Saved as run {run_id}. The user sees this as a card."
    )


def score_value(ctx: ToolContext, args: dict) -> ToolResult:
    run = ctx.run()
    usage: list = []
    try:
        score = value.score_value(
            ctx.controller.state.subject, run["classification"], ctx.conversation.evidence, ctx.business,
            ctx.conversation.kind, ctx.conversation.details, usage=usage,
        )
    finally:
        ctx.track(usage)
    store.save_value_score(score, run["run_id"], ctx.db_path)
    ctx.controller.state.has_value_score = True
    ctx.emit({"type": "card", "card": "value", "run_id": run["run_id"], "result": score.model_dump()})
    traps = "; ".join(f"{value.TRAP_LABELS[t.trap]}: {t.explanation}" for t in score.traps) or "none"
    return ToolResult(f"{score.summary()}\nTraps: {traps}\nTo raise the weakest link: {score.raise_weakest_link}")


def run_system_review(ctx: ToolContext, args: dict) -> ToolResult:
    business = ctx.business
    if not business:
        return ToolResult("A system review needs a business. Ask the user about it and propose a profile.", ok=False)
    run = ctx.run()
    usage: list = []
    try:
        result = system_review.review(
            system_review.input_from_business(business, ctx.controller.state.subject), run["classification"], usage,
        )
    finally:
        ctx.track(usage)
    store.save_system_review(result, run["run_id"], ctx.db_path)
    ctx.controller.state.has_review = True
    ctx.emit({"type": "card", "card": "review", "run_id": run["run_id"], "result": result.model_dump()})
    return ToolResult(
        f"Profit potential {result.profit_potential}, risk {result.risk}, success likelihood {result.success_likelihood}.\n"
        f"Gaps: {'; '.join(result.gaps)}\nRecommended change: {result.recommended_change}"
    )


def build_roadmap(ctx: ToolContext, args: dict) -> ToolResult:
    run = ctx.run()
    usage: list = []
    try:
        plan = roadmap.generate_roadmap(run["classification"], run["system_review"], usage)
    finally:
        ctx.track(usage)
    store.save_roadmap(plan, run["system_review_run_id"], ctx.db_path)
    ctx.emit({"type": "card", "card": "roadmap", "run_id": run["run_id"], "result": plan.model_dump()})
    return ToolResult("Roadmap built: " + " | ".join(f"{p.phase}: {_short(p.description, 90)}" for p in plan.phases))


def _financial_model(ctx: ToolContext) -> finance.FinancialModel | None:
    data = ctx.conversation.financial_model
    return finance.FinancialModel.model_validate(data) if data else None


def write_deep_dive(ctx: ToolContext, args: dict) -> ToolResult:
    run = ctx.run()
    conv = ctx.conversation
    model = _financial_model(ctx)
    writer_input = deep_dive.build_writer_input(
        ctx.controller.state.subject, run["classification"], run["value_score"], conv.evidence, ctx.business,
        conv.kind, conv.details, run["system_review"], model, args.get("focus", ""),
    )
    usage: list = []

    def progress(message):
        ctx.emit({"type": "step", "tool": "deep-dive", "target": message, "outcome": "", "ok": True})

    try:
        checked = checker.write_checked_deep_dive(
            writer_input, conv.evidence, run["classification"], ctx.controller.state.subject,
            financial_model=model, usage=usage, on_progress=progress,
        )
    finally:
        ctx.track(usage)
    store.save_deep_dive(checked, conv.evidence, run["run_id"], ctx.db_path)
    report, check = checked.report, checked.check
    ctx.emit({"type": "card", "card": "deep_dive", "run_id": run["run_id"]})
    ready = sum(c.ready for c in report.changes)
    remaining = check.problems()
    lines = [
        f"Deep-dive written in {checked.rounds} draft(s). Checker: "
        + ("passed." if check.passed else f"{len(remaining)} issues still flagged after the last round."),
        f"Claims supported: {check.share_supported():.0%} of {len(check.verdicts)}.",
        f"Changes: {len(report.changes)}, {ready} ready to start, {len(report.changes) - ready} not ready (missing anchors).",
        f"Framing: {report.framing.framework}. {report.framing.pushback}",
        "Top changes: " + " | ".join(_short(c.what, 80) for c in report.changes[:3]),
    ]
    if remaining:
        lines.append("Still flagged: " + " | ".join(_short(p, 140) for p in remaining[:4]))
    lines.append("The user sees the full report as a card. Summarize the key points briefly; don't repeat it all.")
    return ToolResult("\n".join(lines))


def calculate_finance(ctx: ToolContext, args: dict) -> ToolResult:
    data = {k: v for k, v in args.items() if v is not None}
    try:
        assumptions = finance.FinancialAssumptions(**data)
    except ValidationError as e:
        return ToolResult(f"Those assumptions aren't valid: {e.errors()[0]['msg']}", ok=False)
    model = finance.build_model(assumptions)
    rows = finance.sensitivity(assumptions)
    ctx.conversation.financial_model = model.model_dump()
    base = next(s for s in model.scenarios if s.name == "Base")
    cur = assumptions.currency
    ctx.emit({"type": "card", "card": "finance", "model": model.model_dump(), "sensitivity": [r.model_dump() for r in rows]})
    estimated = ", ".join(f"{finance.ASSUMPTION_LABELS[k]} ({v})" for k, v in assumptions.estimated.items()) or "none"
    return ToolResult(
        f"Base NPV {finance.money(base.npv, cur)}, payback {finance.payback_text(base.payback_year)}, "
        f"ROI {finance.roi_text(base.roi)}. Risk-adjusted NPV {finance.money(model.risk_adjusted_npv, cur)}. "
        f"Break-even benefit {finance.money(model.breakeven_annual_benefit or 0, cur)} a year.\n"
        + "\n".join(f"{s.name}: NPV {finance.money(s.npv, cur)}" for s in model.scenarios)
        + f"\nBiggest sensitivity: {rows[0].label} (NPV {finance.money(rows[0].npv_at_low, cur)} to "
        f"{finance.money(rows[0].npv_at_high, cur)}).\nEstimated inputs: {estimated}. "
        "This isn't saved: the user can save numbers from the Business case view."
    )


def build_deck(ctx: ToolContext, args: dict) -> ToolResult:
    run = ctx.run()
    business = ctx.business
    data = deck.build_deck(
        run["classification"], run["system_review"], run["roadmap"], _financial_model(ctx),
        business_name=business.name if business else "", value_score=run["value_score"],
        deep_dive=run["deep_dive"]["report"] if run["deep_dive"] else None,
    )
    DECK_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", ctx.controller.state.subject.lower()).strip("-")[:40] or "analysis"
    path = DECK_DIR / f"{slug}-{datetime.now():%Y%m%d-%H%M%S}.pptx"
    path.write_bytes(data)
    ctx.emit({"type": "card", "card": "deck", "path": str(path), "name": path.name})
    return ToolResult(f"Deck ready: {path.name}. The user has a download button.")


def list_past_runs(ctx: ToolContext, args: dict) -> ToolResult:
    runs = store.list_runs(ctx.db_path, ctx.conversation.business_id)[:10]
    if not runs:
        return ToolResult("No earlier analyses.")
    return ToolResult("\n".join(
        f"- {r['run_id']}: {r['subject']} → Box {r['box']} ({r['created_at'][:10]})"
        f"{', reviewed' if r['has_review'] else ''}{', roadmap' if r['has_roadmap'] else ''}" for r in runs
    ))


def get_run(ctx: ToolContext, args: dict) -> ToolResult:
    run = store.get_run(str(args.get("run_id", "")).strip(), ctx.db_path)
    if not run:
        return ToolResult("No analysis with that run id.", ok=False)
    state = ctx.controller.state
    c = run["classification"]
    state.run_id, state.subject, state.box = run["run_id"], c.subject, c.box
    state.has_value_score = run["value_score"] is not None
    state.has_review = run["system_review"] is not None
    ctx.conversation.kind = run["subject_kind"] or "technology"
    if run["deep_dive"]:
        # Its evidence comes back too, so citations keep working.
        for item in run["deep_dive"]["evidence"].items.values():
            ctx.conversation.evidence.items.setdefault(item.id, item)
    parts = [f"Opened: {c.subject}, Box {c.box} ({c.confidence}). {c.justification}"]
    if run["value_score"]:
        parts.append(run["value_score"].summary())
    if run["system_review"]:
        parts.append(f"Review: {run['system_review'].recommended_change}")
    parts.append(f"Has roadmap: {run['roadmap'] is not None}. Has deep-dive: {run['deep_dive'] is not None}.")
    return ToolResult("\n".join(parts))


def watch_subject(ctx: ToolContext, args: dict) -> ToolResult:
    subject = args.get("subject", "").strip()
    blocked = PrivacyGuard(ctx.business, "").check(subject)
    if blocked:
        return ToolResult(blocked, ok=False)
    payload = {"subject": subject, "why": args.get("why", ""), "business_id": ctx.conversation.business_id}
    return _pending(ctx, "watch", payload, f"Watch {subject} for new signals")


def check_watchlist(ctx: ToolContext, args: dict) -> ToolResult:
    only = args.get("subject", "").strip().lower()
    watches = [w for w in watch.list_watches(ctx.db_path, ctx.conversation.business_id)
               if not only or w["subject"].lower() == only]
    if not watches:
        return ToolResult("The watchlist is empty" + (" for that subject." if only else ". Offer to watch a subject."))
    lines, usage = [], []

    def on_step(step):
        ctx.emit({"type": "step", "tool": f"watch · {step.tool}", "target": step.target, "outcome": step.outcome,
                  "ok": not step.outcome.startswith(("Failed", "Skipped"))})

    try:
        for w in watches[:5]:
            ctx.track(usage)
            usage = []
            if ctx.controller.budget.exceeded:
                lines.append("Stopped checking: this message reached its spending cap.")
                break
            report = watch.check_watch(w, ctx.business, ctx.db_path, usage, on_step)
            ctx.emit({"type": "card", "card": "watch", "report": report.model_dump()})
            lines.append(f"{report.subject}: {report.headline} ({len(report.new_signals)} new signals"
                         f"{', worth reassessing' if report.reassess else ''})")
    finally:
        ctx.track(usage)
    return ToolResult("\n".join(lines) + "\nThe user sees each report as a card.")


HANDLERS: dict[str, Callable[[ToolContext, dict], ToolResult]] = {
    "update_plan": update_plan,
    "ask_user": ask_user,
    "search_library": search_library,
    "read_library_entry": read_library_entry,
    "research": run_research,
    "research_trend": research_trend,
    "get_business": get_business,
    "list_businesses": list_businesses,
    "propose_business_profile": propose_business_profile,
    "propose_fact": propose_fact,
    "classify": classify,
    "score_value": score_value,
    "system_review": run_system_review,
    "build_roadmap": build_roadmap,
    "write_deep_dive": write_deep_dive,
    "calculate_finance": calculate_finance,
    "build_deck": build_deck,
    "list_past_runs": list_past_runs,
    "get_run": get_run,
    "watch_subject": watch_subject,
    "check_watchlist": check_watchlist,
}
assert {t["name"] for t in TOOLS} == set(HANDLERS), "every tool needs a handler"


def execute(ctx: ToolContext, name: str, args: dict, why: str = "", handlers: dict | None = None) -> ToolResult:
    """Runs one tool call through the control layer, and logs it."""
    handlers = handlers if handlers is not None else HANDLERS
    refusal = ctx.controller.before(name, args)
    if refusal:
        # Refused before it ran (limits, fixed rules, repeat failures), so it isn't a strike.
        ctx.controller.record(name, args, f"Refused: {refusal}", ok=False, why=why, strike=False)
        ctx.emit({"type": "step", "tool": name, "target": "", "outcome": f"Refused: {refusal}", "ok": False, "why": why})
        return ToolResult(refusal, ok=False)
    try:
        if name not in handlers:
            raise ValueError(f"The tool {name} isn't available here.")
        result = handlers[name](ctx, args)
    except (llm_client.LLMError, RuntimeError, ValueError, OSError) as e:
        result = ToolResult(f"That failed: {e}", ok=False)
    except Exception as e:  # noqa: BLE001 - a broken tool shouldn't end the conversation
        result = ToolResult(f"That failed unexpectedly: {type(e).__name__}: {e}", ok=False)
    entry = ctx.controller.record(name, args, result.text.splitlines()[0] if result.text else "", ok=result.ok, why=why,
                                  strike=result.strike)
    if name not in ("update_plan", "ask_user"):
        ctx.emit({"type": "step", "tool": name, "target": entry.target, "outcome": _short(entry.outcome, 160),
                  "ok": result.ok, "why": entry.why})
    return result
