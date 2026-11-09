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

# The data-viz skill's categorical slots 1 to 3, in their dark-mode steps (validated on a dark surface).
BLUE, ORANGE, AQUA = "#3987e5", "#d95926", "#199e70"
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

INK = "#cbd5e1"
MUTED = "#64748b"
GRID = "#1e293b"
BASELINE = "#334155"
SURFACE = "#0f172a"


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


# --- Agent charts ------------------------------------------------------------------------
# Single-series charts use one neutral tone, with the accent marking what matters most,
# and always a text label, so nothing depends on color alone.

ACCENT = "#00f2fe"
NEUTRAL = "#475569"
STATUS = {"supported": "#0ca30c", "partly_supported": "#fab219", "outdated": "#ec835a", "not_supported": "#d03b3b"}
LEVEL_INDEX = {"low": 0, "medium": 1, "high": 2}


def value_equation_data(score) -> pd.DataFrame:
    from .value import FACTOR_LABELS, FACTORS

    weakest = set(score.weakest)
    return pd.DataFrame([{
        "Factor": FACTOR_LABELS[f], "Score": score.factor(f).score,
        "Label": f"{score.factor(f).score}/5" + (" · weakest link" if f in weakest else ""),
        "Weakest": f in weakest, "Why": score.factor(f).reasoning,
    } for f in FACTORS])


def value_equation_chart(score) -> alt.TopLevelMixin:
    """Three factors out of 5. They multiply, so the weakest one sets the ceiling."""
    data = value_equation_data(score)
    base = alt.Chart(data).encode(
        y=alt.Y("Factor:N", sort=list(data["Factor"]), title=None,
                axis=alt.Axis(domain=False, ticks=False, labelColor=INK, labelLimit=200)),
        x=alt.X("Score:Q", scale=alt.Scale(domain=[0, 5]), axis=alt.Axis(values=[0, 1, 2, 3, 4, 5], title=None, grid=True)),
        tooltip=["Factor:N", "Score:Q", alt.Tooltip("Why:N", title="Why")],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, height=20).encode(
        color=alt.condition("datum.Weakest", alt.value(ACCENT), alt.value(NEUTRAL)))
    labels = base.mark_text(align="left", dx=6, color=INK, fontSize=12).encode(text="Label:N")
    return _style((bars + labels).properties(height=130, width="container"))


def trend_data(counts: dict) -> pd.DataFrame:
    years = sorted(int(y) for y in counts)
    last = years[-1] if years else None
    return pd.DataFrame([{
        "Year": y, "Papers": int(counts[str(y)] if str(y) in counts else counts[y]),
        "Note": "Partial year" if y == last else "",
    } for y in years])


def trend_chart(counts: dict) -> alt.TopLevelMixin:
    """Research papers per year. The current year is partial, so it's drawn hollow."""
    data = trend_data(counts)
    x = alt.X("Year:O", title=None, axis=alt.Axis(labelAngle=0, grid=False))
    y = alt.Y("Papers:Q", title=None, axis=alt.Axis(format="~s", tickCount=4))
    full = data[data["Note"] == ""]
    line = alt.Chart(full).mark_line(strokeWidth=2, color=ACCENT).encode(x=x, y=y)
    # Full years are solid dots; the partial year is a hollow ring in the same color.
    dots = alt.Chart(data).mark_point(size=80, filled=True, stroke=ACCENT, strokeWidth=2, opacity=1).encode(
        x=x, y=y, fill=alt.condition("datum.Note == ''", alt.value(ACCENT), alt.value(SURFACE)),
        tooltip=["Year:O", alt.Tooltip("Papers:Q", format=","), "Note:N"],
    )
    return _style((line + dots).properties(height=220, width="container"))


