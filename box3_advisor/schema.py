"""
Shared data contracts between every Level 3 step (classify -> system_review
-> roadmap -> store -> dashboard). See docs/LEVEL3_SPEC.md section 2.

These are enforced on the LLM's output via llm_client.call_claude's
structured tool-use call, not parsed from free text.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ClassificationResult(BaseModel):
    subject: str
    box: Literal[1, 2, 3]
    justification: str = Field(description="One line.")
    weak_signals: list[str] = Field(
        description="Each entry should cite its source type, e.g. "
        "'(web) ...' / '(arxiv) ...' / '(sec_edgar) ...' / '(supplied) ...'"
    )
    whats_changing: str | None = None
    davenport_readiness: dict[str, bool] = Field(
        default_factory=dict,
        description="Keys: understand_tech, center_of_excellence, "
        "portfolio_and_business_case, scale_up_change_management",
    )
    business_case: Literal["make_money", "save_money", "both", "unclear"]
    confidence: Literal["low", "medium", "high"]


class SystemReviewResult(BaseModel):
    company_or_team: str
    current_state_summary: str
    management_model: str
    gaps: list[str]
    recommended_change: str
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
    description: str
    owner_suggestion: str | None = None
    risk_notes: str | None = None


class Roadmap(BaseModel):
    subject: str
    phases: list[RoadmapPhase]
