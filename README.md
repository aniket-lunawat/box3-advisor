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

### How the sources behave

- **Phrase matching:** SEC and arXiv search for the query as an exact phrase, then
  fall back to shorter phrases of at least three words within it. arXiv then falls
  back to requiring all the words in any order. The dossier and prompt say when a
  fallback was used, and when a source found nothing. Short, specific queries work
  best: SEC has no all-words fallback, so a narrower phrase can be a weak match.
- **SEC EDGAR:** covers 10-K, 8-K and 10-Q filings from the last three years. Set
  `BOX3_CONTACT_EMAIL` to identify yourself, as the SEC asks of automated clients.
- **Certificates:** HTTPS is verified against the operating system's certificate
  store (via `truststore`), so it works on machines where antivirus or a proxy
  re-signs traffic.
- **Exit codes:** `0` all sources answered, `1` bad arguments or classification
  failed, `2` files were written but at least one source failed.
- **Web results vary** between runs, so two dossiers for one query won't match exactly.

### Known gaps / next steps (Level 1)
- Patents (Google Patents / USPTO) and job-postings signals not wired up yet
- SEC results show which filing matched, not the passage that matched, so read the
  filing before relying on it
- No real financial modeling — "cost" stays qualitative (Davenport's
  make-money/save-money framing), not a dollar estimate

## Discover: investigate any company or product from its name

The dashboard opens on **Discover**. Enter a name, such as "Merck", and press
**Generate AI Insights**. An autonomous agent:

1. identifies what the name refers to
2. plans its investigation and researches the business, industry, competitors,
   challenges and current technology use
3. checks whether the company already uses a technology before recommending it
4. scores opportunities (problem importance x capability x feasibility), and
   rejects weak ones
5. writes an intelligence report with implementation blueprints, and has every
   fact and interpretation checked against its sources

You can watch it work, explore the report, download it as Markdown or
PowerPoint with the agent's trace, and ask follow-up questions. Business context
is optional and never goes to search services. From the terminal, run:

```bash
python main.py --investigate "Merck"
```

The design, the audit and the verification status are in
[docs/INTELLIGENCE_AGENT.md](docs/INTELLIGENCE_AGENT.md). A real run's trace and
report are in [docs/live-runs/](docs/live-runs/). Live evaluation cases are in
`scripts/evaluate_investigation.py`.

## The Advisor: the app as an agent

The first page of the dashboard is the **Advisor**, an agent you talk to. Ask about a
technology, a product you have, or an idea. It plans its own steps, researches, uses the
Box 3 knowledge library, runs the analyses, has a checker verify its claims, and answers
four questions:

1. **Which box?** Govindarajan's Three-Box Solution.
2. **Is it worth it?** The value equation from the course article (Rogers &
   Sankaranarayanan, HBR 2026): Technology x Adoption x Strategic Alignment, with every
   change tied to a value driver and an income-statement line, and the five value traps.
3. **Is the timing right?** Weak signals and the S-curve, with research-trend counts from
   OpenAlex.
4. **What should change, and how?** Specific changes, each with an owner, first step,
   metric, baseline and sign-off, in Davenport's sequence. A change missing any of these is
   marked "not ready to start".

It pushes back when the framing is wrong: a Box 3 request that is really Box 1, a value
trap, or a use case every competitor can buy.

The full design is in [docs/AGENT_ARCHITECTURE.md](docs/AGENT_ARCHITECTURE.md). In short:

- **Agents:** the Advisor (Sonnet 5.5 by default) with 21 tools, a research sub-agent,
  a deep-dive writer and a checker (Sonnet), and a watcher (Haiku).
- **Your approval:** nothing about your data changes until you click. Business profiles,
  facts and watched subjects appear as confirm cards.
- **Citations:** every claim cites an evidence ID (W web, S SEC, A arXiv, O OpenAlex,
  L library summary, C course material, U your file, B your business profile). The checker
  compares each claim with the excerpt it cites, and flags value traps and wrong framing.
- **Limits:** 30 tool calls, 15 turns and a token budget per message, set by
  `BOX3_MESSAGE_TOKEN_BUDGET`. Each message shows what it used.
- **Privacy:** searches can't contain the business's name or phrases copied from its
  private profile fields.
- **Knowledge library:** built-in summaries in `knowledge/` (written by the tool, labelled
  as such) plus course material you add on the About page. Course files stay in
  `course_material/`, which git ignores.
- **Watch mode:** ask the Advisor to watch a subject, then press **Check my watchlist**
  (or run `python main.py --watch`) to see what's new, stronger or gone quiet.

Talk to it in the dashboard, or in the terminal with `python main.py --chat`.

### Checking the agent

```bash
python scripts/evaluate_agent.py
```

Eight real cases: both known answers, a Box 2 case, the pushback case, a value trap, a
copycat use case, a planted false claim for the checker, and a run where every search
fails. It spends API credit and uses a temporary database. It prints each final answer,
because whether advice is sensible still needs a person to read it.

## Level 3 — full automation + dashboard

**Status: built and working against the real Claude API on Haiku 5.5.** Your two course
answers came back right on every repeat run, with fixed and agent research. Beyond those,
the checks are rule-based scenarios rather than known answers, and Box 2 hasn't been
confirmed by any known case. Treat results as decision support and check the evidence.

### Two ways in

- **Start with a technology:** name it and get the Box 1/2/3 call. Box 3 results continue
  to the system review, roadmap and business case.
- **Start with your business:** save its details under **Businesses**, then assess an
  existing product or technology, a technology to adopt, or an aspirational idea. The call
  is judged for that business, the review runs in one click from the saved details, and
  everything collects on its three-box board and risk-against-profit map.

Reviews work for any box when a business is attached. Roadmaps stay Box 3 only, because
Davenport's sequence is about adopting something new.

