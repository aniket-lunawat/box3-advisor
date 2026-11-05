# Box 3 Advisor — Level 3 Spec

Full automation: live API classification, a system-review step, a roadmap
generator, financial framing, and a dashboard to see all of it — instead of
the Level 1 "copy this prompt into Claude" workflow.

Build this in a session with real internet access (your local Claude Code),
not the cloud sandbox this spec was written in — that sandbox blocks the
exact network calls (SEC EDGAR, arXiv, web search, Anthropic API) this needs
to actually prove out.

## 0. Prerequisites

- An Anthropic API key (console.anthropic.com → API Keys). Costs are
  usage-based — a classification call with a few KB of research context
  costs a few cents, not dollars. Put it in a `.env` file (see
  `.env.example`), never commit it.
- `pip install -r requirements.txt` (adds `anthropic`, `streamlit`,
  `python-dotenv`, `pydantic` to the existing requirements).

## 1. Architecture

```
box3_advisor/
  research.py        [existing] free-source signal gathering
  dossier.py          [existing] Markdown dossier + prompt text builder
  llm_client.py        [NEW] wraps the Anthropic API call, enforces a
                        structured JSON response via tool-use / strict schema
  classify.py           [NEW] Step 1 — runs research.py + llm_client.py,
                        returns a Classification object (see schema below)
  system_review.py      [NEW] Step 2 — org questionnaire -> gap analysis +
                        business case, via llm_client.py
  roadmap.py            [NEW] Step 3 — Davenport-sequence roadmap generator,
                        takes Classification + SystemReview as input
  store.py              [NEW] local persistence (SQLite) — every run gets
                        saved so the dashboard has history
app.py                   [NEW] Streamlit dashboard — the "shows me
                        everything" surface
main.py                 [existing, keep] CLI stays as a thin wrapper for
                        people who don't want the dashboard
```

Streamlit, not a custom Flask+React app — it's the fastest path to a real
dashboard with a Python-only stack, no frontend build step, and it runs
locally with `streamlit run app.py`.

## 2. Data schema (the contract between every step)

Use `pydantic` models so the LLM's JSON output is validated, not just hoped
to be well-formed.

```python
# box3_advisor/schema.py

from pydantic import BaseModel
from typing import Literal

class ClassificationResult(BaseModel):
    subject: str
    box: Literal[1, 2, 3]
    justification: str              # one line
    weak_signals: list[str]         # each cites its source
    whats_changing: str | None
    davenport_readiness: dict[str, bool]  # {"understand_tech": True, "center_of_excellence": False, ...}
    business_case: Literal["make_money", "save_money", "both", "unclear"]
    confidence: Literal["low", "medium", "high"]

class SystemReviewResult(BaseModel):
    company_or_team: str
    current_state_summary: str
    management_model: str           # how decisions/ownership currently work
    gaps: list[str]
    recommended_change: str
    profit_potential: Literal["low", "medium", "high"]
    risk: Literal["low", "medium", "high"]
    success_likelihood: Literal["low", "medium", "high"]

class RoadmapPhase(BaseModel):
    phase: Literal["quick_win", "proof_of_concept", "business_case_checkin",
                    "change_management", "scale_up"]
    description: str
    owner_suggestion: str | None
    risk_notes: str | None

class Roadmap(BaseModel):
    subject: str
    phases: list[RoadmapPhase]
```

## 3. `llm_client.py`

- One function: `call_claude(system_prompt: str, user_content: str, response_model: type[BaseModel]) -> BaseModel`
- Uses Anthropic's tool-use feature (a single tool whose input schema is the
  pydantic model's JSON schema) to force structured output — don't parse
  free text, don't regex JSON out of a response.
- Reads `ANTHROPIC_API_KEY` from environment (via `python-dotenv`).
- Model choice: default to a fast/cheap model for this kind of structured
  extraction task (check `console.anthropic.com` for current model names —
  pick whatever their docs call the current small/fast tier at build time,
  it changes).
