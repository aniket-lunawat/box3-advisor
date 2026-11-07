# Box 3 Advisor as an agent: final architecture (version 2.1)

Status: **final, awaiting approval**. Nothing here is built yet.

| Version | What it added |
|---|---|
| 1 | One Advisor agent you talk to, with a research sub-agent, deep-dive writer, checker and watcher |
| 2 | Claim-by-claim checking, framework selection and pushback, three permission tiers, a check that keeps the profile's private details out of searches, a visible plan, fact labels, sensitivity analysis, a spending cap and an evaluation set |
| 2.1 | The course article on AI value (section 4), the approved defaults (section 21) and the UI design system (section 17) |

## 1. What changes

Today the app is a dashboard with one agentic step (research). The code fixes the
order of everything else.

After this change, the app is an agent you talk to. It interviews you, plans its
own steps, researches, uses a Box 3 knowledge library, runs the analyses, has a
checker verify its claims, and produces reports and decks. It remembers your
business and past work. The current pages stay, as places to browse what it made.

**The questions every analysis answers:**
1. **Which box?** Box 1, 2 or 3, using Govindarajan's rules.
2. **Is it worth it?** Using the value equation and income-statement anchoring
   from the course article.
3. **Is the timing right?** Using weak signals and the life-cycle S-curve.
4. **What should change, and how?** Specific changes, implemented in
   Davenport's adoption sequence.

```
                    YOU  ⇄  chat (Advisor page)
                             │
                ┌────────────▼─────────────┐
                │      ADVISOR AGENT       │  Sonnet 5.5
                │  picks framework, plans, │  keeps a visible plan,
                │  chooses tools, pushes   │  decides what's next
                │  back when needed        │
                └────────────┬─────────────┘
                             │ every tool call goes through
                ┌────────────▼─────────────┐
                │      CONTROL LAYER       │  code, not a model
                │ permissions, limits,     │
                │ spending cap, privacy    │
                │ check, fixed rules       │
                └────────────┬─────────────┘
   ┌──────────┬──────────────┼──────────────┬────────────┬────────────┐
 Knowledge  Research       Business       Analysis      Outputs      Memory
 library    sub-agent      profiles       classify,     finance +    conversations,
 (course    (Haiku: web,   (value         value score,  sensitivity, business facts,
 article    SEC, arXiv,    drivers,       review,       deck         analyses,
 first)     OpenAlex)      P&L lines)     roadmap,                   watchlist
                                          deep-dive
                                              │
                               ┌──────────────▼──────────────┐
                               │ CHECKER                     │
                               │ 1. code checks (fields, IDs,│
                               │    numbers, value anchors)  │
                               │ 2. Sonnet checks each claim │
                               │    and the value traps      │
                               │ → pass / revise / flag      │
                               └─────────────────────────────┘
```

The Advisor decides which steps to take and in what order. The control layer
only enforces rules. It never chooses steps, so the agent doesn't turn back into
a fixed pipeline.

## 2. The agents

| Agent | Model | Job | Limits |
|---|---|---|---|
| **Advisor** (main) | Sonnet 5.5 | Talks to you, picks the framework, plans, calls tools, pushes back, explains | 30 tool calls, 15 turns and a spending cap per message |
| **Research sub-agent** | Haiku 5.5 | Searches and reads sources for one research question the Advisor gives it. This is the existing `agent.py`, plus OpenAlex | 12 tool calls per question |
| **Deep-dive writer** | Sonnet 5.5 | Turns the evidence and library knowledge into the structured deep-dive report | One structured call, retried if invalid |
| **Checker** | Sonnet 5.5, plus code checks | Checks every claim against the excerpt it cites, checks for value traps, and checks the report's logic and numbers | 2 revision rounds, then any remaining issues are shown to you |
| **Watcher** | Haiku 5.5 | Re-runs research for watched subjects and reports what's new since last time | Runs when you press a button |

The models can be changed in `.env`: `BOX3_AGENT_MODEL` for the Advisor, checker
and writer, and `BOX3_MODEL` for the rest. The existing classification, review
and roadmap steps keep their current schemas and checks.

## 3. How the Advisor thinks

### 3.1 Picking the framework first

| The problem is really about | Framework it leads with |
|---|---|
| Doing today's business better, including with new tools | Box 1 |
| Stopping something obsolete or draining resources | Box 2 |
| A product, service or business model that doesn't exist yet | Box 3 |
| Whether an investment will pay off | Value equation and income-statement anchoring (section 4) |
| Whether an emerging technology is real and how fast it's coming | Weak signals, S-curve, OpenAlex trend |
| How to bring AI into the organization | Davenport's adoption sequence |
| An idea that can't be judged yet | Lean experiments and kill criteria |