def impact_effort_data(changes) -> pd.DataFrame:
    rows, cells = [], {}
    for i, c in enumerate(changes, 1):
        cell = (c.effort, c.impact)
        n = cells.get(cell, 0)
        cells[cell] = n + 1
        rows.append({
            "Change": f"{i}. {c.what}", "Number": str(i), "Box": f"Box {c.box}",
            "Effort": c.effort.capitalize(), "Impact": c.impact.capitalize(),
            "Ready": "Ready to start" if c.ready else "Not ready: " + ", ".join(c.missing_anchors()),
            "x": LEVEL_INDEX[c.effort] + (n % 3 - 1) * 0.14, "y": LEVEL_INDEX[c.impact] + (n // 3 % 3 - 1) * 0.14,
        })
    return pd.DataFrame(rows)


def impact_effort_chart(changes) -> alt.TopLevelMixin | None:
    """Impact against effort for each change. Top-left is quick wins."""
    data = impact_effort_data(changes)
    if data.empty:
        return None
    labels_expr = "datum.value == 0 ? 'Low' : datum.value == 1 ? 'Medium' : 'High'"
    scale = alt.Scale(domain=[-0.5, 2.5], nice=False)
    order = [f"Box {b}" for b in (1, 2, 3)]
    enc = dict(
        x=alt.X("x:Q", title="Effort", scale=scale, axis=alt.Axis(values=[0, 1, 2], labelExpr=labels_expr, grid=False)),
        y=alt.Y("y:Q", title="Impact", scale=scale, axis=alt.Axis(values=[0, 1, 2], labelExpr=labels_expr, grid=False)),
    )
    dots = alt.Chart(data).mark_circle(size=420, opacity=1, stroke=SURFACE, strokeWidth=2).encode(
        **enc,
        color=alt.Color("Box:N", sort=order, scale=alt.Scale(domain=order, range=[BOX_COLORS[b] for b in (1, 2, 3)]),
                        legend=alt.Legend(orient="top", direction="horizontal", title=None)),
        tooltip=["Change:N", "Box:N", "Effort:N", "Impact:N", "Ready:N"],
    )
    numbers = alt.Chart(data).mark_text(color="#0b0f19", fontSize=12, fontWeight="bold").encode(**enc, text="Number:N")
    rules = pd.DataFrame({"at": [0.5, 1.5]})
    grid = alt.Chart(rules).mark_rule(color=GRID).encode(x="at:Q") + alt.Chart(rules).mark_rule(color=GRID).encode(y="at:Q")
    return _style((grid + dots + numbers).properties(height=300, width="container"))


def tornado_data(rows, currency: str) -> pd.DataFrame:
    out = []
    for r in rows:
        for side, npv, val in (("Lower", r.npv_at_low, r.low_value), ("Higher", r.npv_at_high, r.high_value)):
            shown = f"{val:.0%}" if r.field == "discount_rate" else (f"{val:.0f} yr" if r.field == "ramp_up_years" else finance.money(val, currency))
            out.append({"Assumption": r.label, "Side": side, "NPV value": npv, "NPV": finance.money(npv, currency), "Input": shown})
    return pd.DataFrame(out)


def tornado_chart(rows, base_npv: float, currency: str) -> alt.TopLevelMixin:
    """How far base NPV moves when each assumption changes on its own. Biggest at the top."""
    data = tornado_data(rows, currency)
    order = [r.label for r in rows]
    bars = alt.Chart(data).mark_bar(height=16, cornerRadius=3).encode(
        y=alt.Y("Assumption:N", sort=order, title=None, axis=alt.Axis(domain=False, ticks=False, labelColor=INK, labelLimit=200)),
        x=alt.X("NPV value:Q", title=f"Base NPV ({currency})", axis=alt.Axis(format="~s", tickCount=5)),
        x2=alt.datum(base_npv),
        color=alt.Color("Side:N", scale=alt.Scale(domain=["Lower", "Higher"], range=[NEUTRAL, ACCENT]),
                        legend=alt.Legend(orient="top", direction="horizontal", title="Assumption set")),
        tooltip=["Assumption:N", "Side:N", alt.Tooltip("Input:N", title="Input"), alt.Tooltip("NPV:N", title="NPV")],
    )
    base = alt.Chart(pd.DataFrame({"x": [base_npv]})).mark_rule(color=INK, strokeWidth=1).encode(x="x:Q")
    return _style((bars + base).properties(height=max(150, 34 * len(rows)), width="container"))


def verdict_counts(verdicts) -> pd.DataFrame:
    from .checker import VERDICT_LABELS

    rows = [{"Verdict": VERDICT_LABELS[k], "Key": k, "Claims": sum(v.verdict == k for v in verdicts)} for k in VERDICT_LABELS]
    return pd.DataFrame([r for r in rows if r["Claims"]])


# --- Investigation charts -----------------------------------------------------------------
# Built only from the agent's recorded opportunities and report: nothing is invented to fill a chart.

DECISION_LABELS = {"prioritize": "Prioritized", "deprioritize": "Deprioritized", "reject": "Rejected", "undecided": "Undecided"}


def opportunity_ranking_data(opportunities: list[dict]) -> pd.DataFrame:
    rows = [{
        "Opportunity": f"{o['id']} {o['title'][:60]}", "Quality": o["quality"],
        "Decision": DECISION_LABELS.get(o.get("decision", "undecided"), "Undecided"),
        "Scores": f"importance {o['problem_importance']} x capability {o['capability']} x feasibility {o['feasibility']}",
        "Adoption": o["existing_adoption"].replace("_", " "), "Box": f"Box {o['box']}",
    } for o in opportunities if not (o.get("superseded_by") or o.get("decision_reason", "").startswith("Superseded"))]
    return pd.DataFrame(rows).sort_values("Quality", ascending=False) if rows else pd.DataFrame()


def opportunity_ranking_chart(opportunities: list[dict]) -> alt.TopLevelMixin | None:
    """Opportunity quality out of 125, prioritized ones in the accent, with the decision as a text label."""
    data = opportunity_ranking_data(opportunities)
    if data.empty:
        return None
    order = list(data["Opportunity"])  # Already sorted by quality, best first
    base = alt.Chart(data).encode(
        y=alt.Y("Opportunity:N", sort=order, title=None,
                axis=alt.Axis(domain=False, ticks=False, labelColor=INK, labelLimit=320, labelOverlap=False)),
        x=alt.X("Quality:Q", scale=alt.Scale(domain=[0, 125]), title="Opportunity quality (out of 125)",
                axis=alt.Axis(values=[0, 25, 50, 75, 100, 125])),
        tooltip=["Opportunity:N", "Quality:Q", "Scores:N", "Decision:N", "Adoption:N", "Box:N"],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, height=16).encode(
        color=alt.condition("datum.Decision == 'Prioritized'", alt.value(ACCENT), alt.value(NEUTRAL)))
    labels = base.mark_text(align="left", dx=6, color=INK, fontSize=11).encode(
        text=alt.Text("label:N"),
    ).transform_calculate(label="datum.Quality + ' · ' + datum.Decision")
    return _style((bars + labels).properties(height=max(120, 36 * len(data)), width="container"))


def opportunity_matrix(opportunities: list[dict]) -> alt.TopLevelMixin | None:
    """Impact against effort, as the agent rated them. Prioritized ones are filled with the accent."""
    live = [o for o in opportunities if not (o.get("superseded_by") or o.get("decision_reason", "").startswith("Superseded"))]
    if not live:
        return None
    rows, cells = [], {}
    for o in live:
        cell = (o["effort"], o["impact"])
        n = cells.get(cell, 0)
        cells[cell] = n + 1
        rows.append({
            "Opportunity": o["title"], "Id": o["id"].replace("OPP", ""), "Decision": DECISION_LABELS.get(o["decision"], ""),
            "Effort": o["effort"].capitalize(), "Impact": o["impact"].capitalize(), "Quality": o["quality"],
            "x": LEVEL_INDEX[o["effort"]] + (n % 3 - 1) * 0.15, "y": LEVEL_INDEX[o["impact"]] + (n // 3 % 3 - 1) * 0.15,
        })
    data = pd.DataFrame(rows)
    expr = "datum.value == 0 ? 'Low' : datum.value == 1 ? 'Medium' : 'High'"
    scale = alt.Scale(domain=[-0.5, 2.5], nice=False)
    enc = dict(
        x=alt.X("x:Q", title="Effort", scale=scale, axis=alt.Axis(values=[0, 1, 2], labelExpr=expr, grid=False)),
        y=alt.Y("y:Q", title="Impact", scale=scale, axis=alt.Axis(values=[0, 1, 2], labelExpr=expr, grid=False)),
    )
    dots = alt.Chart(data).mark_circle(size=380, opacity=1, stroke=SURFACE, strokeWidth=2).encode(
        **enc, color=alt.condition("datum.Decision == 'Prioritized'", alt.value(ACCENT), alt.value(NEUTRAL)),
        tooltip=["Opportunity:N", "Decision:N", "Effort:N", "Impact:N", "Quality:Q"],
    )
    ids = alt.Chart(data).mark_text(color="#0b0f19", fontSize=10, fontWeight="bold").encode(**enc, text="Id:N")
    rules = pd.DataFrame({"at": [0.5, 1.5]})
    grid = alt.Chart(rules).mark_rule(color=GRID).encode(x="at:Q") + alt.Chart(rules).mark_rule(color=GRID).encode(y="at:Q")
    return _style((grid + dots + ids).properties(height=300, width="container"))


MATURITY_ORDER = ["emerging", "growing", "mature"]


def maturity_chart(technologies) -> alt.TopLevelMixin | None:
    """Each technology placed on its S-curve stage, labelled with whether the company already uses it."""
    if not technologies:
        return None
    data = pd.DataFrame([{
        "Technology": t.name[:48], "Stage": t.maturity.capitalize(), "x": MATURITY_ORDER.index(t.maturity),
        "In use": t.existing_adoption.replace("_", " "), "Using": t.existing_adoption in ("in_use", "partial"),
    } for t in technologies])
    expr = "datum.value == 0 ? 'Emerging' : datum.value == 1 ? 'Growing' : 'Mature'"
    base = alt.Chart(data).encode(
        x=alt.X("x:Q", title="Maturity", scale=alt.Scale(domain=[-0.3, 2.3]),
                axis=alt.Axis(values=[0, 1, 2], labelExpr=expr, grid=True)),
        y=alt.Y("Technology:N", title=None, sort=None, axis=alt.Axis(domain=False, ticks=False, labelColor=INK, labelLimit=260)),
        tooltip=["Technology:N", "Stage:N", alt.Tooltip("In use:N", title="Already in use?")],
    )
    dots = base.mark_point(size=160, filled=True, strokeWidth=2, stroke=ACCENT).encode(
        fill=alt.condition("datum.Using", alt.value(ACCENT), alt.value(SURFACE)))
    labels = base.mark_text(align="left", dx=12, color=MUTED, fontSize=11).encode(text="In use:N")
    return _style((dots + labels).properties(height=max(120, 34 * len(data)), width="container"))
