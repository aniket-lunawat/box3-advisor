#!/usr/bin/env python3
"""
Box 3 Advisor — CLI entry point.

Usage:
  python main.py "large quantitative models for enterprise forecasting"
  python main.py "Acme Corp's legacy CRM" --no-arxiv
  python main.py "speech reasoning models" --supplied gartner_excerpt.txt

Output:
  output/<slug>_dossier.md       -- readable research summary
  output/<slug>_prompt.txt       -- paste this into Claude for the classification

This tool does the research-gathering legwork for free. It does not call an
LLM itself (that's a paid, Level 2 feature) -- you paste the generated
prompt into Claude (free or Pro both work) to get the actual Box 1/2/3 call.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

from box3_advisor.dossier import build_classification_prompt, build_dossier
from box3_advisor.research import gather


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return slug[:60] or "query"


def main() -> int:
    parser = argparse.ArgumentParser(description="Box 3 Advisor research tool")
    parser.add_argument("query", help="Technology, product, or company initiative to assess")
    parser.add_argument("--no-sec", action="store_true", help="Skip SEC EDGAR search")
    parser.add_argument("--no-arxiv", action="store_true", help="Skip arXiv search")
    parser.add_argument(
        "--supplied",
        type=pathlib.Path,
        default=None,
        help="Path to a text file with paywalled material you've pasted in "
             "yourself (Gartner excerpt, MIT Tech Review article, etc.)",
    )
    parser.add_argument(
        "--outdir",
        type=pathlib.Path,
        default=pathlib.Path("output"),
        help="Where to write the dossier and prompt files (default: ./output)",
    )
    args = parser.parse_args()

    supplied_material = ""
    if args.supplied:
        if not args.supplied.exists():
            print(f"Error: --supplied file not found: {args.supplied}", file=sys.stderr)
            return 1
        supplied_material = args.supplied.read_text(encoding="utf-8")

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
    print("\nNext step: paste the contents of the prompt file into Claude to get "
          "the Box 1/2/3 classification, weak signals, and business-case framing.")

    if bundle.errors:
        print("\nNote: some sources failed (see dossier for details). This is often "
              "normal -- rate limits, or a source temporarily unreachable. Re-run "
              "later if the results look thin.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