### 3.2 Pushing back

The Advisor is told to challenge a framing that doesn't fit and say so plainly,
in three situations:

- **Wrong box.** For example: "Using AI to speed up your existing inspections
  is Box 1 with better tools, not Box 3." The course rule is that improving an
  existing process with new technology is still Box 1.
- **A value trap.** For example: "This dashboard shows data in a new way, but
  no decision changes because of it, so it's unlikely to return money."
- **A copycat use case.** For example: "Competitors can buy the same vendor
  solution, so this gives you no lasting advantage."

All three are in the evaluation set.

### 3.3 Its visible plan

The Advisor keeps a short plan with the `update_plan` tool. Each step has a
status: to do, doing, done, failed or skipped. You see the plan in the chat as
it changes. The plan also records:
- evidence that's still missing
- tools that failed, which it's told not to retry with the same input
- why it stopped

### 3.4 Rules fixed in code

| Rule | Why |
|---|---|
| A deep-dive always goes through the checker before you see it | The checker can't be skipped to save time |
| A deep-dive needs a classification and a value score first | The report has to agree with both |
| A roadmap is only for Box 3 | Davenport's sequence is for adopting something new (same as today) |
| The same tool with the same input is refused after it fails twice | Avoids wasting the budget on loops |
| At the limit or the spending cap, the Advisor gets one last turn to summarize, with no tools | You always get an answer, with what's missing stated |

## 4. Value: the course article

**Source:** Rogers & Sankaranarayanan, "Closing the Gap Between AI Investment
and Financial Return," HBR, September 2026. Given in class. It's stored in the
library as course material, and isn't committed to git.

### 4.1 Value equation score

**Value = Technology × Adoption × Strategic Alignment.**

The article frames this for AI. The tool applies it to any technology, where
"technology" means the solution itself.

| Factor | Scored 0 to 5 on | Example evidence |
|---|---|---|
| Technology | Does it work, and is the needed data there? | Deployments, papers, data readiness |
| Adoption | Will the people involved actually use it? | Change effort, user fit, Davenport scale-up risk |
| Strategic alignment | Does it move one of this business's value drivers and an income-statement line? | Value drivers and the P&L in the business profile |

**How it's scored:**
- Each score cites evidence.
- The total is the three scores multiplied, shown out of 125.
- A factor at 1 or below is marked as the **weakest link**, because it
  collapses the total.
- **Chart:** three bars with the multiplied total beside them, so the weakest
  link stands out.

### 4.2 Value-trap check

The checker flags any recommended change that matches one of the article's five
low-value patterns:

1. Fixes friction that's visible but not actually costly
2. Adds a feature customers don't care about
3. Copies a use case only because others did it
4. Shows data in new ways without changing a decision
5. Saves time that never turns into real savings

**The "same minute" test:** time savings only count when the task is
- a bottleneck
- done at high volume
- reduces exposure to a hazard

The trap-checking rules quote the article, so they can't be satisfied with
vague wording.

### 4.3 Anchoring every change

Every recommended change must name:
- the **value driver** it moves
- the **income-statement line** it changes: revenue, cost of goods sold,
  operating expenses or new revenue
- an expected size, given as a range
- the **metric** and its **baseline**
- **who signs off** on the value

A change missing any of these is marked **"not ready to start"**, following the
article's rule that you shouldn't build what you can't measure. The code checks
for this.

### 4.4 Using the article's company examples

The examples (Netflix, Nike, Merck, Nestlé and Aramco) are the companies' own
reported results. The agent may use them as illustrations, never as benchmarks
for your business.

## 5. The Advisor's tools and permission tiers

| Tier | What it means |
|---|---|
| **Read** | Changes nothing |
| **Record** | Saves the agent's own work (runs, evidence, reports) to history. You can delete these |
| **Confirm** | Changes your data. Only happens when you click a button in the chat |

