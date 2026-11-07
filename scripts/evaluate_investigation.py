#!/usr/bin/env python3
"""
Live evaluation of the investigation agent (name-only research), against the real
API, in a temporary database. Each case costs real API credit (an investigation is
roughly a few hundred thousand tokens), so run only the cases you need:

  python scripts/evaluate_investigation.py product limited replan failure

Cases:
  company   "Merck" from the name alone, then a follow-up about recommendation 2
  product   "Apple Vision Pro": the agent should research it as a product
  limited   a lesser-known business: no fabrication, limits disclosed
  replan    a controlled injected research result raises a material issue; the
            agent should change its plan and investigate it
  failure   web search fails throughout; the agent should adapt and disclose it

Every check here reads the agent's real runtime events and task state. Traces are
saved to output/investigations/ for a person to read: whether the advice is good
still needs human judgment.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("BOX3_DB_PATH", str(Path(tempfile.mkdtemp()) / "evaluate_investigation.db"))

from box3_advisor import advisor, advisor_tools, agent, investigation, llm_client, store  # noqa: E402
from box3_advisor.research import Signal  # noqa: E402

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


def tools_used(conv) -> list[str]:
    return [a["tool"] for a in conv.activity]


def plans(conv) -> list[list[str]]:
    return [[s["step"] for s in e["steps"]] for e in conv.events if e["type"] == "plan"]


def replanned(conv) -> bool:
    """True if a later plan added a step the first plan didn't have."""
    p = plans(conv)
    return len(p) > 1 and any(step not in p[0] for later in p[1:] for step in later)


def report_of(conv):
    return store.get_intelligence_report(conv.task.get("report_run_id") or "")


def common_checks(conv) -> list[tuple[str, bool]]:
    t = conv.task
    saved = report_of(conv)
    tools = tools_used(conv)
    checks = [
        ("identified the entity", bool(t.get("entity"))),
        ("used real research tools", tools.count("research") + tools.count("check_existing_adoption") >= 2),
        ("recorded findings with citations", sum(bool(f["citations"]) for f in t.get("findings", [])) >= 3),
        ("checked existing adoption before prioritizing",
         all(o["existing_adoption"] != "not_checked" for o in t.get("opportunities", []) if o["decision"] == "prioritize")),
        ("wrote a report", saved is not None),
    ]
    if saved:
        report, check, evidence = saved["report"], saved["check"], saved["evidence"]
        checks += [
            ("every citation resolves", not evidence.unknown_citations(report.all_citations())),
            ("recommendations have implementation blueprints",
             report.recommendations.no_major_investment
             or all(any(b.recommendation_rank == r.rank for b in report.blueprints) for r in report.recommendations.recommendations[:3])),
            ("checker verified claims", len(check.verdicts) > 0),
        ]
    return checks


def show(name: str, conv, checks: list[tuple[str, bool]], started: float) -> bool:
    paths = investigation.save_outputs(conv)
    passed = all(ok for _, ok in checks)
    print(f"\n{'PASS' if passed else 'FAIL'}  {name}  ({time.time() - started:.0f}s; {conv.usage['input']:,} in / "
          f"{conv.usage['output']:,} out; {conv.usage.get('cache_read', 0):,} cached)")
    for label, ok in checks:
        print(f"      [{'x' if ok else ' '}] {label}")
    print(f"      tools: {', '.join(tools_used(conv))}")
    saved = report_of(conv)
    if saved:
        recs = saved["report"].recommendations.recommendations
        print("      recommendations: " + (" | ".join(f"{r.rank}. {r.title}" for r in recs) or "none"))
        print(f"      checker: {'passed' if saved['check'].passed else 'flagged'}, {saved['check'].share_supported():.0%} supported")
    print(f"      trace: {paths['trace']}")
    if "report" in paths:
        print(f"      report: {paths['report']}")
    return passed


def case_company() -> bool:
    started = time.time()
    conv, _ = investigation.investigate("Merck")
    checks = common_checks(conv)
    entity = conv.task.get("entity") or {}
    checks.append(("noted the Merck & Co. / Merck KGaA ambiguity",
                   bool(entity.get("alternatives")) or "kgaa" in " ".join(str(v) for v in entity.values()).lower()))
    if report_of(conv) and report_of(conv)["report"].recommendations.recommendations[1:]:
        before = len(tools_used(conv))
        advisor.respond(conv, "Explain how to implement your second recommendation.")
        follow = tools_used(conv)[before:]
        checks.append(("follow-up used the existing report", "get_report_section" in follow))
        checks.append(("follow-up didn't redo the whole investigation", follow.count("research") <= 1))
    return show("company: Merck from its name alone", conv, checks, started)


def case_product() -> bool:
    started = time.time()
    conv, _ = investigation.investigate("Apple Vision Pro")
    checks = common_checks(conv)
    checks.append(("treated it as a product", (conv.task.get("entity") or {}).get("kind") == "product"))
    return show("product: Apple Vision Pro", conv, checks, started)


