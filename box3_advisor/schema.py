"""
Shared data contracts between every Level 3 step (classify -> system_review
-> roadmap -> store -> dashboard). See docs/LEVEL3_SPEC.md section 2.

These are enforced on the LLM's output via llm_client.call_claude's
tool-use call, not parsed from free text. A validation failure is sent back
to the model once so it can correct itself.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

DAVENPORT_STEPS = (
    "understand_tech",
    "center_of_excellence",
    "portfolio_and_business_case",
    "scale_up_change_management",
)

ROADMAP_SEQUENCE = (
    "quick_win",
    "proof_of_concept",
    "business_case_checkin",
    "change_management",
    "scale_up",
)


class ClassificationResult(BaseModel):
    subject: str
    box: Literal[1, 2, 3]
    justification: str = Field(description="One line.")
    weak_signals: list[str] = Field(
        description="Each entry should cite its source type, e.g. "
        "'(web) ...' / '(arxiv) ...' / '(sec_edgar) ...' / '(document) ...' / '(supplied) ...'. "
        "(supplied) means files the user provided, not research notes."
    )
    whats_changing: str | None = None
    davenport_readiness: dict[str, bool] = Field(
        description="Exactly these keys, true only where the research shows "
        "evidence of that step: " + ", ".join(DAVENPORT_STEPS),
        # A free-form dict can't be enforced as a strict tool schema, so spell out the keys.
        json_schema_extra={
            "properties": {step: {"type": "boolean"} for step in DAVENPORT_STEPS},
            "required": list(DAVENPORT_STEPS),
            "additionalProperties": False,
        },
    )
    business_case: Literal["make_money", "save_money", "both", "unclear"]
    confidence: Literal["low", "medium", "high"]

    @field_validator("davenport_readiness")
    @classmethod
    def _has_every_step(cls, value: dict[str, bool]) -> dict[str, bool]:
        if set(value) != set(DAVENPORT_STEPS):
            raise ValueError(f"keys must be exactly {list(DAVENPORT_STEPS)}, got {sorted(value)}")
        return value


class SystemReviewResult(BaseModel):
    company_or_team: str
    current_state_summary: str = Field(description="Two or three plain sentences.")
    management_model: str = Field(description="How decisions and ownership currently work, in one or two sentences.")
    gaps: list[str] = Field(
        description="The 4 to 6 gaps that matter most, most important first. Each is one "
        "sentence, starting with a short label and a colon, like 'No owner: nobody runs forecasting.'"
    )
    recommended_change: str = Field(
        description="The single most important move, as one short sentence, then at most three more sentences."
    )
    profit_potential: Literal["low", "medium", "high"]
    risk: Literal["low", "medium", "high"]
    success_likelihood: Literal["low", "medium", "high"]


class RoadmapPhase(BaseModel):
    phase: Literal[
        "quick_win",
        "proof_of_concept",
        "business_case_checkin",
        "change_management",
        "scale_up",
    ]
    description: str = Field(description="One short sentence on the goal, then at most four sentences of specifics.")
    owner_suggestion: str | None = Field(default=None, description="One sentence.")
    risk_notes: str | None = Field(default=None, description="One or two sentences.")


class Roadmap(BaseModel):
    subject: str
    phases: list[RoadmapPhase] = Field(
        description="Exactly one entry per phase, in this order: " + ", ".join(ROADMAP_SEQUENCE)
    )

    @model_validator(mode="after")
    def _follows_davenport_sequence(self) -> "Roadmap":
        actual = tuple(p.phase for p in self.phases)
        if actual != ROADMAP_SEQUENCE:
            raise ValueError(f"phases must be exactly {list(ROADMAP_SEQUENCE)} in order, got {list(actual)}")
        return self
