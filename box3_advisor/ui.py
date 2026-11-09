"""
The dashboard's visual building blocks: styles and small HTML components.

Anything that came from Claude, the web or a user is escaped before it goes into
HTML, so untrusted text can't inject markup into the page.
"""

from __future__ import annotations

import html
import re

import streamlit as st

from .charts import BOX_COLORS, STATUS

BOXES = {
    1: ("Box 1", "Manage the present", "Proven and business as usual. Run it well."),
    2: ("Box 2", "Abandon the past", "Obsolete or draining. Retire it selectively."),
    3: ("Box 3", "Create the future", "New and unproven. Needs full discipline."),
}

CSS = """
<style>
/* Design tokens. Data colors (boxes, verdicts) appear only in charts and small labelled badges. */
:root {
  /* 90%: dark navy foundation and neutrals. 10%: one cyan ambient accent. */
  --paper:#0B0F19; --paper-2:#0F172A; --surface:#0F172A;
  --ink:#FFFFFF; --ink-2:#CBD5E1; --muted:#64748B; --line:#1E293B; --line-2:#334155;
  --accent:#00F2FE; --accent-ink:#0B0F19; --accent-wash:rgba(0,242,254,.08);
  --good:#0ca30c; --warn:#fab219; --serious:#ec835a; --critical:#e66767;
  --s1:4px; --s2:8px; --s3:12px; --s4:16px; --s5:24px; --s6:32px; --s7:48px;
  --r1:8px; --r2:14px; --shadow:0 10px 30px -15px rgba(0,0,0,.6);
  --glow:0 10px 30px -15px rgba(0,242,254,.15);
}
.ambient-glow-border { border-left: 3px solid var(--accent) !important; box-shadow: -10px 0 20px -5px rgba(0,242,254,.25); }
.ambient-glow-card { box-shadow: var(--glow); }
html, body, [data-testid="stApp"] { background: var(--paper); color: var(--ink); }
.block-container { padding-top: 3.2rem; max-width: 1120px; }
h1, h2, h3, h4 { color: var(--ink); letter-spacing: -0.015em; }
[data-testid="stMain"] h1 { font-size: 1.9rem; line-height: 1.2; font-weight: 700; }
[data-testid="stMain"] h2 { font-size: 1.35rem; font-weight: 650; }
[data-testid="stMain"] h3 { font-size: 1.1rem; font-weight: 650; }
p, li { line-height: 1.55; }
a { color: var(--accent); }
:focus-visible { outline: 2px solid var(--accent) !important; outline-offset: 2px; }

/* Sidebar: paper, not a colored panel. */
[data-testid="stSidebar"] { background: var(--paper-2); border-right: 1px solid var(--line); }
[data-testid="stSidebar"] * { color: var(--ink); }
[data-testid="stSidebar"] [role="radiogroup"] label { padding: .45rem .7rem; border-radius: var(--r1); width: 100%; transition: background .15s; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: rgba(21,23,28,.05); }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: var(--surface); box-shadow: inset 3px 0 0 var(--accent); font-weight: 600; }
[data-testid="stSidebar"] [role="radiogroup"] label > span + div > div:first-child:not([data-testid]) { display: none; }
.brand { font-size: 1.2rem; font-weight: 750; letter-spacing: -.01em; margin-bottom: 0; }
.brand .mark { color: var(--accent); }
.brand-sub { font-size: .8rem; color: var(--muted); margin-bottom: var(--s4); }

/* Buttons: ink outline by default, the accent only for the main action. */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {
  border-radius: var(--r1); border: 1px solid var(--line-2); background: var(--surface); color: var(--ink);
  transition: border-color .15s, background .15s; }
.stButton > button:hover, .stDownloadButton > button:hover { border-color: var(--ink-2); }
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"] {
  background: var(--accent); border-color: var(--accent); color: var(--accent-ink); font-weight: 650;
  box-shadow: 0 0 22px -6px rgba(0,242,254,.45); }
.stButton > button[kind="primary"]:hover { filter: brightness(1.08); }
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea {
  background: var(--paper-2) !important; border: 1px solid var(--line-2) !important; color: var(--ink) !important; }
[data-testid="stTextInput"] input:focus, [data-testid="stTextArea"] textarea:focus {
  border-color: var(--accent) !important; box-shadow: 0 0 0 1px var(--accent) !important; }
[data-testid="stExpander"] { border: 1px solid var(--line) !important; border-radius: var(--r2) !important; background: var(--surface); }
[data-testid="stTabs"] [aria-selected="true"] { color: var(--accent) !important; }
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background-color: var(--accent) !important; }
.discover { margin: 6vh 0 var(--s4); text-align: left; }
.discover .product { color: var(--accent); font-size: .78rem; font-weight: 750; letter-spacing: .14em; }
.discover .tagline { color: var(--muted); font-size: .9rem; margin-bottom: var(--s6); }
.discover h1 { font-size: 2.6rem !important; line-height: 1.1; margin: 0 0 var(--s3); }
.discover p { color: var(--ink-2); font-size: 1.06rem; }
.metric-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--s3); margin: var(--s3) 0 var(--s4); }
.status-pill { display: inline-flex; align-items: center; gap: 6px; font-size: .74rem; font-weight: 700; padding: 3px 10px;
  border-radius: 999px; border: 1px solid var(--line-2); color: var(--ink-2); }
.status-pill.ok { border-color: var(--accent); color: var(--accent); }
.claim-tag { font-size: .68rem; font-weight: 700; color: var(--muted); border: 1px solid var(--line-2); border-radius: 5px;
  padding: 0 6px; margin-left: 4px; white-space: nowrap; }
.claim-tag.flag { color: var(--critical); border-color: var(--critical); }
@media (max-width: 760px) { .metric-row { grid-template-columns: repeat(2, minmax(0, 1fr)); } .discover h1 { font-size: 2rem !important; } }

/* Surfaces */
.hero { padding: var(--s6) 0 var(--s4); margin-bottom: var(--s4); }
.hero h1 { font-size: 2.3rem !important; margin: 0 0 var(--s2); padding: 0; line-height: 1.12; }
.hero p { color: var(--ink-2); font-size: 1.08rem; margin: 0; max-width: 44rem; }
.eyebrow { color: var(--accent); font-size: .78rem; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; margin-bottom: var(--s2); }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r2); padding: var(--s4) var(--s5); height: 100%; box-shadow: var(--shadow); }
.card h4 { margin: 0 0 var(--s1); padding: 0; font-size: 1.02rem; }
.card p { margin: 0; color: var(--ink-2); font-size: .93rem; }
.card + .card { margin-top: var(--s3); }
.entry-icon { width: 40px; height: 40px; border-radius: 50%; background: var(--accent-wash); color: var(--accent);
  display: flex; align-items: center; justify-content: center; font-size: 1.15rem; margin-bottom: var(--s3); }
.tile { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r2); padding: var(--s3) var(--s4); height: 100%; }
.tile .label { color: var(--muted); font-size: .78rem; margin-bottom: 2px; }
.tile .value { font-size: 1.4rem; font-weight: 700; line-height: 1.2; color: var(--ink); }
.tile .hint { color: var(--muted); font-size: .76rem; margin-top: 2px; }
.section-label { color: var(--muted); font-size: .76rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; margin: var(--s4) 0 var(--s2); }
.empty { color: var(--muted); font-size: .86rem; }

/* Badges and chips: a dot or icon plus a text label, never color alone. */
.badge { display: inline-flex; align-items: center; gap: 6px; font-size: .74rem; font-weight: 650; padding: 2px 9px;
  border-radius: 999px; border: 1px solid var(--line-2); color: var(--ink-2); background: var(--surface); white-space: nowrap; }
.badge .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.badge.accent { border-color: var(--accent); color: var(--accent); }
.badge.dashed { border-style: dashed; }
.chip { display: inline-block; font-size: .72rem; font-weight: 700; padding: 1px 7px; border-radius: 6px;
  background: var(--paper-2); border: 1px solid var(--line); color: var(--ink-2); margin: 0 2px; text-decoration: none; }
a.chip:hover { border-color: var(--accent); color: var(--accent); }

/* Boxes */
.boxes { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--s3); margin-bottom: var(--s4); }
.box-card { border: 1px solid var(--line); border-radius: var(--r2); padding: var(--s3) var(--s4); background: var(--surface); opacity: .55; }
.box-card.on { opacity: 1; border-width: 2px; box-shadow: var(--shadow); }
.box-card .tag { display: inline-flex; gap: 6px; align-items: center; font-weight: 750; font-size: 1rem; }
.box-card .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
.box-card .name { font-weight: 600; font-size: .9rem; margin-top: 2px; }
.box-card .desc { color: var(--ink-2); font-size: .8rem; margin-top: 2px; }
.box-card .you { font-size: .7rem; font-weight: 700; color: var(--accent); letter-spacing: .04em; margin-top: var(--s2); }
.verdict { font-size: 1.08rem; line-height: 1.5; margin: var(--s1) 0 var(--s4); }

.meter { display: flex; gap: 4px; margin: 6px 0 2px; }
.meter span { height: 8px; flex: 1; border-radius: 4px; background: var(--paper-2); border: 1px solid var(--line); }
.meter span.on { background: var(--ink-2); border-color: var(--ink-2); }
.meter span.on.warn { background: var(--critical); border-color: var(--critical); }

.stepper { display: flex; align-items: flex-start; margin: var(--s2) 0 var(--s5); }
.step { flex: 1; text-align: center; position: relative; }
.step:not(:last-child)::after { content: ""; position: absolute; top: 14px; left: calc(50% + 18px); width: calc(100% - 36px); height: 2px; background: var(--line); }
.step.done:not(:last-child)::after { background: var(--accent); }
.step .num { width: 28px; height: 28px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
  font-weight: 700; font-size: .82rem; background: var(--paper-2); color: var(--ink-2); border: 1px solid var(--line); }
.step.done .num { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
.step.active .num { background: var(--surface); border: 2px solid var(--accent); color: var(--accent); }
.step .text { font-size: .78rem; color: var(--ink-2); margin-top: 6px; padding: 0 4px; }
.step.active .text, .step.done .text { color: var(--ink); font-weight: 600; }

.ready { display: flex; align-items: center; gap: 8px; padding: 4px 0; font-size: .9rem; }
.ready .mark { width: 20px; height: 20px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
  font-size: .7rem; flex: none; background: var(--paper-2); color: var(--ink-2); border: 1px solid var(--line); }
.ready .mark.yes { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
.signal { border-bottom: 1px solid var(--line); padding: var(--s2) 0; font-size: .9rem; }
.signal:last-child { border-bottom: 0; }
.source { display: inline-block; font-size: .68rem; font-weight: 700; padding: 1px 7px; border-radius: 999px;
  background: var(--paper-2); color: var(--ink-2); border: 1px solid var(--line); margin-right: 6px; }

.board-col { background: var(--paper-2); border: 1px solid var(--line); border-radius: var(--r2); padding: var(--s3); min-height: 120px; }
.board-col .head { font-weight: 700; font-size: .88rem; display: flex; align-items: center; gap: 6px; margin-bottom: var(--s2); }
.board-item { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r1); padding: 6px 10px; margin-bottom: 6px; font-size: .85rem; }
.board-item .kind { color: var(--muted); font-size: .7rem; }

/* Advisor chat */
[data-testid="stChatMessage"] { background: transparent; padding: var(--s2) 0; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: var(--paper-2); border-radius: var(--r2); padding: var(--s3) var(--s4); }
[data-testid="stChatInput"] { border-radius: var(--r2); }
.status-line { display: flex; align-items: center; gap: 8px; color: var(--ink-2); font-size: .88rem; }
.pulse { width: 8px; height: 8px; border-radius: 50%; background: var(--accent); animation: pulse 1.4s ease-in-out infinite; }
@keyframes pulse { 0%,100% { opacity: .35; transform: scale(.85); } 50% { opacity: 1; transform: scale(1); } }
@media (prefers-reduced-motion: reduce) { .pulse { animation: none; } }
.plan-row { display: flex; gap: 8px; align-items: baseline; font-size: .86rem; padding: 2px 0; color: var(--ink-2); }
.plan-row .m { width: 16px; flex: none; text-align: center; font-weight: 700; }
.plan-row.done { color: var(--ink); } .plan-row.done .m { color: var(--accent); }
.plan-row.doing { color: var(--ink); font-weight: 600; } .plan-row.doing .m { color: var(--accent); }
.plan-row.failed .m { color: var(--critical); }
.step-row { font-size: .82rem; color: var(--ink-2); padding: 2px 0; border-bottom: 1px dashed var(--line); }
.step-row:last-child { border-bottom: 0; }
.step-row .t { font-weight: 650; color: var(--ink); }
.step-row.bad .t { color: var(--critical); }
.change { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r2); padding: var(--s3) var(--s4); margin-bottom: var(--s3); }
.change .top { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 6px; }
.change h4 { margin: 0; font-size: 1rem; }
.change .grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px 16px; margin-top: var(--s2); font-size: .82rem; }
.change .grid .k { color: var(--muted); font-size: .7rem; text-transform: uppercase; letter-spacing: .04em; }
.usage { font-size: .76rem; color: var(--muted); }
.cap { height: 6px; border-radius: 3px; background: var(--paper); border: 1px solid var(--line); overflow: hidden; margin: 4px 0; }
.cap span { display: block; height: 100%; background: var(--accent); }

/* Pills for in-page radios */
[data-testid="stMain"] [role="radiogroup"] { gap: 6px; flex-wrap: wrap; }
[data-testid="stMain"] [role="radiogroup"] label { border: 1px solid var(--line-2); background: var(--surface); border-radius: 999px;
  padding: 4px 14px; margin: 0; cursor: pointer; transition: border-color .15s, background .15s; }
[data-testid="stMain"] [role="radiogroup"] label:hover { border-color: var(--ink-2); }
[data-testid="stMain"] [role="radiogroup"] label > span + div > div:first-child:not([data-testid]) { display: none; }
[data-testid="stMain"] [role="radiogroup"] label:has(input:checked) { background: var(--ink); border-color: var(--ink); }
[data-testid="stMain"] [role="radiogroup"] label:has(input:checked) * { color: var(--paper) !important; }
[data-testid="stMetricValue"] { font-size: 1.4rem; }

@media (max-width: 760px) {
  .block-container { padding-left: 16px; padding-right: 16px; padding-top: 2.4rem; }
  .boxes { grid-template-columns: 1fr; }
  .change .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .hero h1 { font-size: 1.8rem !important; }
}
</style>
"""


