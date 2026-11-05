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


def main() -> int:
    parser = argparse.ArgumentParser(description="Box 3 Advisor research tool")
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