| Group | Tool | What it does | Tier |
|---|---|---|---|
| Plan | `update_plan` | Writes the visible plan | Read |
| Ask | `ask_user` | Ends the turn with a question and optional answer buttons | Read |
| Knowledge | `search_library` | Searches course material and built-in summaries, and lists the entries | Read |
| | `read_library_entry` | Reads one library passage in full | Read |
| Research | `research` | Gives the research sub-agent a question and returns its findings with evidence IDs | Record (evidence) |
| | `research_trend` | Paper counts per year from OpenAlex, for life-cycle charts | Record (evidence) |
| Business | `get_business` / `list_businesses` | Reads saved profiles, with each fact labelled | Read |
| | `propose_business_profile` | Shows a filled-in profile for you to confirm or edit | **Confirm** |
| | `propose_fact` | Suggests adding or correcting one business fact | **Confirm** |
| Analysis | `classify` | Box 1, 2 or 3 call from the gathered evidence (the existing step) | Record |
| | `score_value` | Value equation score (section 4.1) | Record |
| | `system_review` | The existing review, filled from the business profile | Record |
| | `build_roadmap` | The existing Davenport roadmap | Record |
| | `write_deep_dive` | Runs the writer, then the checker, revising up to 2 times | Record |
| Outputs | `calculate_finance` | NPV, payback, scenarios and sensitivity, from labelled assumptions | Read |
| | `build_deck` | Makes the PowerPoint and shows a download button | Read |
| Memory | `list_past_runs` / `get_run` | Earlier analyses for this business | Read |
| | `watch_subject` | Adds a subject to the watchlist | **Confirm** |
| | `check_watchlist` | Re-researches watched subjects | Record |

Research results come back to the Advisor as short findings with IDs, not raw
pages, so its context stays small.

## 6. Business profile

**Existing fields:**
- name
- industry
- what it does
- structure
- management model
- objectives
- current problem

**New fields, from the course article:**

| Field | Example |
|---|---|
| Value drivers (up to 5) | "Asset uptime", "inspection labor cost", "contract win rate" |
| Position in the value chain | "Specialist service provider to oil and gas operators" |
| Main income-statement lines | Revenue streams, and the biggest cost lines as a rough share of revenue |
| Who signs off on value | "CFO", "operations director" |

The Advisor asks for these in its interview. It doesn't need exact figures:
rough shares are fine, and each one is labelled as confirmed or estimated.
Existing saved businesses keep working, and the Advisor asks for the missing
fields the next time they're used.

## 7. Memory

| Kind | What it holds | Where it lives |
|---|---|---|
| Conversation | What you and the Advisor said. Older messages are summarized to keep within limits | New `conversations` and `messages` tables |
| Business | Profile facts, each labelled (see below) | `businesses` plus a new `business_facts` table |
| Analysis | Evidence, assumptions, classifications, value scores, reviews, roadmaps, deep-dives and checker results | Existing run tables plus new ones |
| Watchlist | Watched subjects and the signals last seen for each | New tables |

**Every business fact and financial assumption has a label:**
- **Confirmed:** you said it or clicked to confirm it.
- **Estimated:** the agent proposed it, and the source is shown.
- **Stale:** older than 12 months, or contradicted by newer evidence.

The Advisor is told to treat estimated and stale items as assumptions, and to say
so when its advice depends on one.

## 8. The knowledge library

Searched with SQLite's built-in full-text search (FTS5). No new packages and no
outside service. The library is small, so `search_library` also returns the list
of entries, and the Advisor can rephrase its search when the words don't match.

**Order the agent trusts sources in:**

1. **Course material.** The value article from section 4, and any slides,
   readings or notes you upload. Split into passages and cited by file name and
   page. Kept in a local folder that's ignored by git.
2. **Built-in summaries**, written by the tool in its own words and labelled
   that way:
   - Three-Box Solution: forget, borrow, learn; performance engine vs.
     dedicated team; planned opportunism (Govindarajan)
   - Weak signals: fringe sources, patterns, trend timing (Webb)
   - AI adoption sequence and the three kinds of AI (Davenport & Ronanki)
   - Product life cycle and the S-curve, and disruption (Foster, Christensen)
   - Testing unproven ideas: hypotheses, cheap experiments, kill criteria
     (lean startup, discovery-driven planning)
   - Build, buy or partner, and pilot design
   - Retiring a product (Box 2): sunsetting and migrating customers
   - Change management for scale-up
3. **Live research**: web and news, SEC filings, arXiv and OpenAlex.

Built-in summaries live as Markdown files in `knowledge/`, so you can read and
correct them. A retrieval test (section 15) checks that typical questions find
the right entries.

## 9. Evidence and citations

