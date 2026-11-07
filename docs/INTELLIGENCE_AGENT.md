# Box 3 Advisor: the autonomous intelligence agent

Enter a company or product name. The agent investigates it and produces a
strategic intelligence report: business and technology opportunities, which
ones are worth it, and how to implement them. Nothing else is required.

This document records the audit, the design decisions, how the agent works, and
what has and hasn't been verified. The earlier conversational Advisor
(`docs/AGENT_ARCHITECTURE.md`) still exists, and this agent runs on its
machinery.

## 1. Audit before this work

| Question | Finding |
|---|---|
| What already worked | The Advisor tool loop (Claude chooses tools), the research sub-agent, the control layer (limits, spending cap, privacy, repeat-failure rule), evidence IDs, the checker with bounded revision, strict-schema calls, persistence, deck, finance, library |
| Genuinely agentic | The Advisor loop and the research sub-agent. The deep-dive writer and checker were fixed steps the agent could call |
| Hardcoded | Nothing forced an order. But the Advisor was built around a conversation about the user's own business |
| Unnecessary user input | The Advisor asked about the business and proposed a profile before analysing. No name-only entry point existed |
| What prevented name-only research | No entity identification, no structured task state to plan against, no check for existing adoption, no claim types, no implementation blueprints, no observable trace |
| How it chose tools | Claude, from tool descriptions, behind code rules |
| How findings were verified | Code checks plus claim-by-claim checking of the deep-dive |
| Memory | Conversations, businesses, runs and evidence in SQLite |

## 2. Design decisions

1. **Reuse the Advisor loop rather than build a second agent framework.** The
   investigation is a conversation `mode` with its own system prompt, tools,
   task state and limits. It keeps all the existing control, checkpointing,
   activity logging and evidence handling.
2. **The model plans; code enforces.** Nothing fixes the order of steps. Rules
   that protect quality are in code, not the prompt:
   - Facts need real citations.
   - A technology can't be marked "no evidence of use" or prioritized until
     `check_existing_adoption` ran for it.
   - The report can't be written before every opportunity is decided.
   - The report can be written at most twice.
3. **Opportunity quality is computed, not judged.** Quality = problem
   importance x technology capability x practical feasibility, each 1 to 5, so
   it is out of 125. The agent gives the three scores; code multiplies them.
4. **Five claim types everywhere:** verified fact, interpretation, estimate,
   hypothesis and unknown. Facts and interpretations must cite evidence and are
   checked against it. The others are shown as what they are.
5. **The report is written in five strict parts**, each with the shared evidence
   in a cached system block. One combined schema is too large for strict mode,
   and non-strict output leaked tool markup in earlier live runs.
6. **The trace is built from runtime events only**, never written by the model
   afterwards. Each step records the agent's own one-line reason ("why").
7. **No extra agents.** There are three model roles:
   - the orchestrator (Sonnet 5.5)
   - the research sub-agent (Haiku 5.5)
   - the report writer and checker (Sonnet 5.5)
8. **The UI stays on Streamlit.** The redesign is a token swap plus new screens,
   because every component already reads from the design tokens.

## 3. How it works

```
name ──► Strategic Intelligence Orchestrator (Sonnet 5.5, advisor.respond in "investigation" mode)
           │  sees its task state every message: entity, findings, gaps, opportunities, report status, budget
           │  plans with update_plan and replans when findings, gaps or failures change direction
           ├── identify_entity         (ambiguity noted, never blocks)
           ├── research ──────────────► research sub-agent (Haiku): web, news, SEC, arXiv, document reads
           ├── check_existing_adoption ► research sub-agent, targeted at the company's own use of a technology
           ├── research_trend           OpenAlex papers per year (S-curve)
           ├── search_library           course frameworks
           ├── record_findings / note_gaps                  (claim types, citations checked in code)
           ├── record_opportunities / decide_opportunities  (quality computed in code; adoption rule)
           ├── calculate_finance        (deterministic; only on evidence-based, labelled assumptions)
           └── write_intelligence_report ─► 5 strict parts + blueprints ─► checker (code, then claim by claim)
                                                                        └► bounded revision of flagged parts
follow-ups ──► same conversation: get_report_section first, research only if needed
```

