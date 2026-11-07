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

from pydantic import BaseModel, Field, model_validator

# (name, benefit multiplier, cost multiplier). Fixed and shown wherever results appear.
SCENARIOS = (
    ("Downside", 0.5, 1.25),
    ("Base", 1.0, 1.0),
    ("Upside", 1.5, 1.0),
)
SCENARIO_NOTE = "Downside: benefits x0.5, costs x1.25. Upside: benefits x1.5, same costs."

# Only a starting point for the form, which the user can change.
DEFAULT_PROBABILITY = {"low": 0.25, "medium": 0.5, "high": 0.75}


IncomeLine = Literal["revenue", "new_revenue", "cost_of_goods_sold", "operating_expenses"]
INCOME_LINE_LABELS = {
    "revenue": "Existing revenue",
    "new_revenue": "New revenue",
    "cost_of_goods_sold": "Cost of goods sold",
    "operating_expenses": "Operating expenses",
}
ASSUMPTION_LABELS = {
    "upfront_cost": "Upfront cost",
    "annual_running_cost": "Running cost per year",
    "annual_benefit_at_full_scale": "Yearly benefit at full scale",
    "years": "Years",
    "ramp_up_years": "Years to reach full scale",
    "discount_rate": "Discount rate",
    "success_probability": "Chance of success",
}


class BenefitLine(BaseModel):
    """Where part of the yearly benefit comes from, following the course article's
    advice to tie every AI investment to a line of the income statement."""

    line: IncomeLine
    description: str
    annual_amount_at_full_scale: float = Field(ge=0)


class FinancialAssumptions(BaseModel):
    currency: Literal["USD", "INR", "EUR", "GBP"] = "USD"
    upfront_cost: float = Field(ge=0)
    annual_running_cost: float = Field(ge=0)
    annual_benefit_at_full_scale: float = Field(ge=0)
    years: int = Field(default=5, ge=1, le=15)
    ramp_up_years: int = Field(default=2, ge=1, le=15)
    discount_rate: float = Field(default=0.1, ge=0, le=1)
    success_probability: float = Field(default=0.5, ge=0, le=1)
    # Fields the agent suggested rather than the user typing them, each with where
    # the estimate came from. Anything not listed was entered by the user.
    estimated: dict[str, str] = Field(default_factory=dict)
    benefit_lines: list[BenefitLine] = Field(default_factory=list)

    @model_validator(mode="after")
    def _lines_add_up(self) -> "FinancialAssumptions":
        unknown = set(self.estimated) - set(ASSUMPTION_LABELS)
        if unknown:
            raise ValueError(f"Unknown assumptions marked as estimated: {sorted(unknown)}")
        if self.benefit_lines:
            total = sum(line.annual_amount_at_full_scale for line in self.benefit_lines)
            if abs(total - self.annual_benefit_at_full_scale) > max(1.0, 0.01 * self.annual_benefit_at_full_scale):
                raise ValueError(
                    f"The benefit lines add up to {total:,.0f}, but the yearly benefit is "
                    f"{self.annual_benefit_at_full_scale:,.0f}. They need to match."
                )
        return self

    def source_of(self, field_name: str) -> str:
        return "estimated" if field_name in self.estimated else "confirmed"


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


SENSITIVITY_SWING = 0.2
SENSITIVITY_FIELDS = ("annual_benefit_at_full_scale", "upfront_cost", "annual_running_cost", "discount_rate")


class SensitivityRow(BaseModel):
    field: str
    label: str
    low_value: float
    high_value: float
    npv_at_low: float
    npv_at_high: float

    @property
    def spread(self) -> float:
        return abs(self.npv_at_high - self.npv_at_low)


def _base_npv(assumptions: FinancialAssumptions) -> float:
    return _scenario(assumptions, "Base", 1.0, 1.0).npv


def sensitivity(assumptions: FinancialAssumptions, swing: float = SENSITIVITY_SWING) -> list[SensitivityRow]:
    """
    How much the base NPV moves when each assumption is changed on its own:
    money and rates by ±`swing`, and the ramp-up by one year either way.
    Largest effect first, for a tornado chart.
    """
    rows = []
    for name in SENSITIVITY_FIELDS:
        value = getattr(assumptions, name)
        low, high = value * (1 - swing), value * (1 + swing)
        if name == "discount_rate":
            low, high = max(0.0, low), min(1.0, high)
        rows.append(_row(assumptions, name, low, high))
    ramp = assumptions.ramp_up_years
    rows.append(_row(assumptions, "ramp_up_years", max(1, ramp - 1), min(15, ramp + 1)))
    return sorted(rows, key=lambda r: r.spread, reverse=True)


def _row(assumptions: FinancialAssumptions, name: str, low: float, high: float) -> SensitivityRow:
    def npv_with(value):
        return _base_npv(assumptions.model_copy(update={name: value}))

    return SensitivityRow(
        field=name, label=ASSUMPTION_LABELS[name], low_value=low, high_value=high,
        npv_at_low=npv_with(low), npv_at_high=npv_with(high),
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
