"""
A saved business, and the context it adds to an analysis.

This is the second way into the tool: save a business once, then assess its
existing products, technologies it's weighing up, or ideas it aspires to, with
every step tailored to that business.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SubjectKind = Literal["technology", "existing_product", "aspirational"]

KIND_LABELS: dict[str, str] = {
    "existing_product": "Existing product or technology",
    "technology": "Technology to adopt",
    "aspirational": "Aspirational idea or invention",
}

# How the Box 1/2/3 rules apply to each kind of subject.
KIND_GUIDANCE: dict[str, str] = {
    "technology": (
        "This is a technology being assessed. Apply the rules as written."
    ),
    "existing_product": (
        "The business already has this. Judge where it stands now: Box 1 if it's "
        "still healthy core business, Box 2 if the evidence shows it's obsolete, being "
        "cannibalized or draining resources, and Box 3 only if it's being used to create "
        "a product, service or business model that didn't exist before."
    ),
    "aspirational": (
        "The business is considering this and hasn't adopted it. Box 3 only if it would "
        "create a new product, service or business model. If it would just improve an "
        "existing process, it's Box 1 with better tools, however new or exciting it sounds. "
        "Enthusiasm isn't evidence, so an unproven idea should get lower confidence."
    ),
}


class BusinessProfile(BaseModel):
    name: str = Field(min_length=1)
    industry: str = Field(min_length=1)
    what_it_does: str = Field(min_length=1)
    structure: str = Field(min_length=1)  # teams, reporting lines
    management_model: str = Field(min_length=1)
    objectives: str = Field(min_length=1)
    current_problem: str = Field(min_length=1)


def context_block(
    business: BusinessProfile | None, kind: SubjectKind = "technology", details: str = ""
) -> str:
    """Text for the classification prompt. Empty for a plain technology scan."""
    parts = []
    if kind != "technology" or business:
        parts.append(f"## How to read this subject\n{KIND_GUIDANCE[kind]}")
    if details.strip():
        parts.append(f"## What the user says this subject is\n{details.strip()}")
    if business:
        parts.append(
            "## The business this is for (assess the subject for this business)\n"
            f"Name: {business.name}\n"
            f"Industry: {business.industry}\n"
            f"What it does: {business.what_it_does}\n"
            f"Objectives: {business.objectives}\n"
            f"Current problem: {business.current_problem}"
        )
    return "\n\n".join(parts)