Saved businesses stay on this computer. Their details go to Claude when you run an
analysis. The subject's name goes to search services, so describe secret ideas in general
terms. The research agent is blocked from putting the business's name in a search, unless
you included it in the subject yourself.

### Set up

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add your Anthropic API key (console.anthropic.com).
Usage is pay-as-you-go, and the same key works for every model.

### Verify, then use

```bash
python scripts/verify_live.py
```

This runs one real schema-validated call, the known-answer checks ("large quantitative
models" should be Box 3 and "LLMs for customer chatbots" Box 1), a save and read-back,
a system review and roadmap on fictional data, the research agent on the same known
answers, and the business flow. It stops at the first failure,
spends a small amount of credit, and uses a temporary database. Read the review and
roadmap it prints yourself: code can check their structure, not whether the advice is good.

```bash
streamlit run app.py
```

The dashboard has Advisor, Businesses, Analysis, History and About pages. Without a key it
still opens, with new analyses turned off. Analysis is the step-by-step way in.
For the command line, `python main.py "subject" --classify` runs Step 1 and saves it.

### Research agent

Research can run two ways, chosen with the toggle above **Run Step 1** (on by default)
or on the command line (`python main.py "subject" --agent`):

- **Agent:** Claude chooses what to search, tries new wording when results are thin, and
  opens documents, then decides when it has enough. Its steps are listed with the evidence.
- **Fixed:** the same search of web, SEC and arXiv every time. Faster, cheaper and repeatable.

Only the research is agentic. Both modes then use the same classification step, and
Steps 2 and 3 stay fixed. The agent is limited to 12 tool calls and 10 turns per run,
and it can only read: it can't change anything, and it can only open public addresses
that appeared in its own search results. Everything it reads is treated as untrusted.

To let it read SEC filings, set `BOX3_CONTACT_EMAIL` in `.env`. Without it, SEC refuses
those requests (searching filings still works). PDFs can't be read.

### Business case

The **Business case** view adds two things to any open run:

- **Financial model:** enter your own costs, benefits, timeline, discount rate and chance
  of success, and the numbers and charts update as you change them: NPV, payback, ROI,
  three scenarios, risk-adjusted NPV and the break-even benefit. This is plain arithmetic
  in `box3_advisor/finance.py`. Claude doesn't set or change these numbers, and they aren't
  a forecast. Press **Save these numbers** to keep them for History and the deck.
- **PowerPoint deck:** a download of everything finished so far. It repeats the stored
  results without another AI call, and long text flows onto extra slides.

Reports you supply (for example from Gartner or Bloomberg) can be PDF or text, in the
dashboard or with `--supplied`. Scanned or password-protected PDFs get a clear error, and
only the first 60,000 characters are used, with a warning if anything is cut.

### Choosing a model

The steps default to `claude-haiku-5-5`, the small, fast tier the spec asks for. To change
them, set `BOX3_MODEL` in `.env` (for example `claude-sonnet-5-5` or `claude-opus-5-5`).
The Advisor, the deep-dive writer and the checker default to `claude-sonnet-5-5`; change
them with `BOX3_AGENT_MODEL`.

### Tests

```bash
python -m unittest discover -s tests -t .
```

These need no key or network for Level 3: Claude's replies are simulated. They prove
how the code handles replies, not how good real replies are.

### Layout

- `box3_advisor/schema.py` — data contracts between steps (pydantic)
- `box3_advisor/business.py` — saved business profiles and the context they add
- `box3_advisor/charts.py` — the dashboard's charts (Altair)
- `box3_advisor/ui.py` — the dashboard's styles and components
- `box3_advisor/llm_client.py` — the Claude call, validation and retry
- `box3_advisor/agent.py` — the research agent's loop, tools and limits
- `box3_advisor/classify.py` — Step 1: research + classification
- `box3_advisor/system_review.py` — Step 2: organization questionnaire to gap analysis
- `box3_advisor/roadmap.py` — Step 3: Davenport-sequence plan
- `box3_advisor/documents.py` — reads supplied PDF and text files
- `box3_advisor/finance.py` — the financial model
- `box3_advisor/deck.py` — the PowerPoint deck
- `box3_advisor/store.py` — SQLite history, in `box3_advisor.db` unless `BOX3_DB_PATH` is set
- `box3_advisor/advisor.py` — the Advisor's loop, conversation and confirmations
- `box3_advisor/advisor_tools.py` — the Advisor's 21 tools
- `box3_advisor/control.py` — permission tiers, limits, spending cap, privacy check, fixed rules
- `box3_advisor/library.py` and `knowledge/` — the Box 3 knowledge library
- `box3_advisor/evidence.py` — evidence IDs and citation checks
- `box3_advisor/value.py` — the value equation and value traps
- `box3_advisor/deep_dive.py` and `box3_advisor/checker.py` — the deep-dive and its checker
- `box3_advisor/watch.py` — watch mode
- `box3_advisor/cards.py` — result cards for the chat and Analysis pages
- `app.py` — Streamlit dashboard
- `scripts/verify_live.py` — real-API checks of the step-by-step pipeline
- `scripts/evaluate_agent.py` — the Advisor's evaluation set

Out of scope: fetching paywalled sources (upload what you have access to instead), and
multi-user accounts.

## Open questions (carried over from planning discussion)

- What exactly gets classified — a technology, a company initiative, or both?
- What does "cost" mean in the output — dollar estimate, effort tier (low/med/high),
  or Davenport's make-money/save-money business-case framing?
- Who is this for — personal exploration, or does it need to be presentable (e.g. for
  NYU's VIP program)?
- Pilot subject for the first real test run — pick something already covered in class
  material (e.g. "should a company adopt LQMs") so the output can be sanity-checked
  against known-correct answers.