- Retries once on a schema-validation failure (re-prompt with the error).

## 4. `classify.py` (Step 1, now automated)

Replaces the "write a prompt, paste into Claude" flow from Level 1:

```python
def classify(query: str, supplied_material: str = "") -> ClassificationResult:
    bundle = research.gather(query)
    prompt_text = dossier.build_classification_prompt(bundle, supplied_material)
    return llm_client.call_claude(
        system_prompt=dossier.FRAMEWORK_PRIMER,
        user_content=prompt_text,
        response_model=ClassificationResult,
    )
```

Reuses all of Level 1's research/prompt-building logic — only the last step
(a human pasting into Claude) gets automated.

## 5. `system_review.py` (Step 2, new)

A guided questionnaire (collected via the dashboard form, not research) —
this is about an organization's internal state, nothing to scan the web for.

Questions to collect (map directly to what the user described wanting):
- What team/company is this about?
- How are they currently organized (teams, reporting lines)?
- What's the current management model (centralized? Davenport-style center
  of excellence? ad hoc?)
- What objectives/goals are they working toward?
- What problem are they currently facing? (free text)
- What change is being considered? (ties to the Step 1 classification output)

Feed the answers + the Step 1 `ClassificationResult` into Claude, get back a
`SystemReviewResult` — this is where "what needs to change, profit/risk,
likelihood of success" comes from.

## 6. `roadmap.py` (Step 3, new)

Takes `ClassificationResult` + `SystemReviewResult`, produces a `Roadmap`
following Davenport's exact sequence (quick win → proof of concept →
business case check-in with finance → change management → scale up) — each
phase description should be specific to the subject, not generic boilerplate.

## 7. `store.py`

SQLite (stdlib `sqlite3`, no extra dependency) with one table per result
type (classifications, system_reviews, roadmaps), keyed by a run ID and
timestamp, so the dashboard can show history and let you revisit old runs
instead of everything disappearing after one session.

## 8. `app.py` — the dashboard

Streamlit pages (use `st.sidebar` or `st.tabs`):

1. **New Analysis** — text input for the subject, optional file upload for
   supplied paywalled material, "Run Step 1" button → shows classification
   result as a formatted card (Box badge, signals list with source tags,
   confidence meter). If Box 3: "Run Step 2" button appears (org
   questionnaire form) → then "Run Step 3" (roadmap) once Step 2 is done.
2. **Roadmap view** — once generated, show phases as a horizontal
   timeline/stepper, each phase expandable for detail.
3. **History** — table of all past runs from `store.py`, click to reopen
   any previous Classification/SystemReview/Roadmap.
4. **About** — the Three-Box/Davenport framework primer, so anyone looking
   at the dashboard (e.g. for a VIP program demo) understands the rules
   it's applying.

Run with: `streamlit run app.py`

## 9. What stays manual / out of scope even at Level 3

- Gartner/MIT Tech Review still can't be fetched live — still a file upload
  into the "supplied material" field. No workaround for paywalled content.
- No real-money financial modeling (NPV, discounted cash flow) — the
  profit/risk/success fields stay qualitative (low/medium/high) unless this
  gets extended further on purpose.
- No multi-user/auth — this is a single-user local dashboard, not a
  deployed web service with logins.

## 10. Suggested build order (don't do this in one shot)

1. `schema.py` + `llm_client.py` — get one real, working, schema-validated
   API call working end to end first. Prove this before building anything
   on top of it.
2. `classify.py` — wire Step 1 to the live call, test against 2-3 subjects
   you already know the right answer to (pull from the midterm deck —
   e.g. "large quantitative models" should come back Box 3, "LLMs" should
   come back Box 1).
3. `store.py` — get persistence working with just Step 1 results.
4. `system_review.py` + `roadmap.py` — Steps 2 and 3.
5. `app.py` — the dashboard, last, once all three steps work from the CLI.
   A dashboard over broken logic is worse than no dashboard.
