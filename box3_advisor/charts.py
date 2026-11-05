"""
Interactive charts for the dashboard, in Altair.

Colors are the data-viz skill's validated categorical slots 1 to 3, the set that
stays distinguishable for colorblind readers even on scatter charts. Every chart
has hover tooltips, and a label or legend so color never carries meaning alone.
"""

from __future__ import annotations

import re

import altair as alt
import pandas as pd

from . import finance
from .finance import FinancialModel

BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
BOX_COLORS = {1: BLUE, 2: ORANGE, 3: AQUA}
BOX_NAMES = {1: "Box 1: Manage the present", 2: "Box 2: Abandon the past", 3: "Box 3: Create the future"}
SCENARIO_COLORS = {"Downside": ORANGE, "Base": BLUE, "Upside": AQUA}
SOURCE_NAMES = {
    "web": "Web and news",
    "sec_edgar": "SEC filings",
    "sec": "SEC filings",
    "arxiv": "Research papers",
    "document": "Documents read",
    "supplied": "Your reports",
}
LEVELS = ["low", "medium", "high"]

INK = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"
SURFACE = "#fcfcfb"


def _style(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    return (
        chart.configure_view(strokeWidth=0)
        .configure_axis(
            labelColor=MUTED, titleColor=INK, gridColor=GRID, domainColor=BASELINE,
            tickColor=BASELINE, labelFontSize=12, titleFontSize=12, titleFontWeight="normal",
        )
        .configure_legend(labelColor=INK, titleColor=INK, labelFontSize=12, orient="top", title=None)
        .configure(background="transparent", font="sans-serif")
    )


def cumulative_cash_data(model: FinancialModel) -> pd.DataFrame:
    rows = []
    for scenario in model.scenarios:
        total = 0.0
        for year, flow in enumerate(scenario.cash_flows):
            total += flow
            rows.append({
                "Year": year,
                "Scenario": scenario.name,
                "Cumulative cash": total,
                "Cumulative": finance.money(total, model.assumptions.currency),
            })
    return pd.DataFrame(rows)


def cash_flow_chart(model: FinancialModel) -> alt.TopLevelMixin:
    """Where each scenario's running total crosses zero is its payback."""
    data = cumulative_cash_data(model)
    names = list(SCENARIO_COLORS)
    color = alt.Color(
        "Scenario:N",
        scale=alt.Scale(domain=names, range=[SCENARIO_COLORS[n] for n in names]),
        sort=names,
        legend=alt.Legend(orient="top", direction="horizontal", title=None),
    )
    years = len(model.scenarios[0].cash_flows) - 1
    x = alt.X(
        "Year:Q",
        scale=alt.Scale(domain=[0, years + max(0.8, years * 0.17)], nice=False),
        axis=alt.Axis(values=list(range(years + 1)), format="d", grid=False),
    )
    y = alt.Y(
        "Cumulative cash:Q",
        axis=alt.Axis(format="~s", title=f"Cumulative cash ({model.assumptions.currency})", tickCount=5),
    )
    tooltip = ["Scenario:N", "Year:Q", alt.Tooltip("Cumulative:N", title="Cumulative cash")]
    lines = alt.Chart(data).mark_line(strokeWidth=2).encode(x=x, y=y, color=color)
    # Generous invisible hit areas, so hovering doesn't need pinpoint aim.
    points = alt.Chart(data).mark_point(size=500, opacity=0, filled=True).encode(x=x, y=y, color=color, tooltip=tooltip)
    visible = alt.Chart(data).mark_circle(size=64, stroke=SURFACE, strokeWidth=2, opacity=1).encode(x=x, y=y, color=color)
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=BASELINE, strokeWidth=1).encode(y="y:Q")
    last = data[data["Year"] == data["Year"].max()]
    labels = alt.Chart(last).mark_text(align="left", dx=10, color=INK, fontSize=12).encode(x=x, y=y, text="Scenario:N")
    return _style((zero + lines + visible + points + labels).properties(height=320, width="container"))


def npv_chart(model: FinancialModel) -> alt.TopLevelMixin:
    currency = model.assumptions.currency
    data = pd.DataFrame([
        {"Scenario": s.name, "NPV value": s.npv, "NPV": finance.money(s.npv, currency)}
        for s in model.scenarios
    ])
    names = list(SCENARIO_COLORS)
    y = alt.Y("Scenario:N", sort=names, title=None, axis=alt.Axis(domain=False, ticks=False, labelColor=INK))
    bars = alt.Chart(data).mark_bar(cornerRadiusEnd=4, height=22).encode(
        x=alt.X("NPV value:Q", title=f"NPV ({currency})", axis=alt.Axis(format="~s", tickCount=4)),
        y=y,
        color=alt.Color(
            "Scenario:N",
            scale=alt.Scale(domain=names, range=[SCENARIO_COLORS[n] for n in names]),
            legend=None,
        ),
        tooltip=["Scenario:N", "NPV:N"],
    )
    zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=BASELINE).encode(x="x:Q")
    return _style((bars + zero).properties(height=170, width="container"))


