"""
Step 2: organizational diagnostic. Not a research step (nothing to scan
the web for here) — a guided questionnaire fed to Claude alongside the
Step 1 ClassificationResult, producing a SystemReviewResult.

NOT YET IMPLEMENTED. Build after classify.py works (see
docs/LEVEL3_SPEC.md sections 5 and 10).
"""

from __future__ import annotations

from pydantic import BaseModel

from . import llm_client
from .schema import ClassificationResult, SystemReviewResult


class SystemReviewInput(BaseModel):
    """Collected from the dashboard's Step 2 form."""

    company_or_team: str
    current_structure: str       # teams, reporting lines
    current_management_model: str  # centralized / center-of-excellence / ad hoc / etc
    objectives: str
    current_problem: str
    proposed_change: str | None = None  # defaults to the Step 1 subject if omitted


SYSTEM_REVIEW_PRIMER = """\
You are assessing an organization's readiness to make a specific change,
using Davenport & Ronanki's adoption framework (center of excellence ->
portfolio/proof of concept -> business case -> scale up) as taught in NYU
Tandon's Global Innovation course.

Given the organization's current state and a proposed change (classified
separately as Box 1/2/3), identify the gaps between where they are and
what the change requires, and give a business-case assessment: profit
potential, risk, and likelihood of success — each as low/medium/high, with
reasoning grounded in what was actually described, not generic advice.
"""

# TODO: build this function once llm_client.py works.
def review(inputs: SystemReviewInput, classification: ClassificationResult) -> SystemReviewResult:
    """
    TODO:
      1. Build a user_content string combining `inputs` (formatted) and
         `classification` (formatted) — the model needs both to reason
         about "does this org's current state support this specific
         change."
      2. Call llm_client.call_claude(SYSTEM_REVIEW_PRIMER, user_content,
         SystemReviewResult)
      3. Return the result.
    """
    raise NotImplementedError("Build after classify.py is proven working.")
