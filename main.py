#!/usr/bin/env python3
"""
Box 3 Advisor — CLI entry point.

Usage:
  python main.py "large quantitative models for enterprise forecasting"
  python main.py "Acme Corp's legacy CRM" --no-arxiv
  python main.py "speech reasoning models" --supplied gartner_excerpt.txt
  python main.py "large quantitative models" --classify
  python main.py "large quantitative models" --agent

Output:
  output/<slug>_dossier.md       -- readable research summary
  output/<slug>_prompt.txt       -- paste this into Claude for the classification

Exit codes: 0 = all sources answered, 1 = bad arguments or classification failed,
2 = files were written but at least one source failed.

Set BOX3_CONTACT_EMAIL to identify yourself to SEC EDGAR, as the SEC asks of
automated clients.

By default this does the research-gathering legwork for free, and you paste
the generated prompt into Claude yourself. --classify makes the Box 1/2/3 call
through the Anthropic API instead (needs ANTHROPIC_API_KEY) and saves it to the
dashboard's history. The dashboard is `streamlit run app.py`.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

from box3_advisor.documents import DocumentError, combine_documents
from box3_advisor.dossier import build_classification_prompt, build_dossier
from box3_advisor.research import gather


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return slug[:60] or "query"


def run_agent(query: str, supplied_material: str) -> int:
    from box3_advisor import store
    from box3_advisor.classify import classify_with_agent

    print(f"Research agent working on: {query!r} (this can take a few minutes) ...")
    try:
        result, dossier_md = classify_with_agent(query, supplied_material)
    except RuntimeError as e:  # missing key, API failure, or no evidence
        print(f"\nFailed: {e}", file=sys.stderr)
        return 1
    run_id = store.save_classification(result, dossier_md)
    print(f"\nSaved as run {run_id}")
    print(result.model_dump_json(indent=2))
    return 0


def _print_event(event: dict) -> None:
    kind = event["type"]
    if kind == "text" and event["role"] == "assistant":
        print(f"\nAdvisor: {event['text']}")
    elif kind == "plan":
        marks = {"done": "x", "doing": ">", "failed": "!", "skipped": "-", "todo": " "}
        print("\n  Plan: " + " | ".join(f"[{marks.get(s['status'], ' ')}] {s['step']}" for s in event["steps"]))
    elif kind == "step":
        print(f"  {'·' if event['ok'] else '✗'} {event['tool']}: {event['target'][:70]} {event['outcome'][:90]}".rstrip())
    elif kind == "card":
        print(f"  [{event['card']} card ready{': ' + event['name'] if event.get('name') else ''}]")
    elif kind == "ask":
        options = f" Options: {', '.join(event['options'])}" if event.get("options") else ""
        print(f"\nAdvisor asks: {event['question']}{options}")
    elif kind == "notice":
        print(f"  Note: {event['text']}")
    elif kind == "usage":
        m = event["message"]
        print(f"  (Tokens this message: {m['input']:,} in, {m['output']:,} out, {m['cache_read']:,} cached. "
              f"{m['weighted'] / m['limit']:.0%} of the cap.)")


def run_chat(business_name: str = "") -> int:
    """A conversation with the Advisor in the terminal. Type 'quit' to stop."""
    from box3_advisor import advisor, llm_client, store

    if not llm_client.has_api_key():
        print("ANTHROPIC_API_KEY isn't set. Add it to .env first.", file=sys.stderr)
        return 1
    conv = advisor.Conversation()
    if business_name:
        match = next((b for b in store.list_businesses() if b["name"].lower() == business_name.lower()), None)
        if not match:
            print(f"No saved business called {business_name!r}.", file=sys.stderr)
            return 1
        conv.business_id = match["business_id"]
    print(f"Box 3 Advisor ({llm_client.agent_model()}). Type 'quit' to stop.")
    while True:
        try:
            message = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if message.lower() in ("quit", "exit"):
            break
        while message:
            try:
                advisor.respond(conv, message, _print_event)
            except RuntimeError as e:
                print(f"\nFailed: {e}", file=sys.stderr)
                break
            message = ""
            for action in conv.open_pending():
                print(f"\n  Confirm? {action['summary']}")
                for name, value in action["payload"].get("fields", {}).items():
                    print(f"    {name}: {value}")
                answer = input("  Save this? [y/n] ").strip().lower()
                message = advisor.resolve_pending(conv, action["id"], answer.startswith("y"))
    print(f"\nConversation saved: {conv.title}")
    return 0


def run_watch() -> int:
    """Checks every watched subject and prints what changed."""
    from box3_advisor import llm_client, store, watch

    if not llm_client.has_api_key():
        print("ANTHROPIC_API_KEY isn't set. Add it to .env first.", file=sys.stderr)
        return 1
    watches = watch.list_watches()
    if not watches:
        print("The watchlist is empty. Ask the Advisor to watch a subject.")
        return 0
    for w in watches:
        business = store.get_business(w["business_id"]) if w["business_id"] else None
        print(f"\nChecking {w['subject']} ...")
        try:
            report = watch.check_watch(w, business)
        except RuntimeError as e:
            print(f"  Failed: {e}", file=sys.stderr)
            continue
        print(f"  {report.headline}")
        for s in report.new_signals:
            print(f"  + [{s.strength}] {s.signal} ({', '.join(s.citations)})")
        for item in report.getting_stronger:
            print(f"  ^ {item}")
        for item in report.gone_quiet:
            print(f"  - {item}")
        if report.reassess:
            print("  Worth reassessing the Box call or value score.")
    return 0


def _print_investigation_event(event: dict) -> None:
    kind = event["type"]
    if kind == "card" and event["card"] == "entity":
        e = event["entity"]
        alts = f" (could also mean: {', '.join(e['alternatives'])})" if e["alternatives"] else ""
        print(f"  = Identified: {e['canonical_name']}, {e['kind']}, {e['confidence']} confidence{alts}")
    elif kind == "card" and event["card"] == "findings":
        for f in event["findings"]:
            print(f"  + {f['id']} [{f['claim_type']}] {f['statement'][:110]} ({', '.join(f['citations'])})")
    elif kind == "card" and event["card"] == "gaps":
        for g in event["gaps"]:
            print(f"  ? {g['id']} gap ({g['action']}): {g['gap'][:110]}")
    elif kind == "card" and event["card"] == "opportunities":
        for o in event["opportunities"]:
            print(f"  * {o['id']} {o['title'][:70]}: {o['quality']}/125, adoption {o['existing_adoption']}")
    elif kind == "card" and event["card"] == "decisions":
        for d in event["decisions"]:
            print(f"  > {d['id']} {d['decision']}: {d['reason'][:100]}")
    elif kind == "step" and not event["tool"].startswith(("research ·", "report")):
        why = f"\n      why: {event['why'][:160]}" if event.get("why") else ""
        print(f"  {'·' if event['ok'] else '✗'} {event['tool']}: {event['target'][:70]} -> {event['outcome'][:100]}{why}")
    elif kind == "step" and event["tool"] == "report":
        print(f"    report: {event['target']}")
    else:
        _print_event(event)


def run_investigation(target: str, context_path: str = "") -> int:
    """Investigates a company or product from its name alone, and saves the trace and report."""
    from box3_advisor import investigation, llm_client

    if not llm_client.has_api_key():
        print("ANTHROPIC_API_KEY isn't set. Add it to .env first.", file=sys.stderr)
        return 1
    context = ""
    if context_path:
        path = pathlib.Path(context_path)
        try:
            context, _ = combine_documents([(path.name, path.read_bytes())])
        except (OSError, DocumentError) as e:
            print(f"Couldn't read {context_path}: {e}", file=sys.stderr)
            return 1
    print(f"Investigating {target!r} (agent: {llm_client.agent_model()}, research: {llm_client.current_model()}) ...")
    try:
        conv, result = investigation.investigate(target, context, _print_investigation_event)
    except RuntimeError as e:
        print(f"\nFailed: {e}", file=sys.stderr)
        return 1
    paths = investigation.save_outputs(conv)
    print(f"\nEnded by: {result.ended_by}. Report status: {conv.task.get('report_status')}.")
    for name, path in paths.items():
        print(f"{name.capitalize()}: {path}")
    print(f"Conversation saved as {conv.conversation_id}; continue it in the dashboard.")
    return 0


def main() -> int:
    # Windows consoles default to a code page that can't print every character.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if "--investigate" in sys.argv:
        inv = argparse.ArgumentParser(description="Investigate a company or product from its name alone")
        inv.add_argument("--investigate", required=True, metavar="NAME")
        inv.add_argument("--context", default="", help="Optional file of confidential business context")
        a = inv.parse_args()
        return run_investigation(a.investigate, a.context)
    if "--watch" in sys.argv:
        return run_watch()
    if "--chat" in sys.argv:
        chat = argparse.ArgumentParser(description="Talk to the Box 3 Advisor agent")
        chat.add_argument("--chat", action="store_true")
        chat.add_argument("--business", default="", help="Name of a saved business to work for")
        return run_chat(chat.parse_args().business)

    parser = argparse.ArgumentParser(description="Box 3 Advisor research tool. Use --chat to talk to the agent.")
    parser.add_argument("query", help="Technology, product, or company initiative to assess")
    parser.add_argument("--no-sec", action="store_true", help="Skip SEC EDGAR search")
    parser.add_argument("--no-arxiv", action="store_true", help="Skip arXiv search")
    parser.add_argument(
        "--supplied",
        type=pathlib.Path,
        default=None,
        help="Path to a PDF or text file of paywalled material you have access "
             "to (Gartner report, MIT Tech Review article, etc.)",
    )
    parser.add_argument(
        "--outdir",
        type=pathlib.Path,
        default=pathlib.Path("output"),
        help="Where to write the dossier and prompt files (default: ./output)",
    )
    parser.add_argument(
        "--classify",
        action="store_true",
        help="Also classify through the Anthropic API and save to history",
    )
    parser.add_argument(
        "--agent",
        action="store_true",
        help="Let Claude direct the research and classify the result, saving it to "
             "history (needs ANTHROPIC_API_KEY, uses more API credit than --classify)",
    )
    args = parser.parse_args()

    supplied_material = ""
    if args.supplied:
        if not args.supplied.exists():
            print(f"Error: --supplied file not found: {args.supplied}", file=sys.stderr)
            return 1
        try:
            supplied_material, warnings = combine_documents([(args.supplied.name, args.supplied.read_bytes())])
        except DocumentError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        for warning in warnings:
            print(f"Warning: {warning}", file=sys.stderr)

    if args.agent:
        return run_agent(args.query, supplied_material)

    print(f"Gathering free-source signals for: {args.query!r} ...")
    bundle = gather(
        args.query,
        include_sec=not args.no_sec,
        include_arxiv=not args.no_arxiv,
    )
    print(f"  -> {len(bundle.signals)} signal(s) found, {len(bundle.errors)} error(s)")

    args.outdir.mkdir(parents=True, exist_ok=True)
    slug = slugify(args.query)

    dossier_path = args.outdir / f"{slug}_dossier.md"
    prompt_path = args.outdir / f"{slug}_prompt.txt"

    dossier_path.write_text(build_dossier(bundle, supplied_material), encoding="utf-8")
    prompt_path.write_text(build_classification_prompt(bundle, supplied_material), encoding="utf-8")

    print(f"Dossier written to: {dossier_path}")
    print(f"Classification prompt written to: {prompt_path}")
    if args.classify:
        from box3_advisor import store
        from box3_advisor.classify import classify_with_evidence

        try:
            result, dossier_md = classify_with_evidence(args.query, supplied_material, bundle)
        except RuntimeError as e:  # missing key, API failure, or no evidence
            print(f"\nClassification failed: {e}", file=sys.stderr)
            return 1
        run_id = store.save_classification(result, dossier_md)
        print(f"\nSaved as run {run_id}")
        print(result.model_dump_json(indent=2))
    else:
        print("\nNext step: paste the contents of the prompt file into Claude to get "
              "the Box 1/2/3 classification, weak signals, and business-case framing.")

    if bundle.errors:
        print("\nWarning: some sources failed, so the evidence is partial:", file=sys.stderr)
        for error in bundle.errors:
            print(f"  {error}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
