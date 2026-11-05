# Box 3 Advisor

An AI-assisted tool that automates the work a company's innovation "center of excellence"
normally does by hand: scanning for weak signals, classifying existing initiatives into
Box 1 (manage the present) / Box 2 (selectively abandon) / Box 3 (create the future), and
building out a disciplined adoption plan using Davenport's framework.

Grounded in NYU Tandon MG_GY_7953 (Global Innovation, Prof. Michael Driscoll):
- Vijay Govindarajan's Three-Box Solution
- Amy Webb's weak-signal scanning (11 sources of disruption)
- Davenport & Ronanki's AI adoption sequence
- Gartner's Top Strategic Technology Trends methodology

## The idea, in one line

Give it a product, technology, or internal company initiative. It tells you which box
it's in, what's changing underneath it, what a disciplined plan to act on that looks
like, and what it would cost.

## Three steps (mirrors Davenport's sequence)

1. **Box 3 scan (weak signals)** — for a given product/technology: what's emerging
   around it, what's getting outdated, what has to change, and what a realistic Box 3
   version of it could look like. Sourced from scanning (patents, filings, job
   postings, research, news) plus whatever Gartner/MIT Tech Review material the user
   supplies directly (paywalled — not live-fetchable).

2. **System review (current state)** — how the organization is actually working today:
   teams, management model, objectives, and what's broken. Produces a gap analysis and
   a business case (profit potential, risk, likelihood of success) tied to a specific
   change.

3. **Prototyping / roadmap** — a disciplined, Davenport-style plan: quick win →
   proof of concept → business case / finance check-in → change management → scale up.
   Not a live financial model (yet) — a structured, qualitative roadmap document.

## Build levels

- **Level 1 (current target)** — a real, working CLI/app that takes a product or
  company as input, runs free-source research (web search, patents, SEC filings, job
  postings), and outputs a structured Box 1/2/3 classification + weak-signal report +
  qualitative roadmap. No paid API wiring required to run once; built and iterated on
  here with Claude Code.
- **Level 2** — wire in a live LLM call (Claude API, paid) so the tool can run
  unattended / be shared as a hosted app instead of run manually.
- **Level 3** — real financial modeling, structured interview templates for the system
  review step, ingestion of user-supplied Gartner/Bloomberg reports, generated
  business-case deck output.

## Status

**Level 1 built and working.** Python CLI. Run:

```bash
pip install -r requirements.txt
python main.py "large quantitative models enterprise forecasting"
```

This gathers free-source signals (web search, SEC EDGAR filings, arXiv papers),
writes a research dossier to `output/<slug>_dossier.md`, and writes a
ready-to-paste classification prompt to `output/<slug>_prompt.txt`. Paste that
prompt into Claude (free or Pro) to get the actual Box 1/2/3 call, weak
signals, Davenport-sequence readiness, and business-case framing.

**Design choice:** this tool does not call an LLM API itself (that's the paid,
automated "Level 2" version). It automates the tedious, free part — gathering
scattered signals — and leaves the judgment call to you + Claude manually.
Zero ongoing cost to run.

If you have NYU-library access to Gartner or MIT Technology Review, paste the
relevant excerpt into a text file and pass it with `--supplied path/to/file.txt`
— it gets folded into both the dossier and the prompt.

Tested in this sandbox with mocked data (outbound web access is blocked here
by the sandbox's network policy); the live `--supplied`-free path needs to be
run somewhere with normal internet access (your own machine) to confirm the
three live sources (web/SEC/arXiv) behave as expected end to end.

### Known gaps / next steps (Level 1)
- Patents (Google Patents / USPTO) and job-postings signals not wired up yet
- No real financial modeling — "cost" stays qualitative (Davenport's
  make-money/save-money framing), not a dollar estimate

## Level 3 — full automation + dashboard (in progress)

Scaffolded in `docs/LEVEL3_SPEC.md` — read that first. Full plan: live API
classification (no more manual copy-paste), a system-review step (Step 2 —
org diagnostic), a roadmap generator (Step 3 — Davenport-sequence plan),
local persistence, and a Streamlit dashboard showing all of it together.

**Build this in an environment with real internet access** (not this
project's original cloud-sandbox session — it couldn't reach the Anthropic
API, SEC EDGAR, arXiv, or web search to test any of it live).

New files, all stubs with TODOs and docstrings pointing at the spec:
- `box3_advisor/schema.py` — the data contracts (pydantic models), **done**
- `box3_advisor/llm_client.py` — wraps the Anthropic API call, **stub, build first**
- `box3_advisor/classify.py` — Step 1 automated, **stub, build second**
- `box3_advisor/system_review.py` — Step 2 (new), **stub**
- `box3_advisor/roadmap.py` — Step 3 (new), **stub**
- `box3_advisor/store.py` — SQLite persistence for dashboard history, **stub**
- `app.py` — Streamlit dashboard, **stub, build last**
- `.env.example` — copy to `.env`, add your Anthropic API key (get one at
  console.anthropic.com — usage-based, a few cents per run)

Build order is in `docs/LEVEL3_SPEC.md` section 10 — don't build the
dashboard before the underlying logic works from plain function calls.

## Open questions (carried over from planning discussion)

- What exactly gets classified — a technology, a company initiative, or both?
- What does "cost" mean in the output — dollar estimate, effort tier (low/med/high),
  or Davenport's make-money/save-money business-case framing?
- Who is this for — personal exploration, or does it need to be presentable (e.g. for
  NYU's VIP program)?
- Pilot subject for the first real test run — pick something already covered in class
  material (e.g. "should a company adopt LQMs") so the output can be sanity-checked
  against known-correct answers.
