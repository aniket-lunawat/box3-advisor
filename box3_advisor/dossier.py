"""
Turns a ResearchBundle (+ optional user-supplied paywalled material, e.g.
Gartner/MIT Tech Review excerpts) into:
  1. A readable Markdown research dossier
  2. A ready-to-paste classification prompt that applies the Three-Box /
     Davenport framework to the gathered signals

Design choice (Level 1 of the project): this tool does NOT call an LLM
API itself. It automates the slow, tedious part (gathering signals from
scattered free sources) and hands you a clean, framework-aware prompt to
paste into Claude (or whatever LLM you have access to) for the actual
judgment call. Wiring in a live API call is "Level 2" of this project,
and costs money per run; this stays free to use.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .research import ResearchBundle

FRAMEWORK_PRIMER = """\
You are helping classify a technology, product, or company initiative using \
the Three-Box Solution (Govindarajan) and Davenport & Ronanki's AI adoption \
framework, as taught in NYU Tandon's Global Innovation course (MG_GY_7953).

Apply these rules strictly:

- Box 1 (manage the present): proven, business-as-usual, you have good data \
and should follow it. Allowed to be "a little" flexible in execution, not \
fully flexible.
- Box 2 (selectively abandon the past): actively retiring something that is \
obsolete, being cannibalized, or draining resources better spent elsewhere.
- Box 3 (create the future): unproven, little or no track record, you either \
don't have enough data yet or what you have isn't reliable — don't blindly \
follow it, vet it carefully. Requires FULL discipline (not flexibility) \
because the stakes of betting wrong are high. Full discipline runs through \
selection AND execution AND any later scale-up, not just the decision to \
start.

Important distinction: understanding a new technology is only the STARTING \
POINT for Box 3, not Box 3 itself. Something only counts as Box 3 if it is \
used to build a product, service, or business model that didn't exist \
before. Using a new technology to improve an EXISTING process is still Box 1 \
with better tools, not Box 3.

If this looks like a Box 3 candidate, also assess it against Davenport's \
adoption sequence:
  1. Understand the technology (what's the quick win it could unlock)
  2. Center of excellence (small, dedicated team/structure to run this)
  3. Portfolio + proof of concept + business case (will it make or save \
money? check with finance before committing)
  4. Scale up / implement (biggest risk here is change management, not \
the technology)
"""

OUTPUT_SPEC = """\
Give me:
1. **Box classification** (1, 2, or 3) with a one-line justification
2. **Weak signals found** — bullet list of what in the research below \
actually supports this classification (cite source type: web / SEC filing \
/ arXiv paper / supplied material)
3. **What's changing / getting outdated** — if applicable
4. **If Box 3: Davenport-sequence readiness** — which of the 4 steps above \
already has evidence in the research, which doesn't
5. **Cost framing** — not a dollar estimate, but Davenport's business-case \
question: will this make money, save money, both, or is that unclear from \
available evidence
6. **Confidence** — low/medium/high, based on how much real evidence vs. \
speculation went into this call
"""


def _signals_to_markdown(bundle: ResearchBundle) -> str:
    if not bundle.signals:
        return "_No signals gathered (see errors below)._\n"

    by_source: dict[str, list] = {}
    for s in bundle.signals:
        by_source.setdefault(s.source, []).append(s)

    labels = {
        "web": "Web / news search",
        "sec_edgar": "SEC EDGAR filings",
        "arxiv": "arXiv research papers",
        "document": "Documents the research agent read (excerpts)",
    }

    lines = []
    for source, items in by_source.items():
        lines.append(f"### {labels.get(source, source)}")
        for s in items:
            date_part = f" ({s.date})" if s.date else ""
            lines.append(f"- **{s.title}**{date_part} — {s.url}")
            if s.snippet:
                lines.append(f"  > {s.snippet.strip()}")
        lines.append("")
    return "\n".join(lines)


def build_dossier(bundle: ResearchBundle, supplied_material: str = "") -> str:
    """Readable Markdown report of everything gathered for this query."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts = [
        f"# Box 3 Advisor — Research Dossier: {bundle.query}",
        f"_Generated {ts}_",
        "",
        "## Signals gathered (free sources)",
        _signals_to_markdown(bundle),
    ]

    if supplied_material.strip():
        parts += [
            "## Supplied material (e.g. Gartner / MIT Tech Review excerpts)",
            supplied_material.strip(),
            "",
        ]

    if bundle.notes:
        parts += [
            "## Search coverage notes",
            *[f"- {n}" for n in bundle.notes],
            "",
        ]

    if bundle.errors:
        parts += [
            "## Fetch errors (re-run after addressing these, or supply the "
            "material manually)",
            *[f"- {e}" for e in bundle.errors],
            "",
        ]

    return "\n".join(parts)


def build_classification_prompt(
    bundle: ResearchBundle,
    supplied_material: str = "",
    include_primer: bool = True,
    context: str = "",
) -> str:
    """
    The full, ready-to-paste prompt: framework rules + gathered evidence +
    what output you want back. Paste this into Claude (or any capable LLM)
    to get the actual Box 1/2/3 judgment call. Automated callers send the
    framework as the system prompt, so they pass include_primer=False.
    """
    parts = [
        *([FRAMEWORK_PRIMER] if include_primer else []),
        f'\nSubject to classify: "{bundle.query}"\n',
        *([context, ""] if context else []),
        "## Research evidence gathered",
        _signals_to_markdown(bundle),
    ]

    if supplied_material.strip():
        parts += [
            "## Additional supplied material (e.g. Gartner / MIT Tech Review)",
            supplied_material.strip(),
            "",
        ]

    if bundle.notes:
        parts += [
            "## Search coverage notes",
            *[f"- {n}" for n in bundle.notes],
            "(Weigh the evidence with these limits in mind.)",
            "",
        ]

    if bundle.errors:
        parts += [
            "## Note: some free sources failed to return results",
            *[f"- {e}" for e in bundle.errors],
            "(Treat the evidence above as partial, not exhaustive.)",
            "",
        ]

    parts.append(OUTPUT_SPEC)
    return "\n".join(parts)