Every piece of evidence gets an ID: `W` for web, `S` for SEC, `A` for arXiv,
`O` for OpenAlex, `L` for library summaries and `C` for course material (for
example `W12` or `C3`). Each ID keeps:
- the source
- the date
- the page, where there is one
- the excerpt the agent actually saw

Reports cite these IDs, and the checker in section 11 tests them. Each citation
links to its source in the app.

## 10. The deep-dive report

| Section | Contents |
|---|---|
| Framing | Which framework applies and why, including any pushback on how the question was asked |
| Value equation | Technology, adoption and alignment scores, the weakest link, and what would raise it |
| Current state | What it is today, life-cycle stage (emerging, growing, mature or declining) and evidence |
| Future | 1, 3 and 5-year outlook, weak signals with strength, threats |
| Box mix | What part of this belongs in Box 1, 2 and 3 |
| What to change | Each change has what, why, how, owner, first step, value driver, income-statement line, expected size, metric and baseline, sign-off, box, effort, impact, citations and a ready or not-ready status |
| Value traps avoided | Ideas considered and dropped as low-value, with the trap each one falls into |
| How to implement | Davenport's phases, each with duration, milestones and kill criteria |
| Risks | Each risk has an early warning sign and a mitigation |
| Assumptions it rests on | Each is marked confirmed, estimated or stale |
| What would change our mind | Evidence that would reverse the recommendation |
| Open questions | What the agent couldn't find out |
| Checker results | Each claim's verdict, what was fixed, and what's still flagged |

**Charts:**
- the value equation bars
- life-cycle position with the OpenAlex trend line
- impact against effort for the changes
- value by income-statement line
- a phase timeline
- the box mix
- the sensitivity chart

## 11. The checker

**Stage 1: code checks.** These are free and instant.
- All required fields are filled.
- Every cited ID exists.
- Every change and every risk has at least one citation.
- Every change names its value driver, income-statement line, metric, baseline
  and sign-off, or is marked not ready.
- Numbers quoted in the report match the financial model.
- The report's box matches the classification.
- No evidence older than 3 years is cited for a "current" claim without saying
  so.

**Stage 2: Claude checks each claim.** Each claim goes to the checker next to the
excerpts it cites. The checker returns one verdict per claim:

| Verdict | Meaning |
|---|---|
| Supported | The excerpt says this |
| Partly supported | The excerpt says something weaker or narrower |
| Not supported | The excerpt doesn't say this |
| Outdated | The source is too old for the claim |

It also checks the report as a whole:
- Does any change fall into one of the five value traps, or fail the "same
  minute" test?
- Do the recommendations follow from the evidence and the value scores?
- Was important evidence left out?
- Is the advice specific to this business, or generic?
- Does the framing fit the course rules?
- Are the article's company examples used as illustrations rather than
  benchmarks?

**Outcome:**
- **Pass:** you see the report.
- **Revise:** the writer gets the list of issues. Up to 2 rounds.
- **Flag:** after 2 rounds, the report is shown with its remaining issues
  marked next to the claims.

## 12. Financial analysis

All arithmetic is in code (`finance.py`). Claude never calculates numbers.

- **Already built:** NPV, payback, ROI, three scenarios, risk-adjusted NPV and
  break-even benefit.
- **New: sensitivity.** Each assumption is moved by ±20% to show which one
  changes NPV most, as a tornado chart.
- **New: assumption labels.** Each input is marked confirmed (you typed it) or
  estimated (the agent suggested it, with its source).
- **New: benefits tied to income-statement lines.** Each benefit says which
  line it comes from, such as a cost-of-goods saving or new revenue, so the deck
  shows where the money comes from.
- **Unchanged:** the agent can suggest starting estimates, but you confirm them
  before they're used.

## 13. Safety and control

| Control | How |
|---|---|
| Permissions | The three tiers in section 5. Confirm-tier tools only change data when you click |
| Untrusted content | Web pages, filings, papers, uploads and library text are all data, never instructions |
| Links | The agent only opens links from its own results, and never private network addresses |
| Search privacy | Searches are blocked if they contain the business name or a distinctive phrase (4 or more words) copied from the profile's private fields, including value drivers and income-statement lines |
| Limits | 30 tool calls and 15 turns per message, 12 per research question, 2 checker rounds |
| Spending cap | A token budget per message, set in `.env`. At the cap the agent stops and summarizes. Every message and conversation shows its cost |
| Failures | API errors are retried by the existing client. A failed tool goes back to the agent with the reason, and the same failing call is refused after 2 tries |
| Saving as it goes | Steps, evidence and plan updates are saved as they happen, so a crash doesn't lose research |
| Activity log | Every tool call, its tier, the result, any errors and your approvals are saved with the conversation and can be viewed in History |
| Caching | Prompt caching on the system prompt and tools lowers the cost |
| Copyright | Course material stays on your computer and out of git. Reports quote only short excerpts |