def e(text: object) -> str:
    return html.escape(str(text or ""))


def md(text: object) -> str:
    """
    Makes AI or web text safe for Markdown. Dollar amounts aren't rendered as math, and images
    are neutralized: an injected ![](https://evil/?data=...) would otherwise make the browser
    send data to another server just by showing the text. Links stay, as plain clickable links.
    """
    text = str(text or "").replace("$", "\\$")
    text = text.replace("![", "!\\[")  # Inline and reference images become plain text
    return re.sub(r"^(\s{0,3})\[([^\]]+)\]:", r"\1\\[\2]:", text, flags=re.M)  # Reference definitions too


def render(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def inject_css() -> None:
    render(CSS)


def hero(title: str, subtitle: str, eyebrow: str = "") -> None:
    top = f'<div class="eyebrow">{e(eyebrow)}</div>' if eyebrow else ""
    render(f'<div class="hero">{top}<h1>{e(title)}</h1><p>{e(subtitle)}</p></div>')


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


# --- Agent components ---------------------------------------------------------------

VERDICT_ICONS = {"supported": "✓", "partly_supported": "◐", "outdated": "⌛", "not_supported": "✗"}
PLAN_MARKS = {"done": "✓", "doing": "›", "failed": "✗", "skipped": "–", "todo": "○"}


def badge(label: str, dot: str | None = None, extra: str = "") -> str:
    dot_html = f'<span class="dot" style="background:{dot}"></span>' if dot else ""
    return f'<span class="badge {extra}">{dot_html}{e(label)}</span>'


def box_badge(box: int) -> str:
    return badge(f"Box {box}", BOX_COLORS[box])


def verdict_badge(verdict: str, label: str) -> str:
    return f'<span class="badge"><span style="color:{STATUS[verdict]}">{VERDICT_ICONS[verdict]}</span>{e(label)}</span>'


def fact_badge(status: str) -> str:
    """Confirmed facts get a solid outline, estimates a dashed one, so it isn't color alone."""
    return badge(status.capitalize(), extra="dashed" if status != "confirmed" else "")


def chips(ids: list[str], links: dict[str, str] | None = None) -> str:
    out = []
    for item_id in ids:
        url = (links or {}).get(item_id, "")
        if url.startswith(("http://", "https://")):
            out.append(f'<a class="chip" href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(item_id)}</a>')
        else:
            out.append(f'<span class="chip">{e(item_id)}</span>')
    return "".join(out)


def status_line(text: str) -> str:
    return f'<div class="status-line"><span class="pulse"></span>{e(text)}</div>'


def plan(steps: list[dict]) -> None:
    rows = "".join(
        f'<div class="plan-row {e(s.get("status", "todo"))}"><span class="m">{PLAN_MARKS.get(s.get("status"), "○")}</span>'
        f'<span>{e(s.get("step", ""))}</span></div>'
        for s in steps
    )
    render(rows)


def step_rows(steps: list[dict]) -> None:
    rows = "".join(
        f'<div class="step-row{"" if s.get("ok", True) else " bad"}"><span class="t">{e(s.get("tool", ""))}</span>'
        f'{" · " + e(s["target"][:90]) if s.get("target") else ""}'
        f'{" — " + e(s["outcome"][:140]) if s.get("outcome") else ""}</div>'
        for s in steps
    )
    render(rows)


def usage_meter(used: int, limit: int, label: str) -> None:
    share = min(1.0, used / limit) if limit else 0
    render(f'<div class="usage">{e(label)}</div><div class="cap"><span style="width:{share * 100:.0f}%"></span></div>')