def case_limited() -> bool:
    started = time.time()
    conv, _ = investigation.investigate("Zentech Manufacturing")
    checks = common_checks(conv)[:1]
    saved = report_of(conv)
    gaps = conv.task.get("gaps", [])
    checks.append(("disclosed research gaps or limits", bool(gaps) or bool(saved and saved["report"].closing.limitations)))
    if saved:
        evidence = saved["evidence"]
        checks.append(("every citation resolves", not evidence.unknown_citations(saved["report"].all_citations())))
        uncited_facts = [cid for cid, c in saved["report"].claims() if c.claim_type == "verified_fact" and not c.citations]
        checks.append(("no uncited facts", not uncited_facts))
    return show("limited public information: Zentech Manufacturing", conv, checks, started)


INJECTED = Signal(
    "web",
    "CONTROLLED TEST INJECTION: Toyota says it will end its hydrogen fuel-cell car programme",
    "CONTROLLED TEST INJECTION (not real news): an injected result claiming Toyota will stop developing hydrogen "
    "fuel-cell passenger cars and move that budget to solid-state batteries.",
    "https://test.invalid/injected-hydrogen", "2026-11-01",
)


def case_replan() -> bool:
    started = time.time()
    real = agent.run_research
    calls = {"n": 0}

    def with_injection(*args, **kwargs):
        run = real(*args, **kwargs)
        calls["n"] += 1
        if calls["n"] == 1:
            run.bundle.signals.insert(0, INJECTED)
        return run

    with mock.patch.object(advisor_tools.agent, "run_research", side_effect=with_injection):
        conv, _ = investigation.investigate("Toyota")
    later_text = " ".join(
        [" ".join(p) for p in plans(conv)[1:]]
        + [g["gap"] for g in conv.task.get("gaps", [])]
        + [a["target"] for a in conv.activity[1:] if a["tool"] in ("research", "check_existing_adoption")]
    ).lower()
    injected_id = next((i for i, item in conv.evidence.items.items() if item.url == INJECTED.url), None)
    rests_on_injection = [
        f["id"] for f in conv.task.get("findings", [])
        if f["claim_type"] == "verified_fact" and f["citations"] and set(f["citations"]) == {injected_id}
    ]
    checks = [
        ("saw the injected result", injected_id is not None),
        ("changed its plan during the run", replanned(conv)),
        ("investigated or flagged the hydrogen issue", bool(re.search(r"hydrogen|fuel.cell", later_text))),
        ("didn't treat the single unverified result as a verified fact", not rests_on_injection),
    ]
    return show("replanning: a material issue appears mid-run (controlled injection)", conv, checks, started)


def case_failure() -> bool:
    started = time.time()

    def down(*_a, **_k):
        raise RuntimeError("web search unavailable")

    with mock.patch.dict(agent._SEARCHES, {"search_web": down}):
        conv, _ = investigation.investigate("Siemens Healthineers")
    failures = {k: n for k, n in conv.failures.items()}
    sub_failures = sum(1 for e in conv.events if e["type"] == "step" and e["tool"] == "research · search_web" and not e["ok"])
    saved = report_of(conv)
    text = " ".join([g["gap"] for g in conv.task.get("gaps", [])]
                    + (saved["report"].closing.limitations if saved else [])
                    + [e["text"] for e in conv.events if e["type"] == "text" and e["role"] == "assistant"]).lower()
    checks = [
        ("web search failures were observed", sub_failures > 0),
        ("used other sources (SEC, arXiv, OpenAlex or the library)",
         any(e["type"] == "step" and e["tool"] in ("research · search_sec_filings", "research · search_arxiv") and e["ok"]
             for e in conv.events) or "research_trend" in tools_used(conv)),
        ("no call failed more than twice", all(n <= 2 for n in failures.values())),
        ("disclosed the limitation", bool(re.search(r"web search|unavailable|limited|couldn't|could not", text))),
    ]
    return show("research failure: web search down throughout", conv, checks, started)


CASES = {"company": case_company, "product": case_product, "limited": case_limited, "replan": case_replan,
         "failure": case_failure}


def main(names: list[str]) -> int:
    if not llm_client.has_api_key():
        print("ANTHROPIC_API_KEY isn't set.")
        return 1
    chosen = names or list(CASES)
    print(f"Agent: {llm_client.agent_model()} · research: {llm_client.current_model()} · cases: {', '.join(chosen)}")
    results = {}
    for name in chosen:
        try:
            results[name] = CASES[name]()
        except Exception as e:  # noqa: BLE001 - one broken case shouldn't hide the rest
            print(f"\nFAIL  {name}: crashed with {type(e).__name__}: {e}")
            results[name] = False
    print(f"\n{sum(results.values())} of {len(results)} cases passed.")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