def box_balance_data(runs: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([
        {"Box": BOX_NAMES[box], "Number": box, "Initiatives": sum(1 for r in runs if r["box"] == box)}
        for box in (1, 2, 3)
    ])


def box_balance_chart(runs: list[dict]) -> alt.TopLevelMixin:
    """How the business's attention splits across the three boxes."""
    data = box_balance_data(runs)
    order = [BOX_NAMES[b] for b in (1, 2, 3)]
    base = alt.Chart(data).encode(
        y=alt.Y("Box:N", sort=order, title=None, axis=alt.Axis(domain=False, ticks=False, labelColor=INK, labelLimit=240)),
        x=alt.X("Initiatives:Q", axis=None, scale=alt.Scale(domainMin=0)),
        tooltip=["Box:N", "Initiatives:Q"],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, height=22).encode(
        color=alt.Color(
            "Box:N",
            scale=alt.Scale(domain=order, range=[BOX_COLORS[b] for b in (1, 2, 3)]),
            legend=None,
        )
    )
    labels = base.mark_text(align="left", dx=6, color=INK, fontSize=13).encode(text="Initiatives:Q")
    return _style((bars + labels).properties(height=150, width="container"))


def opportunity_map_data(points: list[dict]) -> pd.DataFrame:
    """Keeps only subjects rated in a system review, spread apart within each cell."""
    rated = [p for p in points if p.get("risk") and p.get("profit_potential")]
    cell_counts: dict[tuple[str, str], int] = {}
    rows = []
    for point in rated:
        cell = (point["risk"], point["profit_potential"])
        index = cell_counts.get(cell, 0)
        cell_counts[cell] = index + 1
        rows.append({
            "Subject": point["subject"],
            "Box": BOX_NAMES[point["box"]],
            "Group": f"Box {point['box']}",
            "Risk": point["risk"].capitalize(),
            "Profit potential": point["profit_potential"].capitalize(),
            "x": LEVELS.index(point["risk"]) + (index % 3 - 1) * 0.16,
            "y": LEVELS.index(point["profit_potential"]) + (index // 3 % 3 - 1) * 0.16,
        })
    return pd.DataFrame(rows)


def opportunity_map(points: list[dict], height: int = 300) -> alt.TopLevelMixin | None:
    """Risk against profit. Top-left is the place to be. None if nothing is rated yet."""
    data = opportunity_map_data(points)
    if data.empty:
        return None
    axis_labels = "datum.value == 0 ? 'Low' : datum.value == 1 ? 'Medium' : 'High'"
    scale = alt.Scale(domain=[-0.5, 2.5], nice=False)
    tick_values = [0, 1, 2]
    order = [f"Box {b}" for b in (1, 2, 3)]
    dots = alt.Chart(data).mark_circle(size=220, opacity=1, stroke=SURFACE, strokeWidth=2).encode(
        x=alt.X("x:Q", title="Risk", scale=scale, axis=alt.Axis(values=tick_values, labelExpr=axis_labels, grid=False)),
        y=alt.Y("y:Q", title="Profit potential", scale=scale, axis=alt.Axis(values=tick_values, labelExpr=axis_labels, grid=False)),
        color=alt.Color(
            "Group:N",
            sort=order,
            scale=alt.Scale(domain=order, range=[BOX_COLORS[b] for b in (1, 2, 3)]),
            legend=alt.Legend(orient="top", direction="horizontal", title=None) if len(data) > 1 else None,
        ),
        tooltip=["Subject:N", "Box:N", "Risk:N", "Profit potential:N"],
    )
    rules = pd.DataFrame({"at": [0.5, 1.5]})
    vertical = alt.Chart(rules).mark_rule(color=GRID).encode(x="at:Q")
    horizontal = alt.Chart(rules).mark_rule(color=GRID).encode(y="at:Q")
    return _style((vertical + horizontal + dots).properties(height=height, width="container"))


def signal_sources(weak_signals: list[str]) -> pd.DataFrame:
    """Counts how many cited signals came from each kind of source."""
    counts: dict[str, int] = {}
    for signal in weak_signals:
        match = re.match(r"\s*\(([a-z_ ]+)\)", signal.lower())
        name = SOURCE_NAMES.get(match.group(1).strip(), "Other") if match else "Other"
        counts[name] = counts.get(name, 0) + 1
    rows = [{"Source": name, "Signals": count} for name, count in counts.items()]
    return pd.DataFrame(rows, columns=["Source", "Signals"]).sort_values("Signals", ascending=False)


def signal_source_chart(weak_signals: list[str]) -> alt.TopLevelMixin | None:
    data = signal_sources(weak_signals)
    if data.empty:
        return None
    base = alt.Chart(data).encode(
        y=alt.Y("Source:N", sort="-x", title=None, axis=alt.Axis(domain=False, ticks=False, labelColor=INK, labelLimit=160)),
        x=alt.X("Signals:Q", axis=None, scale=alt.Scale(domainMin=0)),
        tooltip=["Source:N", "Signals:Q"],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, height=18, color=BLUE)
    labels = base.mark_text(align="left", dx=6, color=INK, fontSize=13).encode(text="Signals:Q")
    return _style((bars + labels).properties(height=max(90, 36 * len(data)), width="container"))
