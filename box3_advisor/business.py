"""
A saved business, and the context it adds to an analysis.

This is the second way into the tool: save a business once, then assess its
existing products, technologies it's weighing up, or ideas it aspires to, with
every step tailored to that business.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

FactStatus = Literal["confirmed", "estimated"]
STALE_AFTER_DAYS = 365

# Added from the course article on AI value (Rogers & Sankaranarayanan, HBR 2026).
# Optional, so profiles saved before they existed still load.
VALUE_FIELDS = {
    "value_drivers": "Value drivers",
    "value_chain_position": "Position in the value chain",
    "income_statement_lines": "Main income-statement lines",
    "value_signoff": "Who signs off on value",
}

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
    value_drivers: list[str] = Field(default_factory=list, max_length=5)
    value_chain_position: str = ""
    income_statement_lines: str = ""  # Revenue streams and big cost lines, as rough shares
    value_signoff: str = ""
    # Which fields the user confirmed and which the agent estimated, and when each
    # was last set. A field with no entry was typed by the user, so it's confirmed.
    field_status: dict[str, FactStatus] = Field(default_factory=dict)
    field_updated: dict[str, str] = Field(default_factory=dict)

    def status(self, field_name: str, now: datetime | None = None) -> str:
        """confirmed, estimated or stale (set more than a year ago)."""
        updated = self.field_updated.get(field_name)
        if updated:
            age = (now or datetime.now(timezone.utc)) - datetime.fromisoformat(updated)
            if age.days > STALE_AFTER_DAYS:
                return "stale"
        return self.field_status.get(field_name, "confirmed")

    def missing_value_fields(self) -> list[str]:
        return [label for name, label in VALUE_FIELDS.items() if not getattr(self, name)]

    def with_updates(self, updates: dict, status: FactStatus = "confirmed") -> "BusinessProfile":
        """A copy with `updates` applied, each field marked with `status` and today's date."""
        now = datetime.now(timezone.utc).isoformat()
        data = {**self.model_dump(), **updates}
        data["field_status"] = {**self.field_status, **{k: status for k in updates}}
        data["field_updated"] = {**self.field_updated, **{k: now for k in updates}}
        return BusinessProfile.model_validate(data)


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
            + value_block(business)
        )
    return "\n\n".join(parts)


def value_block(business: BusinessProfile) -> str:
    """The value fields, each labelled, for prompts. Empty if none are filled in."""
    lines = []
    for name, label in VALUE_FIELDS.items():
        value = getattr(business, name)
        if value:
            shown = "; ".join(value) if isinstance(value, list) else value
            lines.append(f"{label} ({business.status(name)}): {shown}")
    return "\n" + "\n".join(lines) if lines else ""
