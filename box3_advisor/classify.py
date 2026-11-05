"""
Step 1, automated: replaces Level 1's "paste this prompt into Claude"
manual step with a direct API call. Build this second, right after
llm_client.py is proven working (see docs/LEVEL3_SPEC.md section 10).

Reuses all of Level 1's research-gathering and prompt-building logic —
only the last step changes.
"""

from __future__ import annotations

from . import dossier, llm_client, research
from .schema import ClassificationResult


def classify(query: str, supplied_material: str = "") -> ClassificationResult:
    bundle = research.gather(query)
    prompt_text = dossier.build_classification_prompt(bundle, supplied_material)
    return llm_client.call_claude(
        system_prompt=dossier.FRAMEWORK_PRIMER,
        user_content=prompt_text,
        response_model=ClassificationResult,
    )


# TODO once llm_client works: test against subjects with a known-correct
# answer from the midterm deck before trusting this on anything new, e.g.:
#   classify("large quantitative models")  -> expect box == 3
#   classify("LLMs for customer chatbots")  -> expect box == 1