**Planning and replanning.** The orchestrator writes a plan and is told to
rewrite it whenever a finding, failure or gap changes direction. The trace marks
each later plan as REPLAN, with the steps added and dropped. Refusals from the
code rules are also real replanning moments. In the Merck run, the agent
recovered from the adoption rule by re-recording its opportunities under the
technologies it had actually checked.

**Recovery.** Each failure goes back to the agent with its reason, and the same
failing call is refused after two tries in a conversation. The conversation is
saved after every tool round, so an interrupted run keeps all its work and can
be continued. Research sub-agent failures, such as blocked pages and empty
searches, are absorbed and retried with other wording.

**Memory.**
- **Conversation:** messages and events.
- **Research:** evidence registry, with excerpts and dates.
- **Analysis:** task state and saved reports, with checks and evidence.
- **Decision:** `record_user_decision`.
- **Past investigations:** `recall_investigations`, which warns that old
  findings may be stale.

**Privacy.** Confidential context the user adds is evidence `U1`. Any 4-word
phrase from it is blocked from search queries.

## 4. Verification status

**Offline:** 236 tests pass, with Claude scripted. They cover:
- the investigation rules
- task state and checkpoint round-trips
- the privacy block on uploaded context
- report code checks
- claim routing to the checker
- the problem-to-part mapping
- markdown verdict marks
- the trace's REPLAN detection
- adoption matching
- opportunity supersession
- the Discover and Insights screens
- finance against hand-checked values

**Live, from the name alone:** the Merck investigation.

| Item | Result |
|---|---|
| Trace | [live-runs/merck-trace.md](live-runs/merck-trace.md) |
| Report | [live-runs/merck-report.md](live-runs/merck-report.md) |
| Entity | Identified as Merck & Co. after researching both Merck & Co. and Merck KGaA, with KGaA recorded as an alternative |
| Research | Financials, Keytruda's patent cliff (from the 10-K), the cost program, and current AI use |
| Findings and gaps | 12 findings, each with a claim type and citations, and 4 research gaps (2 to research, 2 accepted as limits) |
| Adoption | Checked for 5 technologies before scoring. The agent changed approach: "Merck already uses AI in all three areas, so I'll look at extending those uses rather than starting new ones." |
| Opportunities | 7 scored. 2 prioritized (extend the in-house gen-AI clinical study report platform; baseline then integrate trial-operations AI), 3 deprioritized, 2 rejected, each with a reason |
| Report | Written in 2 drafts with implementation blueprints. 35 claims checked. 2 claims stayed flagged as unsupported, disclosed in the agent's summary and marked in the report |
| Cost | 659k input tokens (531k from cache) and 116k output tokens |

**Live tests not yet run.** The Anthropic credit balance ran out after the
Merck run. These are ready in `scripts/evaluate_investigation.py` but haven't
run:
- the follow-up question (Test 8)
- a product (Test 2)
- a lesser-known business (Test 3)
- the controlled replanning injection (Test 5)
- a failing web search (Test 6)

## 5. Known limitations

- **Self-reported evidence.** Many company facts come from the company's own
  releases. The report labels them, but nothing can verify them independently.
- **Partly supported claims.** In the Merck run 43% of checked claims were
  fully supported and most of the rest partly. The checker is strict, and the
  report shows it.
- **Blocked sources.** Some sources (Reuters, McKinsey, journals) block
  automated reading, so the agent works from search snippets for those.
- **Cost.** A full investigation is roughly 0.6 to 0.8M input tokens, mostly
  cached, and about 0.1M output tokens on Sonnet 5.5.
- **Missing UI test.** The dashboard's live run (submit a name, watch it work)
  is covered by a simulated-agent test only. A real run in the browser is still
  to be done once credit is added.
