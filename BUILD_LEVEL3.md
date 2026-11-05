# Build instruction — paste this whole thing as your first message in Claude Code

Build out the full Level 3 version of this project autonomously, start to
finish, without stopping to ask me questions along the way. Read
`docs/LEVEL3_SPEC.md` first — it has the full spec, the data schema, and
the required build order. Follow that build order exactly (schema -> 
llm_client -> classify -> store -> system_review + roadmap -> app.py
dashboard last).

Rules while you work:

1. **Get an API key set up first.** Check if `.env` exists with a real
   `ANTHROPIC_API_KEY` (not the placeholder in `.env.example`). If not,
   stop and ask me for the key once, up front — then don't ask again.

2. **Implement every stub for real.** The files `llm_client.py`,
   `classify.py`, `system_review.py`, `roadmap.py`, `store.py` currently
   raise `NotImplementedError` with TODO comments explaining exactly what
   to build. Replace every one of them with working code. Don't leave any
   placeholders or "pass" stubs behind.

3. **Test each piece against real data before moving to the next.**
   - After `llm_client.py`: run one real API call and confirm the
     structured output validates against the pydantic schema.
   - After `classify.py`: run `classify("large quantitative models")` and
     `classify("LLMs for customer chatbots")` — confirm the first comes
     back Box 3 and the second comes back Box 1 (these are known-correct
     answers from my course material; if either comes back wrong, the
     prompt/logic has a bug, fix it before continuing).
   - After `store.py`: confirm a run actually persists and can be read
     back.
   - After `system_review.py` and `roadmap.py`: run each with realistic
     sample input and sanity-check the output makes sense before trusting
     it.

4. **Build the Streamlit dashboard last**, once all four pieces work from
   plain function calls. Wire it into tabs: New Analysis (subject input ->
   classification card -> system review form -> roadmap timeline),
   History (past runs from the database), About (the framework primer).
   Launch it (`streamlit run app.py`) and confirm it actually loads
   without errors before calling this done.

5. **If something is genuinely ambiguous** (not just "which exact wording
   to use" — actual design decisions with real tradeoffs), make the
   reasonable default choice yourself and note it in a short summary at
   the end, rather than stopping to ask. Only stop and ask me directly if
   you hit something that truly can't proceed without my input (e.g. the
   API key, or a billing/quota error).

6. When everything is built and tested, give me a short summary: what
   works, what you tested it against, any known gaps, and the exact
   command to launch the dashboard.

Go.
