"""
The dashboard's visual building blocks: styles and small HTML components.

Anything that came from Claude, the web or a user is escaped before it goes into
HTML, so untrusted text can't inject markup into the page.
"""

from __future__ import annotations

import html
import re

import streamlit as st

from .charts import BOX_COLORS

BOXES = {
    1: ("Box 1", "Manage the present", "Proven and business as usual. Run it well."),
    2: ("Box 2", "Abandon the past", "Obsolete or draining. Retire it selectively."),
    3: ("Box 3", "Create the future", "New and unproven. Needs full discipline."),
}

CSS = """
<style>
:root { --pine:#0f4c4a; --pine-deep:#0a3534; --mint:#e3f1ec; --ink:#0b0b0b; --ink-2:#52514e;
        --muted:#6f6e68; --line:#e1e0d9; --surface:#ffffff; --amber:#eda100; }
.block-container { padding-top: 3.6rem; max-width: 1180px; }
h1, h2, h3 { letter-spacing: -0.01em; }
[data-testid="stSidebar"] { background: var(--pine-deep); }
[data-testid="stSidebar"] * { color: #f0f6f4; }
[data-testid="stSidebar"] [data-testid="stSelectbox"] input,
[data-testid="stSidebar"] [data-testid="stSelectbox"] button,
[data-testid="stSidebar"] [data-testid="stSelectbox"] svg { color: var(--ink) !important; -webkit-text-fill-color: var(--ink) !important; }
[data-testid="stSidebar"] [role="radiogroup"] label { padding: .5rem .7rem; border-radius: 10px; width: 100%; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: rgba(255,255,255,.08); }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: rgba(255,255,255,.16); }
[data-testid="stSidebar"] [role="radiogroup"] label > span + div > div:first-child:not([data-testid]) { display: none; }
.brand { font-size: 1.35rem; font-weight: 750; letter-spacing: -.01em; margin-bottom: .1rem; }
.brand-sub { font-size: .8rem; opacity: .75; margin-bottom: 1.2rem; }

.hero { background: var(--pine); color: #fff; border-radius: 20px; padding: 2.2rem 2.4rem; margin-bottom: 1.4rem; }
.hero h1 { color: #fff; font-size: 2.3rem; margin: 0 0 .4rem; padding: 0; line-height: 1.15; }
.hero p { color: #d5e8e2; font-size: 1.08rem; margin: 0; max-width: 46rem; }

.card { background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 1.2rem 1.3rem; height: 100%; }
.card h4 { margin: 0 0 .3rem; padding: 0; font-size: 1.1rem; }
.card p { margin: 0; color: var(--ink-2); font-size: .94rem; }
.entry-icon { width: 44px; height: 44px; border-radius: 50%; background: var(--mint); color: var(--pine);
              display: flex; align-items: center; justify-content: center; font-size: 1.3rem; margin-bottom: .7rem; }

.tile { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: .95rem 1.1rem; height: 100%; }
.tile .label { color: var(--muted); font-size: .8rem; margin-bottom: .2rem; }
.tile .value { font-size: 1.5rem; font-weight: 700; line-height: 1.2; }
.tile .hint { color: var(--muted); font-size: .78rem; margin-top: .25rem; }

.boxes { display: grid; grid-template-columns: repeat(3, 1fr); gap: .8rem; margin-bottom: 1rem; }
.box-card { border: 1px solid var(--line); border-radius: 16px; padding: 1rem 1.1rem; background: var(--surface); opacity: .5; }
.box-card.on { opacity: 1; border-width: 2px; box-shadow: 0 6px 20px rgba(15,76,74,.12); }
.box-card .tag { display: inline-flex; gap: .4rem; align-items: center; font-weight: 750; font-size: 1.05rem; }
.box-card .dot { width: 12px; height: 12px; border-radius: 50%; display: inline-block; }
.box-card .name { font-weight: 600; font-size: .92rem; margin-top: .25rem; }
.box-card .desc { color: var(--ink-2); font-size: .82rem; margin-top: .2rem; }
.box-card .you { font-size: .72rem; font-weight: 700; color: var(--pine); letter-spacing: .03em; margin-top: .45rem; }

.verdict { font-size: 1.14rem; line-height: 1.45; margin: .2rem 0 1rem; }

.meter { display: flex; gap: 4px; margin: .35rem 0 .2rem; }
.meter span { height: 9px; flex: 1; border-radius: 5px; background: #ecebe5; }
.meter span.on { background: var(--pine); }
.meter span.on.warn { background: #d03b3b; }

.stepper { display: flex; align-items: flex-start; margin: .4rem 0 1.2rem; }
.step { flex: 1; text-align: center; position: relative; }
.step:not(:last-child)::after { content: ""; position: absolute; top: 15px; left: calc(50% + 19px);
    width: calc(100% - 38px); height: 2px; background: var(--line); }
.step.done:not(:last-child)::after { background: var(--pine); }
.step .num { width: 32px; height: 32px; border-radius: 50%; display: inline-flex; align-items: center;
    justify-content: center; font-weight: 700; font-size: .88rem; background: #ecebe5; color: var(--ink-2); }
.step.done .num { background: var(--pine); color: #fff; }
.step.active .num { background: var(--amber); color: var(--ink); }
.step .text { font-size: .8rem; color: var(--ink-2); margin-top: .35rem; padding: 0 .2rem; }
.step.active .text, .step.done .text { color: var(--ink); font-weight: 600; }

.ready { display: flex; align-items: center; gap: .55rem; padding: .3rem 0; font-size: .92rem; }
.ready .mark { width: 22px; height: 22px; border-radius: 50%; display: inline-flex; align-items: center;
    justify-content: center; font-size: .75rem; flex: none; background: #ecebe5; color: var(--ink-2); }
.ready .mark.yes { background: var(--pine); color: #fff; }

.signal { border-bottom: 1px solid var(--line); padding: .55rem 0; font-size: .92rem; }
.signal:last-child { border-bottom: 0; }
.source { display: inline-block; font-size: .7rem; font-weight: 700; padding: .08rem .45rem; border-radius: 999px;
    background: var(--mint); color: var(--pine); margin-right: .4rem; }

.board-col { background: #f1f2ef; border-radius: 14px; padding: .8rem; min-height: 130px; }
.board-col .head { font-weight: 700; font-size: .9rem; display: flex; align-items: center; gap: .4rem; margin-bottom: .5rem; }
.board-item { background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: .5rem .65rem; margin-bottom: .4rem; font-size: .86rem; }
.board-item .kind { color: var(--muted); font-size: .72rem; }
.empty { color: var(--muted); font-size: .84rem; }

[data-testid="stMetricValue"] { font-size: 1.5rem; }
[data-testid="stMain"] [role="radiogroup"] { gap: .35rem; flex-wrap: wrap; }
[data-testid="stMain"] [role="radiogroup"] label { border: 1px solid var(--line); background: var(--surface);
    border-radius: 999px; padding: .32rem .95rem; margin: 0; cursor: pointer; transition: background .15s; }
[data-testid="stMain"] [role="radiogroup"] label:hover { background: var(--mint); }
[data-testid="stMain"] [role="radiogroup"] label > span + div > div:first-child:not([data-testid]) { display: none; }
[data-testid="stMain"] [role="radiogroup"] label:has(input:checked) { background: var(--pine); border-color: var(--pine); }
[data-testid="stMain"] [role="radiogroup"] label:has(input:checked) * { color: #fff !important; }
[data-testid="stMain"] h1 { font-size: 2rem; line-height: 1.2; }
</style>
"""


