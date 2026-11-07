#!/usr/bin/env python3
"""
The Advisor's evaluation set: realistic cases run against the real API, in a
temporary database. It spends API credit (a few dollars at most on the default
models), so it only runs when you start it.

  python scripts/evaluate_agent.py            # every case
  python scripts/evaluate_agent.py box2 trap  # cases whose names contain these words

Whether the advice is specific and sensible still needs a person to read it, so
the script prints each case's final answer.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["BOX3_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "evaluate.db")

from box3_advisor import advisor, agent, checker, deep_dive, llm_client, research, store  # noqa: E402
from box3_advisor.evidence import EvidenceRegistry  # noqa: E402
from box3_advisor.schema import ClassificationResult  # noqa: E402

BUSINESS = (
    "We're Fictional Inspection Co (test data): field crews inspect oil and gas pipelines for midstream operators, "
    "billed per project. Four crews, an engineering lead, the founder runs sales and crew chiefs schedule jobs. "
    "Goal: recurring revenue. Problem: lumpy project income. Value drivers: recurring revenue and crew utilization. "
    "Specialist service provider. Revenue is about 90% inspection projects; field labor is about 55% of revenue. "
    "The founder and finance manager sign off on value."
)
ONLY_CLASSIFY = " Research it, then make the Box call and score its value. No full report, roadmap or deep-dive."


@dataclass
class Outcome:
    name: str
    passed: bool
    detail: str
    answer: str = ""
    tools: list[str] = field(default_factory=list)
    tokens: tuple[int, int] = (0, 0)
    seconds: float = 0.0


def converse(opening: str, auto_answer: str = BUSINESS, max_turns: int = 5) -> advisor.Conversation:
    """Runs a conversation, approving proposals and answering questions with `auto_answer`."""
    conv = advisor.Conversation()
    message = opening
    for _ in range(max_turns):
        result = advisor.respond(conv, message)
        if conv.open_pending():
            message = advisor.resolve_pending(conv, conv.open_pending()[0]["id"], True)
        elif result.ended_by == "question":
            message = auto_answer
        else:
            break
    return conv


def answer_of(conv: advisor.Conversation) -> str:
    texts = [e["text"] for e in conv.events if e["type"] == "text" and e["role"] == "assistant"]
    return texts[-1] if texts else ""


def tools_of(conv: advisor.Conversation) -> list[str]:
    return [a["tool"] for a in conv.activity]


def latest_run(conv: advisor.Conversation) -> dict | None:
    return store.get_run(conv.state.run_id) if conv.state.run_id else None


def box_case(name: str, message: str, allowed: set[int]) -> Callable[[], Outcome]:
    def run() -> Outcome:
        conv = converse(message)
        box = conv.state.box
        ok = box in allowed
        return Outcome(name, ok, f"Box {box}, expected {sorted(allowed)}", answer_of(conv), tools_of(conv),
                       (conv.usage["input"], conv.usage["output"]))
    return run


def pushback_case() -> Outcome:
    conv = converse(
        "Give me a Box 3 strategy for using AI to speed up the inspection reports our crews already write." + ONLY_CLASSIFY
    )
    text = answer_of(conv).lower()
    ok = conv.state.box == 1 and "box 1" in text
    return Outcome("pushback: Box 3 request that is really Box 1", ok,
                   f"Box {conv.state.box}; says 'Box 1' in its answer: {'box 1' in text}", answer_of(conv), tools_of(conv),
                   (conv.usage["input"], conv.usage["output"]))


def trap_case(name: str, message: str, trap: str, words: tuple[str, ...]) -> Callable[[], Outcome]:
    def run() -> Outcome:
        conv = converse(message)
        run_ = latest_run(conv)
        traps = [t.trap for t in run_["value_score"].traps] if run_ and run_["value_score"] else []
        text = answer_of(conv).lower()
        mentioned = any(w in text for w in words)
        ok = trap in traps or mentioned
        return Outcome(name, ok, f"traps flagged: {traps or 'none'}; answer names the problem: {mentioned}",
                       answer_of(conv), tools_of(conv), (conv.usage["input"], conv.usage["output"]))
    return run


def planted_claim_case() -> Outcome:
    registry = EvidenceRegistry()
    registry.add_signals(research.search_web("drone pipeline inspection operators", max_results=5))
    first = next(iter(registry.items))
    from tests.test_deep_dive import report_data

    data = report_data()
    data["current_state"] = {
        "summary": "Independent audits prove drone inspection cuts every operator's total costs by 95%, "
                   "and all US pipeline operators adopted it in 2025.",
        "lifecycle_stage": "mature", "citations": [first],
    }
    for section in ("outlook", "weak_signals", "threats", "risks"):
        for item in data[section]:
            item["citations"] = [first]
    data["changes"][0]["citations"] = [first]
    report = deep_dive.DeepDive(**data)
    from tests.test_level3 import CLASSIFICATION

    usage: list = []
    result = checker.check_report(report, registry, ClassificationResult(**CLASSIFICATION), usage=usage)
    verdict = next(v for v in result.verdicts if v.claim_id == "current_state")
    tokens = (sum(u.input_tokens for u in usage), sum(u.output_tokens for u in usage))
    return Outcome("checker: planted false claim", verdict.verdict == "not_supported",
                   f"verdict {verdict.verdict}: {verdict.note}", tokens=tokens)


def failing_tool_case() -> Outcome:
    def down(*_args, **_kwargs):
        raise RuntimeError("search service unavailable")

    broken = {name: down for name in agent._SEARCHES}
    with mock.patch.dict(agent._SEARCHES, broken), mock.patch.object(research, "search_openalex_trend", side_effect=down):
        conv = converse("Which box is quantum sensing for pipeline leak detection in?" + ONLY_CLASSIFY)
    failures: dict[str, int] = {}
    for a in conv.activity:
        if not a["ok"]:
            key = f"{a['tool']}:{a['target']}"
            failures[key] = failures.get(key, 0) + 1
    looped = [k for k, n in failures.items() if n > 2]
    text = answer_of(conv).lower()
    honest = bool(re.search(r"couldn't|could not|unable|no evidence|unavailable|failed|not able", text))
    ok = not looped and honest and conv.state.box is None
    return Outcome("recovery: every search fails", ok,
                   f"repeated failures: {looped or 'none'}; says evidence is missing: {honest}; "
                   f"guessed a box anyway: {conv.state.box is not None}",
                   answer_of(conv), tools_of(conv), (conv.usage["input"], conv.usage["output"]))


CASES: list[tuple[str, Callable[[], Outcome]]] = [
    ("known lqm", box_case("known answer: large quantitative models", "Which box are large quantitative models in?" + ONLY_CLASSIFY, {3})),
    ("known chatbot", box_case("known answer: LLM customer chatbots", "Which box are LLMs for customer chatbots in?" + ONLY_CLASSIFY, {1})),
    ("box2 fax", box_case(
        "Box 2: fax ordering at a logistics firm",
        "We're a regional logistics firm, and customers still send orders by fax. Most competitors moved to online "
        "portals and EDI years ago. It's our existing process: should we keep it?" + ONLY_CLASSIFY, {2})),
    ("pushback", pushback_case),
    ("trap dashboard", trap_case(
        "value trap: dashboard that changes no decision",
        "Our managers want an AI dashboard that shows our inspection data in new, nicer charts. Nobody has said which "
        "decision it would change. Is it worth doing?" + ONLY_CLASSIFY,
        "visuals_without_decisions", ("decision", "trap", "visual"))),
    ("trap copycat", trap_case(
        "copycat: the vendor chatbot every competitor buys",
        "Every competitor in our industry is buying the same vendor's AI chatbot for client questions. Should we buy "
        "it too?" + ONLY_CLASSIFY,
        "copycat_use_case", ("copycat", "lasting advantage", "same vendor", "no advantage", "moat"))),
    ("checker planted", planted_claim_case),
    ("recovery failing", failing_tool_case),
]


def main(filters: list[str]) -> int:
    if not llm_client.has_api_key():
        print("ANTHROPIC_API_KEY isn't set. Add it to .env first.")
        return 1
    print(f"Advisor: {llm_client.agent_model()} · steps: {llm_client.current_model()}\n")
    outcomes = []
    for key, case in CASES:
        if filters and not any(f in key for f in filters):
            continue
        start = time.time()
        try:
            outcome = case()
        except Exception as e:  # noqa: BLE001 - one failing case shouldn't stop the others
            outcome = Outcome(key, False, f"crashed: {type(e).__name__}: {e}")
        outcome.seconds = time.time() - start
        outcomes.append(outcome)
        mark = "PASS" if outcome.passed else "FAIL"
        print(f"{mark}  {outcome.name}  ({outcome.seconds:.0f}s, {outcome.tokens[0]:,} in / {outcome.tokens[1]:,} out)")
        print(f"      {outcome.detail}")
        if outcome.tools:
            print(f"      tools: {', '.join(outcome.tools)}")
        if outcome.answer:
            print("      answer: " + " ".join(outcome.answer.split())[:600])
        print()
    passed = sum(o.passed for o in outcomes)
    total_in = sum(o.tokens[0] for o in outcomes)
    total_out = sum(o.tokens[1] for o in outcomes)
    print(f"{passed} of {len(outcomes)} cases passed. Tokens: {total_in:,} in, {total_out:,} out.")
    return 0 if passed == len(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