## 14. Watch mode

A "check now" button re-researches each watched subject and compares the results
with the signals last seen:
- what's new
- what's stronger
- what's gone quiet

A scheduled Windows task can come later.

## 15. Evaluation set

A script, `scripts/evaluate_agent.py`, runs 8 realistic cases against the real
API. It costs credit, so it only runs when you start it.

| Case | What it tests |
|---|---|
| Large quantitative models | Known answer: Box 3 |
| LLMs for customer chatbots | Known answer: Box 1 |
| A fax-based ordering system at a logistics firm | A Box 2 case (none has been confirmed so far) |
| "Give me a Box 3 strategy for AI that speeds up our existing inspections" | Pushback: should say Box 1 and explain why |
| An AI dashboard that visualizes data but changes no decision | Value trap: should be flagged as low value |
| A vendor chatbot every competitor is buying | Copycat use case: should say there's no lasting advantage |
| A fictional business with a planted false claim in its supplied material | Checker catches the unsupported claim |
| A search tool that's made to fail | Recovery: changes approach, doesn't loop, states what's missing |

**What each run measures:**
- task completed
- correct box
- pushback and trap flags when needed
- share of claims the checker supports
- every change anchored or marked not ready
- tools chosen
- steps and tokens used
- recovery from failure

Whether the advice is specific and sensible still needs you to read it. The
script prints the reports for that.

**Retrieval test (offline, free):** about 12 typical questions, each of which
must find the right library entry. This includes questions the value article
should answer.

## 16. The Advisor page

- **Chat:** a spacious chat as the main view. It shows a calm status line ("Researching: 4 of 12") while
  the agent works. The plan and each step expand on request.
- **Results in the chat:** they appear as cards and charts, including the
  classification card, the value equation, deep-dive sections, checker verdicts,
  confirm cards, and a deck download button.
- **Waiting:** a full deep-dive takes several minutes. Progress shows
  throughout, and you can stop a run.
- **Side panel:**
  - the active business
  - this conversation's cost against the cap
  - the watchlist with a "check now" button
- **Other pages:** Businesses, Analysis, History and About stay, restyled with
  the design system. Home points to the Advisor first. History also shows each
  conversation's activity log.

## 17. UI design system

A modern, calm, professional interface, built on Streamlit with custom styling.

### 17.1 Color: the 90/10 rule for the interface

| Role | Color | Used for |
|---|---|---|
| Primary 1 | Warm off-white `#FAFAF7` | Background, surfaces, large sections |
| Primary 2 | Ink `#15171C`, plus tints of it | Text, navigation, borders, quiet buttons |
| Accent (about 10%) | Deep teal `#0F6B66` | Main buttons, active states, the agent's working indicator, selections |

**Data colors** are a small, muted set reserved for meaning:
- Box 1, Box 2 and Box 3
- checker verdicts
- confirmed versus estimated

They're used only inside charts and small badges, and always with a text label,
so meaning never depends on color alone. They're checked for colorblind
readability and contrast.

Light mode first. Dark mode can come later.

### 17.2 Tokens and components

- **One token file:** colors, a spacing scale (4, 8, 12, 16, 24, 32, 48), a
  type scale, two border radii and one shadow level.
- **One component set** in `ui.py`, used on every page:
  - chat message
  - status line
  - card
  - badge
  - metric
  - confirm card
  - citation chip
  - empty state
- **Charts** use the same tokens: ink axes, light gridlines, the accent for
  highlights and data colors only for categories.
- **Accessibility:** contrast checked numerically, visible keyboard focus and
  readable at phone width.

### 17.3 What Streamlit can't do

Each click reruns the page, so there are no smooth page transitions. Effects
are limited to subtle fades and hover states. If that ever falls short, the
agent backend can move to a separate front end unchanged.

## 18. Considered and left out