def e(text: object) -> str:
    return html.escape(str(text or ""))


def md(text: object) -> str:
    """Stops dollar amounts in AI or web text being rendered as math in Markdown."""
    return str(text or "").replace("$", "\\$")


def render(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def inject_css() -> None:
    render(CSS)


def hero(title: str, subtitle: str) -> None:
    render(f'<div class="hero"><h1>{e(title)}</h1><p>{e(subtitle)}</p></div>')


def tile(label: str, value: str, hint: str = "") -> None:
    hint_html = f'<div class="hint">{e(hint)}</div>' if hint else ""
    render(f'<div class="tile"><div class="label">{e(label)}</div><div class="value">{e(value)}</div>{hint_html}</div>')


def level_tile(label: str, level: str, bad_when_high: bool = False) -> None:
    """A low/medium/high rating, shown in words and as a three-part meter."""
    filled = {"low": 1, "medium": 2, "high": 3}[level]
    warn = " warn" if bad_when_high else ""
    bars = "".join(f'<span class="{"on" + warn if i < filled else ""}"></span>' for i in range(3))
    render(
        f'<div class="tile"><div class="label">{e(label)}</div>'
        f'<div class="value">{e(level.capitalize())}</div><div class="meter">{bars}</div></div>'
    )


def box_cards(active: int) -> None:
    cards = ""
    for number, (tag, name, description) in BOXES.items():
        on = number == active
        style = f' style="border-color:{BOX_COLORS[number]}"' if on else ""
        you = '<div class="you">THIS SUBJECT</div>' if on else ""
        cards += (
            f'<div class="box-card{" on" if on else ""}"{style}>'
            f'<div class="tag"><span class="dot" style="background:{BOX_COLORS[number]}"></span>{tag}</div>'
            f'<div class="name">{e(name)}</div><div class="desc">{e(description)}</div>{you}</div>'
        )
    render(f'<div class="boxes">{cards}</div>')


def stepper(labels: list[str], done: int, active: int | None = None) -> None:
    """A horizontal progress line. `done` steps are complete."""
    steps = ""
    for i, label in enumerate(labels):
        state = "done" if i < done else ("active" if i == active else "")
        number = "&#10003;" if i < done else str(i + 1)
        steps += f'<div class="step {state}"><div class="num">{number}</div><div class="text">{e(label)}</div></div>'
    render(f'<div class="stepper">{steps}</div>')


def readiness(items: list[tuple[str, bool]]) -> None:
    rows = ""
    for label, found in items:
        mark = '<span class="mark yes">&#10003;</span>' if found else '<span class="mark">&ndash;</span>'
        status = "Evidence found" if found else "No evidence yet"
        rows += f'<div class="ready" title="{status}">{mark}<span>{e(label)}</span></div>'
    render(rows)


def signal_row(signal: str) -> None:
    match = re.match(r"\s*\(([^)]{1,20})\)\s*(.*)", signal, flags=re.S)
    source, text = (match.group(1), match.group(2)) if match else ("note", signal)
    render(f'<div class="signal"><span class="source">{e(source)}</span>{e(text)}</div>')


def headline(text: str, limit: int = 90) -> tuple[str, str]:
    """Splits text into a short headline and the rest, so people can skim."""
    text = " ".join((text or "").split())
    match = re.match(r"(.{8,%d}?)(?::|\.|;)\s+(.+)" % limit, text)
    if match:
        return match.group(1), match.group(2)
    if len(text) <= limit:
        return text, ""
    cut = text[:limit].rsplit(" ", 1)[0]
    return f"{cut}...", text


def board(columns: dict[int, list[dict]], kind_labels: dict[str, str]) -> None:
    """The business's initiatives, sorted into the three boxes."""
    cols = st.columns(3)
    for number, column in zip((1, 2, 3), cols):
        items = "".join(
            f'<div class="board-item">{e(run["subject"])}'
            f'<div class="kind">{e(kind_labels.get(run["subject_kind"], ""))}</div></div>'
            for run in columns[number]
        ) or '<div class="empty">Nothing here yet</div>'
        tag, name, _ = BOXES[number]
        with column:
            render(
                f'<div class="board-col"><div class="head"><span class="box-dot" style="width:10px;height:10px;'
                f'border-radius:50%;display:inline-block;background:{BOX_COLORS[number]}"></span>'
                f'{tag}: {e(name)}</div>{items}</div>'
            )
