"""
A simple financial model built only from assumptions the user enters.

Claude plays no part in these numbers: everything is plain arithmetic, so they
can be checked by hand, and they're only as good as the assumptions going in.

Timing: year 0 is the upfront cost, and benefits and running costs arrive at the
end of each later year. Benefits grow in a straight line to full scale over
`ramp_up_years`, while running costs apply in full from year 1.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# (name, benefit multiplier, cost multiplier). Fixed and shown wherever results appear.
SCENARIOS = (
    ("Downside", 0.5, 1.25),
    ("Base", 1.0, 1.0),
    ("Upside", 1.5, 1.0),
)
SCENARIO_NOTE = "Downside: benefits x0.5, costs x1.25. Upside: benefits x1.5, same costs."

# Only a starting point for the form, which the user can change.
DEFAULT_PROBABILITY = {"low": 0.25, "medium": 0.5, "high": 0.75}


class FinancialAssumptions(BaseModel):
    currency: Literal["USD", "INR", "EUR", "GBP"] = "USD"
    upfront_cost: float = Field(ge=0)
    annual_running_cost: float = Field(ge=0)
    annual_benefit_at_full_scale: float = Field(ge=0)
    years: int = Field(default=5, ge=1, le=15)
    ramp_up_years: int = Field(default=2, ge=1, le=15)
    discount_rate: float = Field(default=0.1, ge=0, le=1)
    success_probability: float = Field(default=0.5, ge=0, le=1)


class ScenarioResult(BaseModel):
    name: str
    cash_flows: list[float]  # index 0 is year 0
    npv: float
    payback_year: int | None  # first year cumulative cash turns non-negative, if any
    roi: float | None  # net gain / total costs, over the horizon; None if there are no costs


class FinancialModel(BaseModel):
    assumptions: FinancialAssumptions
    scenarios: list[ScenarioResult]
    risk_adjusted_npv: float
    breakeven_annual_benefit: float | None  # full-scale benefit where base NPV is zero


def _discount(value: float, rate: float, year: int) -> float:
    return value / (1 + rate) ** year


def _ramp(year: int, ramp_up_years: int) -> float:
    return min(1.0, year / ramp_up_years)


def _scenario(a: FinancialAssumptions, name: str, benefit_x: float, cost_x: float) -> ScenarioResult:
    upfront = a.upfront_cost * cost_x
    running = a.annual_running_cost * cost_x
    flows = [-upfront]
    total_benefit = 0.0
    for year in range(1, a.years + 1):
        benefit = a.annual_benefit_at_full_scale * benefit_x * _ramp(year, a.ramp_up_years)
        total_benefit += benefit
        flows.append(benefit - running)

    cumulative = 0.0
    payback = None
    for year, flow in enumerate(flows):
        cumulative += flow
        # Year 0 can't "pay back" unless there's nothing to pay back.
        if cumulative >= 0 and (year > 0 or upfront == 0):
            payback = year
            break

    total_costs = upfront + running * a.years
    return ScenarioResult(
        name=name,
        cash_flows=flows,
        npv=sum(_discount(f, a.discount_rate, y) for y, f in enumerate(flows)),
        payback_year=payback,
        roi=(total_benefit - total_costs) / total_costs if total_costs else None,
    )


def build_model(assumptions: FinancialAssumptions) -> FinancialModel:
    scenarios = [_scenario(assumptions, *s) for s in SCENARIOS]
    base = next(s for s in scenarios if s.name == "Base")

    # If the bet fails, assume the upfront cost is lost and it stops there.
    p = assumptions.success_probability
    risk_adjusted = p * base.npv + (1 - p) * -assumptions.upfront_cost

    # NPV is linear in the benefit, so solve for it directly.
    rate = assumptions.discount_rate
    costs_pv = assumptions.upfront_cost + sum(
        _discount(assumptions.annual_running_cost, rate, y) for y in range(1, assumptions.years + 1)
    )
    benefit_pv_per_unit = sum(
        _discount(_ramp(y, assumptions.ramp_up_years), rate, y) for y in range(1, assumptions.years + 1)
    )
    return FinancialModel(
        assumptions=assumptions,
        scenarios=scenarios,
        risk_adjusted_npv=risk_adjusted,
        breakeven_annual_benefit=costs_pv / benefit_pv_per_unit if benefit_pv_per_unit else None,
    )


def money(value: float, currency: str) -> str:
    sign = "-" if value < 0 else ""
    size = abs(value)
    if size >= 1_000_000_000:
        amount = f"{size / 1_000_000_000:,.2f}B"
    elif size >= 1_000_000:
        amount = f"{size / 1_000_000:,.2f}M"
    else:
        amount = f"{size:,.0f}"
    return f"{sign}{currency} {amount}"


def payback_text(year: int | None) -> str:
    return "Not within horizon" if year is None else f"Year {year}"


def roi_text(roi: float | None) -> str:
    return "n/a" if roi is None else f"{roi:.0%}"