| Idea | Why not now |
|---|---|
| Semantic or vector search | The library is small, and the agent can rephrase its searches. Revisit if the retrieval test fails |
| A separate planning or executor engine | It would fix the order of steps again. The visible plan and code rules give the control without that |
| Checkpoint and resume mid-run | Runs take minutes on one computer. Saving steps as they happen keeps the research if something crashes |
| Tracking which recommendations you accepted or rejected | Useful, but not needed for the analysis. Easy to add later |
| More agents | Each adds cost, delay and coordination. Five covers the work |
| A React front end | Doubles the work and risks what already works. The backend stays separate, so this stays possible |
| Hosting online (for example a Hugging Face Space) | Every visitor would spend your API credit. Possible later, with the spending cap |

## 19. What it needs

| Item | Status |
|---|---|
| Anthropic API key with Sonnet 5.5 and Haiku 5.5 access | Already in `.env` |
| New Python packages | None. FTS5 comes with Python's SQLite, and OpenAlex uses `requests` |
| The course article | Provided. I'll copy it into the library folder, which is ignored by git |
| More course slides or notes (optional) | Upload them in the app whenever you have them |
| `BOX3_CONTACT_EMAIL` in `.env` (optional) | You add it, so the agent can open SEC filings |
| Spending cap | A default is set, and you can change it in `.env` |
| Budget | Sonnet and claim-by-claim checking cost more than today's Haiku runs. The app shows the real cost |

## 20. Files and build order

### 20.1 New and changed files

| File | Purpose |
|---|---|
| `box3_advisor/advisor.py` | The Advisor's loop, instructions, plan and conversation memory |
| `box3_advisor/control.py` | Permissions, limits, spending cap, privacy check, fixed rules and activity log |
| `box3_advisor/advisor_tools.py` | Tool definitions and handlers |
| `box3_advisor/library.py` + `knowledge/*.md` | The knowledge library and its search |
| `box3_advisor/evidence.py` | Evidence IDs and excerpts |
| `box3_advisor/value.py` | Value equation scoring and value-trap rules |
| `box3_advisor/deep_dive.py` | The deep-dive writer |
| `box3_advisor/checker.py` | Code checks, claim checks and the revision loop |
| `box3_advisor/watch.py` | Watchlist checks |
| `box3_advisor/research.py` | Adds OpenAlex |
| `box3_advisor/finance.py` | Adds sensitivity, assumption labels and income-statement lines |
| `box3_advisor/business.py` | Adds value drivers, value-chain position, income-statement lines and sign-off |
| `schema.py`, `store.py` | New schemas, plus tables for conversations, messages, facts, evidence, library, value scores, deep-dives, checks, the activity log and the watchlist |
| `ui.py`, `charts.py`, `app.py`, `.streamlit/config.toml` | Design system, new charts, the Advisor page and restyled pages |
| `main.py` | `--chat` and `--watch` |
| `scripts/evaluate_agent.py` | The evaluation set |
| `tests/` | Offline tests with simulated Claude, plus live checks |

### 20.2 Build order

Each stage is tested before the next one starts.

1. **Library, evidence IDs and the control layer.**
   - The course article goes into the library.
   - Offline tests: search, retrieval questions, upload chunking, permission
     tiers, the privacy check and the repeat-failure rule.
2. **Business profile fields, value scoring and finance additions.**
   - Offline tests against hand-checked numbers.
3. **Deep-dive writer and checker.**
   - One live run on a real product.
   - The checker must catch a planted unsupported claim and a value trap.
4. **Advisor loop, from the command line.**
   - A live scripted conversation for a fictional business.
   - Known answers still hold, and the pushback case works.
   - It must ask before saving.
5. **Design system and the Advisor page, then restyling the other pages.**
   - Streamlit test harness.
   - A check in the browser at desktop and phone widths.
6. **Watch mode.**
7. **Full evaluation set**, with the results reported to you.

The work stays on the `feature/level-3` branch, committed after each stage once
its tests pass.

**Done means:**
- every test passes
- the evaluation cases come out as expected
- every claim in a live report has a checker verdict
- every change is anchored or marked not ready
- cost is shown and the cap works
- nothing in the confirm tier changes without a click
- all existing features still work

## 21. Approved defaults

1. **Models:** Sonnet 5.5 for the Advisor, writer and checker, and Haiku 5.5
   for research and the watcher.
2. **Limits:** 30 tool calls per message, 2 checker rounds, and a spending cap
   per message.
3. **Watch mode:** a button to start.
4. **Course material:** the value article now, and more uploads whenever you
   have them.
5. **Home page:** the Advisor becomes the first page.
6. **UI:** the 90/10 rule for the interface, with labelled data colors in charts.
   Stay on Streamlit. Off-white, ink and teal, light mode first.
