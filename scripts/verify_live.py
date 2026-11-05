#!/usr/bin/env python3
"""
Runs the real-API checks from BUILD_LEVEL3.md, in build order, stopping at the
first failure. Needs ANTHROPIC_API_KEY in .env, and spends a small amount of
API credit. Saves to a temporary database, so your history stays clean.

  python scripts/verify_live.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import BaseModel  # noqa: E402

from box3_advisor import llm_client, roadmap, store, system_review  # noqa: E402
from box3_advisor.business import BusinessProfile  # noqa: E402
from box3_advisor.classify import classify_with_agent, classify_with_evidence  # noqa: E402

KNOWN_ANSWERS = [("large quantitative models", 3), ("LLMs for customer chatbots", 1)]

SAMPLE_ORG = system_review.SystemReviewInput(
    company_or_team="Northwind Logistics demand-planning group (fictional test data)",
    current_structure="Twelve analysts across three regions, each reporting to a regional "
    "operations director. No shared data science team.",
    current_management_model="Ad hoc: each region picks its own tools and forecasting methods.",
    objectives="Cut forecast error by a quarter and offer forecasting as a paid service to customers.",
    current_problem="Regional spreadsheets disagree, and finance doesn't trust the numbers.",
)


NORTHWIND = BusinessProfile(
    name="Northwind Freightways (fictional test data)",
    industry="Regional freight logistics",
    what_it_does="Runs trucking routes for retailers across three regions.",
    structure="Twelve planners across three regions, each under a regional operations director.",
    management_model="Ad hoc: each region picks its own tools.",
    objectives="Cut forecast error by a quarter and offer forecasting as a paid service.",
    current_problem="Regional spreadsheets disagree and finance doesn't trust the numbers.",
)
# The rules imply these answers. They aren't from the course material.
BUSINESS_CASES = [
    ("spreadsheet demand forecasting", "existing_product", "Our planners use spreadsheets to forecast demand.", {1, 2}),
    ("AI assistant that speeds up our planners' forecasts", "aspirational", "Helps planners do the same forecasts faster.", {1}),
    ("freight demand forecasts sold as a subscription", "aspirational", "A new paid data product we don't offer today.", {3}),
]


class Ping(BaseModel):
    answer: int


def main() -> int:
    if not llm_client.has_api_key():
        print("ANTHROPIC_API_KEY isn't set. Add it to .env first (see .env.example).")
        return 1

    print(f"Model: {llm_client.current_model()}\n")
    db_path = Path(tempfile.mkdtemp()) / "verify.db"

    print("1. llm_client: one real schema-validated call")
    ping = llm_client.call_claude("Answer the question.", "What is 2 + 2?", Ping)
    print(f"   Result: {ping.answer}")
    if ping.answer != 4:
        print("   FAILED: expected 4")
        return 1

    print("\n2. classify: known answers from the course material")
    results = {}
    failed = False
    for subject, expected in KNOWN_ANSWERS:
        result, dossier_md = classify_with_evidence(subject)
        results[subject] = (result, dossier_md)
        status = "ok" if result.box == expected else "WRONG"
        failed = failed or result.box != expected
        print(f"   {status}: {subject!r} -> Box {result.box} (expected Box {expected}), "
              f"confidence {result.confidence}")
        print(f"      {result.justification}")
    if failed:
        print("   FAILED: treat this as a bug and investigate the evidence and prompt.")
        return 1

    print("\n3. store: save a run and read it back")
    classification, dossier_md = results[KNOWN_ANSWERS[0][0]]
    run_id = store.save_classification(classification, dossier_md, db_path)
    if store.get_run(run_id, db_path)["classification"] != classification:
        print("   FAILED: what came back differs from what was saved")
        return 1
    print(f"   ok: run {run_id}")

    print("\n4. system_review: fictional sample organization")
    review = system_review.review(SAMPLE_ORG, classification)
    review_id = store.save_system_review(review, run_id, db_path)
    print(review.model_dump_json(indent=2))

    print("\n5. roadmap: built from steps 1 and 2")
    plan = roadmap.generate_roadmap(classification, review)
    store.save_roadmap(plan, review_id, db_path)
    print(plan.model_dump_json(indent=2))

    print("\n6. research agent: the same known answers, with Claude directing the research")
    for subject, expected in KNOWN_ANSWERS:
        result, dossier_md = classify_with_agent(subject)
        status = "ok" if result.box == expected else "WRONG"
        print(f"   {status}: {subject!r} -> Box {result.box} (expected Box {expected}), "
              f"confidence {result.confidence}")
        print(f"      {result.justification}")
        print(dossier_md[dossier_md.index("## Research agent steps"):])
        if result.box != expected:
            print("   FAILED: compare the steps above with the fixed research in step 2.")
            return 1

    print("\n7. business flow: subjects assessed for a saved business")
    for subject, kind, details, allowed in BUSINESS_CASES:
        result, _ = classify_with_evidence(subject, business=NORTHWIND, kind=kind, details=details)
        status = "ok" if result.box in allowed else "WRONG"
        print(f"   {status}: {subject!r} [{kind}] -> Box {result.box}, expected {sorted(allowed)}")
        if result.box not in allowed:
            print("   FAILED: check the evidence and the guidance for this kind of subject.")
            return 1

    print("\nAll automated checks passed. Read steps 4 and 5 yourself: the code can "
          "confirm their structure, but not whether the advice is sensible and specific.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as e:  # API failures and missing evidence
        print(f"\nFAILED: {e}")
        raise SystemExit(1)
