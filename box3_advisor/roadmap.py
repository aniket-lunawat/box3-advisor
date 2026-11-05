"""
Step 3: Davenport-sequence roadmap generator. Takes the outputs of Steps 1
and 2 and produces a specific (not generic) phased plan.

NOT YET IMPLEMENTED. Build last, after classify.py and system_review.py
both work (see docs/LEVEL3_SPEC.md sections 6 and 10).
"""

from __future__ import annotations

from . import llm_client
from .schema import ClassificationResult, Roadmap, SystemReviewResult

ROADMAP_PRIMER = """\
Generate a disciplined adoption roadmap following Davenport & Ronanki's
exact sequence, as taught in NYU Tandon's Global Innovation course:

  1. Quick win — the smallest version of this that can prove in fast
  2. Proof of concept — pilot scope, kept deliberately small
  3. Business case check-in — tie back to: will this make money, save
     money, or both (see the classification's business_case field);
     explicitly note "check with finance" as a gate here
  4. Change management — who is affected, what resistance to expect, how
     to redesign roles rather than just reassure people (per the apparel
     retailer example from Davenport's article)
  5. Scale up — incremental, never "flip on everything at once" (per the
     TD Bank branch analogy / Bonifii's credit-union rollout)

Each phase's description must be SPECIFIC to the subject and organization
given — not generic boilerplate that could apply to anything.
"""


# TODO: build this function once classify.py and system_review.py work.
def generate_roadmap(
    classification: ClassificationResult,
    system_review: SystemReviewResult,
) -> Roadmap:
    """
    TODO:
      1. Build a user_content string combining both inputs (formatted).
      2. Call llm_client.call_claude(ROADMAP_PRIMER, user_content, Roadmap)
      3. Return the result.
    """
    raise NotImplementedError("Build after classify.py and system_review.py work.")
