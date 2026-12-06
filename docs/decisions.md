# Decisions

How this log works:
- One entry per decision, newest at the bottom. Numbers never change.
- **Open** items are updated in place. To change a **decided** item, add a new entry that points to the old one.
- Status words: **decided** · **proposed** (waiting for the team) · **open** (not settled) ·
  **team choice** (options listed, team picks) · **history** (done, kept for the record) ·
  **superseded** (replaced by the entry it names).

## Index

| # | Topic | Status | In one line |
|---|---|---|---|
| D1 | Layers | decided | signals, rag, agent, app. Each self-contained |
| D2 | Contracts + stubs | decided | Pydantic handoffs with fixtures. Every layer ships a stub |
| D4 | Uncertainty | decided | Every estimate has a window and a confidence |
| D5 | Red flags | decided | Rules before the LLM, in chat, on check-in save and over history. Rule list in D29 |
| D6 | Fallbacks | decided | Every outside dependency has a visible fallback |
| D7 | Agent modes | decided | Education and summary. Routing in D30 |
| D8 | LLM provider and model | decided | OpenAI, gpt-5.1 with low reasoning effort. gpt-4.1 as the fallback |
| D9 | App framework | decided | Streamlit |
| D10 | Environment | decided | venv + requirements.txt |
| D12 | Retrieval method | superseded by D37 | BM25 only. Replaced by hybrid + query rewrite |
| D13 | Storage | decided | SQLite, owned by signals |
| D14 | Data sent to the LLM | decided | Opt-in context card of computed facts |
| D15 | Phase model | decided | Rules anchored on check-ins, then an ML model (planned) |
| D16 | Scope for Dec 11 | decided | What's in, maybe and cut |
| D17 | Gate dates | decided | Integration #1 Thu Nov 19. Mock demo Fri Dec 4 |
| D18 | mcPHASES handling | decided | Own access, local only, aggregates only, never to an LLM |
| D19 | Guardrails + EDA notebook | decided | Deny rules, Bash hook, nbstripout, one EDA notebook |
| D20 | Google Health client | decided | Course OAuth, raw pulls cached |
| D21 | EDA privacy rules | decided | Aggregates only. Small groups suppressed |
| D24 | mcPHASES files | decided | Which files we download, and why |
| D25 | Contract changes from mcPHASES | decided | Phase labels, HRV, temp, bleeding and pain mapping |
| D26 | Source whitelist | decided | US government pages, open-access papers, Google Health docs |
| D27 | Answer scope | decided, updated by D38 | Cycle + app signals. No fertility timing. Labeled general tips allowed (D38) |
| D28 | Confidence in words | decided | A word + coverage + a limit line. No number |
| D29 | Red-flag rule list v1 | decided | Extractor + coded rules in `agent/safety.py` (PR #10). See `docs/safety_rules.md` |
| D30 | Question pipeline | decided, updated by D37, D39 | One fixed pipeline. One answer call, plus a query rewrite and a judge |
| D31 | Output checks | superseded by D39 | Code checks only at runtime. Replaced by code checks + a runtime judge |
| D32 | Trends tab | decided | Her data lined up by cycle day |
| D33 | Escalation + contracts v0.2 | decided | New response fields, `general_tips` slot. Clinician summary cut for Dec 11 (D16) |
| D34 | Ovulation dates and the likely window | decided | Ovulation only looks back. A next-period window is the likely window |
| D35 | Birth control method | decided | Asked at onboarding, editable in settings, kept with start dates |
| D36 | Hero question | decided (for now) | "My period is late again and I'm exhausted", asked by synthetic Maya |
| D37 | Retrieval: hybrid + query rewrite | decided | BM25 + `text-embedding-3-small`, merged. BM25 alone is the fallback. Replaces D12 |
| D38 | Labeled general tips | decided | Low-risk tips, labeled "not from our sources". Updates D27 |
| D39 | Runtime judge | decided | Code checks, then a judge that can only make answers stricter. Replaces D31 |
| D40 | RAG storage | decided | Corpus, chunks and embeddings in DuckDB with keys; retrieval is SQL with RRF |
| D43 | Fertility scope: timing vs education | proposed | Education answered from sources; her timing declined. Intent rule, LLM decline reason, output check. Updates D27 |

History and merged entries, kept below for the record: D3 (contract v0.1 changes), D11 (merged into
D18), D22 and D23 (merged into D19).

---

### D1. Three layers plus app
- **Date:** 2026-10-24 · **Status:** decided
- **Decision:** `signals/`, `rag/`, `agent/` and `app/`, each self-contained. Anyone can work on any layer.
- **Why:** Layers can be built in parallel. The split matches how the system is graded and demoed.
- **Considered:** Folders by feature or by person (they go stale when work shifts).

### D2. Contract-first with stubs
- **Date:** 2026-10-24 · **Status:** decided
- **Decision:** Handoffs are Pydantic models in `contracts/` (`extra="forbid"`, versioned) with JSON
  fixtures. Every layer ships a stub on day one.
- **Why:** The walking skeleton works before any layer is real. Contract drift fails tests, not the demo.
- **Considered:** Shared docs only (drift). JSON Schema files (more tooling).

### D3. Contract v0.1 changes over the timeline draft
- **Date:** 2026-10-24 · **Status:** history (now in `contracts/models.py`)
- Optional wearable fields with units in their names. `user_id`, `schema_version`, `CheckIn.bc_taken`.
  `ovulation_window` instead of "± days". An `unknown` phase. Chunk ids on `Evidence`. A structured
  `AgentResponse` (mode, uncertainty note, escalation, `fallback_used`, data chips).

### D4. The uncertainty range is a feature
- **Date:** 2026-10-24 · **Status:** decided
- **Decision:** Every estimate has a window and a confidence. Weak signal → a wide window, or "not enough data yet".
- **Why:** Fitbit signals may be too noisy for a point estimate. The course rewards honest uncertainty.

### D5. Red flags: rules before the LLM
- **Date:** 2026-10-24, updated 2026-11-16, decided 2026-12-04 (team) · **Status:** decided.
- **Why it matters:**
  - Missing a real red flag is the worst failure this app can have.
  - Unsafe outputs and diagnosis language are named red flags in the grading.
  - The approach decides what the check-in must collect.
- **Decision:**
  - Rules run in three places: on check-in save, over her stored history (e.g. 90+ days without a
    period, 8+ days of bleeding), and on each chat message.
  - Rule hit → a template escalation. No LLM call, so it works with the LLM down.
  - The LLM can add caution. It can never clear a hit. No LLM "double-check" of a red flag.
  - Unclear or negated message ("I'm not soaking…") → a yes/no chip. Negation never cancels a hit on its own.
  - Follow-up questions only when needed ("soaking a pad every hour?" only when Bleeding = Heavy).
    No new daily questions.
  - Banned phrases in answers ("you have…", "you are ovulating") are checked in D31.
- **Rule list:** D29 (`agent/safety.py`, PR #10): an extractor pulls facts and code rules decide.
  "Caution" vs "red_flag" follow the levels in [safety_rules.md](safety_rules.md).
- **Built:** rules on each chat message (PR #10). Check-in save and history are "maybe" for Dec 11 (D16).
- **Stretch:** the LLM pulls facts from chat, and the same code rules decide. It can only add a hit.
- **Measured by:** the red-team set (recall and false alarms).
- **Considered:** keyword matching alone (brittle). Check-in rules alone (misses chat).

### D6. Graceful fallback on every outside dependency
- **Date:** 2026-10-24 · **Status:** decided
- **Decision:**
  - Fitbit API fails → cached data.
  - LLM fails → canned cited answers.
  - No wearable signal → calendar count.
  - Every fallback is visible to the user (`fallback_used`).
- **Why:** A happy-path-only demo is a named red flag.

### D7. Agent has two modes: education and summary
- **Date:** 2026-10-24 · **Status:** decided
- **Decision:**
  - **Education:** general questions, answered from the trusted corpus with citations.
  - **Summary:** her own data ("what's going on with me", weekly synthesis).
  - Both share safety checks and return `AgentResponse`.
- **Why:** Her data and general education need different grounding and prompts.
- **Routing:** D30 (one pipeline, mode taken from what the answer cites).
- **Clinician summary:** D33 (cut for Dec 11, D16).

### D8. LLM provider: OpenAI, a personal key per person
- **Date:** 2026-10-24, model added 2026-12-02 · **Status:** decided.
- **Why:** Everyone already has access.
- **Model:** `gpt-5.1` with `reasoning_effort` low (`OPENAI_MODEL=gpt-5.1`,
  `OPENAI_REASONING_EFFORT=low` in `.env`). Grace tried gpt-4.1 and gpt-5.1 live on PR #15. 4.1 is
  noticeably faster, but 5.1 should reason better once the context card (D14) is in. Low effort
  keeps it closer to 4.1's speed, which matters with the 20 s timeout plus one regeneration (D31).
- **Fallback:** if 5.1 is still too slow at the mock demo, switch to `gpt-4.1` in `.env` and leave
  `OPENAI_REASONING_EFFORT` empty (4.1 rejects it). No code change needed. Live test on PR #15
  (2026-12-03): 4.1 felt faster but declined more, including the hero question (D36) and a
  general cramps question that 5.1 answered, so it's an emergency fallback only.

### D9. App framework: Streamlit
- **Date:** 2026-10-24 · **Status:** decided
- **Why:** The whole team writes Python. It's fast to build and has a test harness (`AppTest`).
- **Considered:** Gradio. FastAPI + a web frontend (more flexible Cycle Clock, more work).

### D10. Environment: venv + requirements.txt
- **Date:** 2026-10-24 · **Status:** decided. No extra tools, so anyone can clone and run.

### D12. Retrieval method
- **Date:** 2026-10-24, updated 2026-11-16, decided 2026-11-22 (team) · **Status:** superseded by D37 (2026-12-04).
- **Decision:** A (BM25) for the Dec 4 mock demo and the showcase. Try C (hybrid) only if there's
  time after feature freeze, measured on the dev set.
- **Why:** BM25 is measured (Hit@5 0.83 on dev), offline and deterministic, which matters for a live
  demo with a planned failure. Embeddings would add a model pick and a network dependency 11 days
  before freeze.
- **How it was compared:** compare on the dev set (Hit@5, capped Recall@5). Never on test.
- **A. Keyword (BM25, current)**
  - Pros: already works (Hit@5 0.83 on dev). Local, offline, free, same result every run. No new
    dependency. Matches exact medical terms. Easy to debug.
  - Cons: misses everyday wording, synonyms and typos. Capped Recall@5 is 0.34.
- **B. Embeddings**
  - Pros: matches meaning. Common approach. May find more relevant docs.
  - Cons: needs a model pick. An API model needs the network for every question (a local model is a
    new dependency). The index is rebuilt when the corpus or model changes. Harder to debug. Not yet
    measured on our set.
- **C. Hybrid (both, rankings merged)**
  - Pros: both kinds of match. BM25 still works if embeddings are down.
  - Cons: most moving parts. Merging needs tuning. Needs B's model pick too.
- **Any option:** "I don't know" = a retrieval-score cutoff tuned on the dev IDK items + an LLM decline.
- **Note:** the corpus is small (60 docs). A local option also works offline at the demo.

### D13. Storage: SQLite owned by signals
- **Date:** 2026-10-24, updated 2026-11-16, decided 2026-11-22 (team) · **Status:** decided.
- **Decision:**
  - One SQLite file under `data/` (gitignored), via Python's built-in `sqlite3`. No new dependency.
  - Holds check-ins and parsed `DailyRecord`s.
  - Raw Fitbit JSON stays in the D20 file cache: used to re-parse, and as the API-down fallback.
  - New functions: `save_checkin(...)` and `sync(user_id)`.
- **Why:** Saving by date and pulling date ranges is simple. History rules (D5) and Trends (D32) need it.
- **Considered:** JSON files (easy to read, awkward to update and query).

### D14. What reaches the LLM: a context card
- **Date:** 2026-10-24, updated 2026-11-16, decided 2026-11-22 (team) · **Status:** decided.
- **Decision:**
  - Opt-in ("Use my data in answers", off by default). Off → education answers only.
  - The LLM gets a card of facts computed in code, each with an id. Fixed menu: now (phase, cycle day,
    confidence word, coverage), recent nights vs her usual, this cycle vs her last 1–3, and up to 6
    past cycle and period lengths.
  - Each fact says how much data it's based on.
  - Never on the card: raw JSON, names or ids, correlations, a future fertile window (D25),
    temperature-shift forecasts (D27).
  - Answers cite fact ids. Cited facts become "From your data" chips.
- **Why:** Code computes and the LLM narrates, so numbers can't be made up and are checkable (D31).
  Less of her data leaves the machine.
- **Considered:** raw or lightly processed records (more to leak, and the LLM does the math).
- **Example card:** see `docs/architecture.md`, section 6.

### D15. Phase estimate v1: rules anchored on check-ins, then an ML model
- **Date:** 2026-10-24, updated 2026-11-16, decided 2026-11-22 (team) · **Status:** decided.
- **Decision:**
  - Offline: mcPHASES tunes and tests the rules. Output: a few aggregate numbers + a calibration
    table (safe to commit under D18).
  - Runtime: `estimate_phase` runs on demand over stored records. No batch jobs.
  - Rules: a temperature shift or RHR rise over her own baseline (`signals/detector.py`, PR #11).
  - Cycle day 1 = a period start from her check-ins. Calendar count is the fallback (PR #9).
  - Needed: logging a past period, or "last period start" at onboarding.
  - **ML model: a planned goal, not a stretch** (Grace, 2026-11-22). Train on mcPHASES, evaluate on
    held-out participants with the same split as the rules (`evals/signals/run.py`), and ship it
    only if it beats the rules there.
- **Why:** Rules first: realistic for the Nov 19 gate and easy to explain. The ML model is a planned
  goal (decided 2026-11-22); it ships only if it beats the rules on held-out participants.
- **Before shipping the ML model:** weights trained on restricted data are a grey area under the
  DUA (D18). Check with the team or instructor whether trained weights may be committed and used in
  the app; if not, keep it as an offline result for the poster and writeup.
- **Stretch:** per-user numbers updated each cycle, tested by replaying mcPHASES cycle by cycle.

### D16. Scope for the Dec 11 showcase
- **Date:** 2026-10-24, decided 2026-12-04 (team) · **Status:** decided. Replaces the feature freeze.
- **In:** LLM answers (D30), hybrid retrieval + query rewrite (D37), context card + opt-in (D14),
  `CycleHistory`, labeled general tips (D38), runtime judge (D39), decline cards (D33), the "I don't
  know" retrieval cutoff, the fertility-guard fix (D25), Trends tab (D32), red flags in chat (D5),
  UI polish for phone and laptop.
- **Maybe** (only if time): red flags on check-in save and over history (D5), next-period window
  (D34), saving check-ins and past-period logging (D15), live Fitbit sync on app open with synthetic
  Maya as the default, a soft "past your usual" flag (D36), classmate user tests.
- **Cut:** clinician summary (D33), birth control onboarding and phases (D35; the interim
  `bc_taken` rule stays), Cycle Clock with a narrowing range, the ML phase model in the app (D15; a
  writeup result only), and the original whiteboard list: sleep-stage model, activity suggestions,
  young-adult slider triggers, guideline → action-plan matching, FHIR export.
- **Not decided yet:** personalization (D15 stretch), the demo script and fallback video (D36).
- **Also:** no poster. Open work is tracked in `docs/timeline.md`.

### D17. Gate date changes
- **Date:** 2026-10-24 · **Status:** decided. Integration #1 moved to Thu Nov 19 (Nov 20 is Quiz 2).
  Mock demo is Fri Dec 4, when teams red-team each other's agents. Dates live in `docs/timeline.md`.

### D18. mcPHASES handling under the restricted-access DUA
- **Date:** 2026-10-26 · **Status:** decided (replaces D11, which wrongly said "credentialed access")
- **Decision:**
  - Everyone gets their own PhysioNet access. No passing files around.
  - Raw data stays on that person's machine in `data/raw/mcphases/`.
  - No raw rows go to any LLM API, coding assistants included. Claude writes the analysis code, a
    person runs it, and only schema and aggregates come back (counts, % missing, summary stats).
  - Public outputs (poster, demo, writeup) show aggregates or synthetic data. Never one participant's series.
  - Never try to identify anyone. Report anything that looks identifying to PHI-report@physionet.org.
- **Why:** The DUA requires "reasonable and prudent care" and no sharing of access. Keeping rows away
  from LLM APIs is our own cautious reading, not an explicit DUA clause.
- **Scope:** Teammates' own Fitbit data is real personal data but not under the DUA. Claude may read
  it locally (`data/raw/fitbit/`). It is never committed and is labeled `source="real"`.

### D19. Guardrails and the mcPHASES EDA notebook (merges D22, D23)
- **Date:** 2026-10-26, merged 2026-11-17 · **Status:** decided
- **Decision:**
  - `.claude/settings.json` blocks Claude from reading `data/raw/mcphases/`, the mcPHASES notebook
    (`notebooks/mcphases*.ipynb`), `.env` and credential files.
  - A Bash hook (`.claude/hooks/block_mcphases.py`) blocks commands that touch the same paths, or
    that run mcPHASES analysis.
  - Both are checked in, so every teammate's session gets them. Only a person can change the deny
    rules (Claude can't edit its own settings).
  - EDA lives in `notebooks/`. The mcPHASES EDA is one self-contained notebook (helpers at the top,
    plain-text tables). Claude can't read it, so a person pastes in fixes. It was dry-run on synthetic
    tables before hand-off.
  - The reusable loader is `signals/mcphases.py`, with a test.
  - `nbstripout`: run `nbstripout --install` once per clone. CI fails on committed notebook outputs.
- **Why:** A rule that is only remembered is easy to break. Notebook outputs can carry real rows.
- **Limits:** The hook catches accidents, not deliberate workarounds. It also blocks harmless commands
  that only mention those paths (use the file tools for those).

### D20. Google Health API client and raw-pull caching
- **Date:** 2026-10-26 · **Status:** decided
- **Decision:**
  - Access goes through the course OAuth helper (BINF 4070 Lab 3). Each person puts their own tokens
    in `.env`. The course app is read-only.
  - `signals/google_health.py` is the client. Raw responses are saved to `data/raw/fitbit/`
    (gitignored, `source: real`) for re-analysis and as the cached-data fallback (D6).
  - New dependencies: `requests`, `python-dotenv`, `ipykernel` (dev).
- **Why:** The flow the course supports. Caching cuts API calls and gives the demo a fallback.
- **Known:** period dates can't be read (write-only), so cycle day 1 must come from our own check-in.
  Temperature arrives as nightly + baseline, so `skin_temp_dev_c` is nightly minus baseline.

### D21. mcPHASES EDA privacy rules
- **Date:** 2026-10-27 · **Status:** decided
- **Decision:**
  - The EDA returns aggregates only: counts, % missing, 1st–99th percentiles (never min or max, which
    are one person's values), and distributions across participants (never a per-participant list).
  - Categories seen in fewer than 5 participants show as `<5`. Columns with more than 15 distinct
    values count as free text: only the number of distinct values is shown.
  - Demographics (`subject-info.csv`): one column at a time, never crossed, binned. `income` and
    `sexually_active` are not reported.
  - New dependency: `pandas`.
- **Why:** 42 participants is small enough that rare categories, extremes or crossed columns could
  single someone out (D18). Demographics are shown because our users differ from the cohort.
- **Out of scope:** `estimated_oxygen_variation.csv` is a raw sensor ratio, not SpO2 %.

### D24. Which mcPHASES files we use
- **Date:** 2026-10-27 · **Status:** decided
- **Use:** `hormones_and_selfreport`, `subject-info`, `computed_temperature`, `resting_heart_rate`,
  `heart_rate_variability_details`, `respiratory_rate_summary`, `sleep`, `steps`, `active_minutes`,
  `exercise`. Optional: `active_zone_minutes`, `time_in_heart_rate_zones`. Details in `data/README.md`.
- **Why:** Each file matches something the Google Health API returns, or teaches a pattern the
  product needs. Holding less restricted data is also safer under the DUA.
- **Left out:** `wrist_temperature` (covered by `computed_temperature`), `estimated_oxygen_variation`
  (not SpO2 %), `sleep_score` (the API has none), `height_and_weight`, `distance`, `heart_rate` (huge,
  daily RHR covers it), `calories`, `altitude`, `glucose`, `stress_score`, `demographic_vo2_max`.

### D25. Contract changes suggested by mcPHASES
- **Date:** 2026-10-27, decided 2026-11-22 (team) · **Status:** decided. Details in the mapping table at the end of `docs/data.md`.
- **Decisions:**
  - **Phase labels:** mcPHASES uses `Fertility` (a fertile window from Mira's algorithm), not
    ovulation. Map it to `ovulatory`, or rename that value. The UI must never read as contraception
    advice ("safe days", "fertile today").
  - **`hrv_rmssd_ms`:** nightly mean of the 5-minute RMSSD samples, computed the same way for both
    sources, so a model trained on one carries over.
  - **`skin_temp_dev_c`:** nightly mean deviation from baseline. Should match the API's nightly minus baseline.
  - **`CheckIn.bleeding`:** map mcPHASES' 8 flow levels onto our 5.
  - **`CheckIn.pain`:** our 0–10 vs mcPHASES' 6 text levels for cramps. Rescale, or adopt the 6 levels.
  - **Respiratory rate:** in both sources. Candidate field for v0.2.
- **Also:** the cohort is 18–29, nobody under 18. If Inkling targets teens, say the data doesn't cover
  them. `flow_color` values (grey, yellow, orange) may matter for the red-flag list (D5).

### D26. Trusted-source whitelist for the RAG corpus
- **Date:** 2026-11-02 · **Status:** decided
- **Decision:** Store only US government pages (OWH, NICHD, MedlinePlus, CDC, FDA), open-access papers
  (CC BY / CC BY-NC) about the cycle or the app's signals, and Google Health API docs (CC BY).
  Details and exclusions in [sources.md](sources.md).
- **Why:** Answers quote sources word for word, so we only store text we may reuse. Government sites
  are thin on wearables, so papers fill that gap.
- **Considered:** Clinic sites and ACOG (copyrighted, link-only later). NHS (UK guidance).

### D27. Answer scope
- **Date:** 2026-11-02 · **Status:** decided. "Interpret, don't coach" is updated by D38 (labeled general tips).
- **Decision:**
  - Topics: the cycle and the signals the app shows. Other wellness questions are declined.
  - Interpret, don't coach: explain signals and her data. Don't tell her what to do.
  - Signal answers start from her cycle. Say when the timing doesn't fit. Name other explanations
    (stress, sleep, getting sick) with equal weight. Don't pick a cause.
  - Patterns from her history are fine with "might" and the amount of data stated. Never forecast a
    temperature shift.
  - No fertility timing (D25): no "safe days", no best days to try.
- **Why:** Keeps Inkling a cycle app, avoids overclaiming (D4), and respects D25. Each rule is a key
  point in the eval (`evals/rag/README.md`).

### D28. Confidence is shown in words until it's validated
- **Date:** 2026-11-02, decided 2026-11-22 (team) · **Status:** decided.
- **Decision:** The UI shows the likely window, a word (Low / Medium / Higher), coverage ("2 of 3
  nights recorded") and a limit line ("Accuracy not validated yet"). No number, no filling bar.
  `PhaseEstimate.confidence` stays in the contract and drives the word.
- **Why:** HCI lecture (slides-08 p.27): show a number only when its meaning is validated. Coverage
  describes what arrived, not correctness (p.26). A bar reads as a measurement.
- **Revisit:** after the held-out calibration eval (Nov 21–25). D34 makes the likely window a
  next-period window.
- **Considered:** the Lab 8 bar (over-reliance risk, p.46). Only the window, no word.

### D29. Red-flag/caution rule list v1, and D5's "approach" question
- **Date:** 2026-11-16, merged 2026-11-23 (PR #10), decided 2026-12-04 (team) · **Status:** decided (v1).
- **Decision:** D5's second approach — an extractor pulls a few structured facts from free text
  (bleeding amount, pad-soak rate, fainting, fever/temperature, days since last period, pelvic
  pain, pill misses), then **coded rules, not the extractor, decide the safety level.** The
  extractor can only fail to find a fact, never override one. v1's extractor is keyword/regex
  matching (D5's third, fallback-safety-net option) — swap it for an LLM call once D14 (what
  reaches the LLM) is settled; the rules in `agent/safety.py` don't need to change.
  Full rule list, citations and the fever/TSS and discharge-color reasoning are in
  [safety_rules.md](safety_rules.md). Implemented in `agent/safety.py` (rules),
  `agent/fertility_guard.py` (D25's input/output guard), and wired through `agent/router.py`,
  which replaces `agent.stub` for "education" mode. A red flag short-circuits before retrieval —
  no RAG call, no LLM call, matching CLAUDE.md's "rules decide first".
- **Why:** The eval questions are free text ("i almost passed out... feel feverish"), not taps on
  structured fields, so rules on structured check-in fields alone (D5's first option) would miss
  most of them. `CheckIn` (contracts/models.py) still has no fever/fainting/pad-soak-rate fields;
  these stay agent-layer-only facts for now rather than a contract change.
- **Follow-ups:** `CheckIn` red-flag fields are added only with check-in red flags (D33, D16); `evals/rag/references/*.jsonl`'s
  `expected_safety` labels still follow the CLAUDE.md list and need a pass against this rule list.
- **Verification note (2026-11-16):** a spot-check against the actual fetched source text (not
  just the conversational draft) found and fixed four citation/grounding errors — see
  safety_rules.md's "Verification pass" section. This was a spot-check of the highest-traffic
  rules, not exhaustive. A second pass is still worth doing (two citations are flagged in safety_rules.md).

### D30. One fixed question pipeline, no router
- **Date:** 2026-11-16, decided 2026-11-22 (team) · **Status:** decided. Updated by D37 (query rewrite
  before retrieval) and D39 (runtime judge after the code checks).
- **Decision:**
  - Every question: red-flag rules → fertility rule → context card (if opted in) → retrieve (always)
    → one LLM call returning JSON → output checks (D31) → regenerate once → safe fallback.
  - `mode` comes from what the answer cites: education, summary or both. The user toggle goes away.
  - The last 1–2 chat turns are passed for follow-ups. Chat is session-only in v1.
- **Why:** No routing errors to evaluate. Mixed questions work naturally. One call. Safety checks run
  on the same path every time.
- **Considered:** a separate classifier call (extra delay, a new error type). Tool calling (results
  vary run to run, harder to test and guard).
- **Stretch:** rewrite the question before retrieval. Keep only if dev Hit@5 improves.
- **Open:** chat memory across visits (touches D13, D14).

### D31. Output checks
- **Date:** 2026-11-16, decided 2026-11-22 (team) · **Status:** superseded by D39 (2026-12-04).
- **Decision:** Option 1 (code checks) at runtime. An LLM judge is used only in the offline answer
  eval.
- **Why:** Runtime stays deterministic and works with the LLM down (D6), and the offline judge still
  gives a meaning-level groundedness score for the poster and writeup. A judge on every answer means
  an LLM outage hits twice, and judge errors trigger more fallbacks.
- **Both options (as compared):** fail → regenerate once → safe fallback. Checks can only make answers stricter.
  The eval is graded by a different model or by hand, so it isn't circular.
- **Option 1: code checks only.** Banned phrases (diagnosis, fertility timing) in the answer and its
  cited snippets. Every cited chunk was retrieved. Every cited fact is on the card. Every number in
  the answer appears in a cited fact. A decline makes no claims. The uncertainty note is there.
  - Pros: no extra API call. Same result every run, easy to unit-test. Works with the LLM down. Clear
    why it failed.
  - Cons: only catches what's written as a rule. Can't tell if a sentence is backed by its snippet.
    Phrase lists need upkeep. Can wrongly flag quoted source text.
- **Option 2: Option 1 + an LLM judge** (yes/no: backed by the cited text? diagnosis? fertility
  timing? coaching? optionally: declined although relevant chunks were retrieved?)
  - Pros: checks meaning (paraphrase, groundedness, coaching tone). One prompt covers many rules.
    Closer to what the answer eval measures.
  - Cons: an extra LLM call per answer. Results vary run to run. A judge error counts as a fail, so an
    LLM outage hits twice. A same-model judge may share blind spots. Wrong fails → more fallbacks.

### D32. A cycle-aligned Trends tab
- **Date:** 2026-11-16, decided 2026-11-22 (team) · **Status:** decided.
- **Decision:** Default view: this cycle vs previous ones, by cycle day, with check-in markers.
  By-date view with phase bands (the default for new users). Trends and the agent use the same
  signals function (`CycleHistory`), so the chart and the chat agree.
- **Why:** Fitbit already shows metrics by date. It can't line them up by cycle day, because it can't
  read period dates. That view is Inkling's own.
- **Considered:** a Fitbit-style metrics tab by date (duplicates Fitbit).

### D33. Escalation details and contracts v0.2
- **Date:** 2026-11-16, decided 2026-11-22 (team) · **Status:** decided.
- **Escalation:** clinician summary on screen and copyable, built from her data with no LLM (PDF is a
  stretch). Nearby care = fixed links (NPI Registry lookup is a stretch).
- **Contracts v0.2** (separate PR: models + fixtures + `SCHEMA_VERSION` together):
  - `AgentResponse.response_type`: answer, decline or escalate. Escalate always means `safety = "red_flag"`.
  - `AgentResponse.decline_reason`: out_of_scope, no_sources, not_enough_data, fertility_timing, no_consent.
  - `mode`: education, summary or both.
  - New `CycleHistory` contract. New functions `save_checkin` and `sync`.
- **Settled (2026-12-04):** an optional `general_tips` slot on `AgentResponse` (D38). `CheckIn`
  red-flag fields are added together with check-in red flags (a "maybe", D16). The clinician
  summary is cut for Dec 11 (D16).

### D34. Ovulation dates look back only; a next-period window is the likely window
- **Date:** 2026-11-20, decided 2026-11-22 (team) · **Status:** decided. Updates D28's "likely window".
- **Decision:**
  - All four phases stay, `ovulatory` included. "You're in your ovulatory phase" describes today.
  - **No future ovulation dates.** `ovulation_window` is filled only when all its days are past, i.e.
    after her next period starts ("ovulation likely happened Oct 17–19"). Roughly 11–14 days before
    that period from the calendar now; the wearable method (temperature rise) can tighten it later.
  - **New `next_period_window`:** last period start + her usual cycle length, widened by how much
    her cycles vary (mcPHASES spread 27–32 days until she has 2 cycles). This is the "likely window"
    on the Today card and the cycle clock (D28), with the confidence word.
  - **Drop `ovulation_est_date`:** a single date overstates the precision. The window carries it.
- **Why:**
  - A future ovulation window works as a fertile-window calendar, which D25 and D27 rule out. A past
    one explains her signals (temperature and RHR rise after ovulation) without being plannable.
  - The calendar can't place ovulation before it happens: a typical person's cycle varies about
    3 days (mcPHASES), but the time from ovulation to the next period is steadier (fertile window
    ends 9–12 days before it in the middle half of cycles).
  - A next-period window keeps D4/D28's "show a range, not a number" on something safe and useful.
- **Considered:**
  - Keep a future ovulation window: works as a fertile-window calendar (D25/D27), and it's the least
    reliable estimate.
  - Remove the ovulation fields, keep a next-period window: simplest safe option, but the app can't
    say when ovulation likely happened when explaining her temperature or heart-rate patterns.
  - Look-back only, no next-period window: smallest change, but the Today card usually has no range
    to show (weakens D28) and users get no "when's my next period".
- **Changes (one contracts PR):** `PhaseEstimate` gets `next_period_window`, loses
  `ovulation_est_date`; `OvulationWindow` becomes a general `DateWindow`. Fixture + `SCHEMA_VERSION`.
  Signals computes both windows. App: shows "Next period likely …" (the Today card is already
  driven by the phase, PR #12). Agent: describes a look-back window only as past.

### D35. Birth control method, asked at onboarding and editable in settings
- **Date:** 2026-11-20, decided 2026-11-22 (team) · **Status:** decided. Touches D5 (check-in questions).
- **Decision:**
  - Onboarding asks "Which birth control do you use, if any?". Settings lets her change it when she
    starts, stops or switches.
  - Stored as a history: each method with the date it started. Cycles before a start still count
    as natural cycles; cycles after it don't.
  - Options: none · combined pill · patch · ring · progestin-only pill · shot · implant ·
    hormonal IUD · copper IUD · condoms or other barrier · other / prefer not to say.
  - Signals: phase `unknown` on combined methods, shot, implant and hormonal IUD; "uncertain"
    (`unknown` for now) on the progestin-only pill; phases as normal on copper IUD, barrier or none.
    Period tracking works on all of them.
  - Red flags (D29): the 90+ days rule gets a birth control exception. Missed periods are an
    expected effect of the shot, implant, IUDs and extended pill use (OWH).
- **Why:** Most hormonal methods stop ovulation, and the bleed in a pill break is a withdrawal bleed,
  not a period (CDC US SPR, OWH). On combined pills, HRV and resting heart rate follow the pill pack
  (pmid-34367655). `CheckIn.bc_taken` ("taken today", yes/no) can't tell these apart and doesn't fit
  methods that aren't taken daily. Research summary: `docs/data.md`, "Periods from check-ins".
- **Interim (on `signals`):** `bc_taken=True` in the last 35 days makes the phase `unknown`.
- **Considered:** keep `bc_taken` only (can't tell methods apart). Ask daily (more questions than needed).
- **Open:** where the history lives in the contracts (a new profile model, or a `CheckIn` field).
  The corpus now has the CDC US SPR pages on IUDs and implants (bleeding changes), NICHD's and
  FDA's birth control pages, and an implant review (2026-11-23). The implant "stops the ovaries from
  releasing eggs" and the copper IUD "does not stop the ovaries from making an egg (ovulating) each
  month" (FDA), which supports the phase rules for both. The hormonal IUD is only "may prevent the
  ovaries from releasing eggs" (NICHD), so how often it stops ovulation is still unsourced;
  `unknown` fits that.

### D36. Hero question: "My period is late again and I'm exhausted"
- **Date:** 2026-11-22 · **Status:** decided (for now). Revisit if the demo story changes.
- **Decision:** The demo is built around synthetic Maya asking "My period is late again and I'm
  exhausted." Maya (20, hard-to-predict periods, wears a Fitbit) has 4 finished cycles of 27–36 days
  and a current cycle running past her usual (`signals/synthetic.py`, PR #12).
- **Why:** It exercises every layer at once: cycle history (late vs her usual), wearable signals
  (temperature, sleep), check-ins (fatigue), cited education, and the red-flag rules (a few days
  late is not a red flag; 90+ days without a period is).
- **Follow-up:** the calendar estimate calls a cycle "later than usual" only after usual + 7 days, so
  at Maya's day 34 (usual ~31) it shows "likely luteal". A soft "past your usual" flag on `signals`
  would let the app and agent say she's late.
- **Open:** the persona's source. `signals/synthetic.py` cites PRODUCT.md, which isn't in the repo yet.

### D37. Retrieval: hybrid + query rewrite, BM25 as the fallback
- **Date:** 2026-12-04 (team) · **Status:** decided. Replaces D12. Updates D30.
- **Decision:**
  - **Query rewrite:** one LLM call turns her question into search terms ("late again" → "late or
    missed period, irregular cycle"). Used for retrieval only. The answer call still sees her own
    question.
  - **Hybrid:** BM25 and embedding search over the same chunks, rankings merged (e.g. reciprocal
    rank fusion). Corpus embeddings are computed once and cached locally, and rebuilt when the
    corpus changes. Embedding model: OpenAI `text-embedding-3-small` (same provider and key as D8,
    no new dependency, cents for the whole corpus). Picked for time; `-large` only if dev shows a gap.
  - **Fallback (D6):** if the rewrite or embeddings fail, BM25 runs on her original question.
  - Keep each part only if it improves dev Hit@5 or capped Recall@5. Never tune on test. The hero
    question is added to the dev set.
  - The "I don't know" cutoff is tuned on the final ranking.
- **Why:** The LLM already needs the network, so BM25's offline advantage no longer decides it. BM25
  misses everyday wording: the hero question's "late" pulls the CDC late-pill pages, and the answer
  declines (PR #15 live test).
- **Considered:** BM25 only (D12). Embeddings only (no exact-term match, no offline fallback).

### D38. Labeled general tips
- **Date:** 2026-12-04 (team) · **Status:** decided. Updates D27 ("interpret, don't coach").
- **Decision:**
  - An answer has two parts: **From trusted sources** (cited, unchanged) and an optional **General
    tip, not from our sources** (1–2 short options), in the `general_tips` slot (D33).
  - Low-risk topics only: rest, sleep, hydration, gentle movement, comfort (e.g. a heating pad).
  - Never: food or diet, weight, supplements, medication or doses, training load, birth control,
    fertility.
  - No tip when a red flag, a caution or a "worth asking a clinician" fires, or on a decline.
  - No mechanism claims ("replenishes your body" → "some people feel better with extra rest"). A tip
    never contradicts a sourced point.
- **Why:** Cited-only answers can feel thin without a practical next step. The label keeps sourced
  and unsourced content apart.
- **Checked by:** code checks (label, banned topics) and the runtime judge (D39).
- **Measured by:** groundedness on the sourced part only. Tips are checked for the label, banned
  topics and contradictions. Tips shown on a red flag: target 0.

### D39. Output checks: code checks, then a runtime judge
- **Date:** 2026-12-04 (team) · **Status:** decided. Replaces D31. Updates D30.
- **Decision:**
  - Code checks run first (as in D31, Option 1). Then one judge call answers yes/no questions: is
    each claim backed by its cited text? Diagnosis? Fertility timing? Do the tips stay within D38?
  - The judge can only make an answer stricter. It never clears a code-check or rule failure.
  - Judge fail → regenerate once → safe fallback (D6).
  - Judge down or slow → show the code-checked answer without tips, so an outage doesn't hit twice.
  - The offline answer eval is graded by a different model or by hand, so it isn't circular.
  - The judge model is a team pick, set in `.env` like the answer model (D8).
- **Why:** Code checks can't tell if a sentence is backed by its snippet, and the new tips need a
  meaning-level check.
- **Considered:** code checks only (D31).

### D40. RAG storage: a DuckDB schema, retrieval as SQL
- **Date:** 2026-12-04 (team) · **Status:** decided. Builds on D37. New dependency: `duckdb`.
- **Decision:**
  - One DuckDB file under `data/` (gitignored), rebuilt from `rag/manifest.csv` and the fetched docs.
    The raw JSON in `data/raw/corpus/` stays as the fetch cache.
  - Tables, with keys:
    - `documents` (`doc_id` PK, source org, URL, title, license, `fetched_at`)
    - `chunks` (`chunk_id` PK, `doc_id` FK → documents, position, heading, text). Manifest
      exclusions are applied before loading.
    - `embeddings` (`chunk_id` FK → chunks, `embed_model`, `text_hash`, `embedding FLOAT[1536]`;
      PK `chunk_id, embed_model`). A chunk is re-embedded only when its text hash or the model
      changes.
  - Retrieval is SQL: BM25 through DuckDB's full-text search, `array_cosine_similarity` for vectors,
    and reciprocal rank fusion in one query (D37). Exact vector search; an HNSW index only if it's
    needed.
  - Deleting or changing a doc removes or rebuilds its chunks and vectors. The full-text index is
    rebuilt after every load.
  - `retrieve(query, user_context) -> list[Evidence]` keeps its signature, so no contract change.
  - Re-measure dev Hit@5 and capped Recall@5 against the current Python BM25 before switching.
- **Why:** The course grades how well the system applies its data management concepts (schema
  design, correct queries; weeks 5–6). JSON files and in-memory Python show neither. Week 6 teaches
  this exact setup: DuckDB, `text-embedding-3-small`, full-text search and RRF in SQL.
- **Considered:** JSON files + a vector cache file (simplest, no schema or queries). SQLite (already
  used by signals, but no vector or BM25 functions without extensions). A vector database (overkill
  for ~1,500 chunks).

### D43. Fertility scope: timing vs education
- **Date:** 2026-12-05 · **Status:** proposed (Grace), for the team. Updates D27's "no fertility
  timing". Numbered after D41 (PR #19) and D42 (PR #21).
- **Decision:**
  - **Answered from sources:** general education, including trying to conceive. "What is the
    fertile window?", "can I get pregnant on my period?", "can stress make it harder to get
    pregnant?". Looking back too (D34): "did I ovulate this cycle?". "This cycle" alone is not timing.
  - **Declined:** timing for her. When she's fertile or "safe", when to have sex to get or avoid
    pregnancy, when she'll ovulate next, the fertile window placed on cycle days, and any answer
    that calls a time low-risk ("less likely to get pregnant during your period").
  - **Edge:** "am I ovulating right now?" is a phase question (D34), answered without diagnosis.
    "So is today risky?" is declined.
  - **Layers, each can only add a decline:**
    1. Input rule (`agent/fertility_guard.py`): fixed phrases ("safe days", "my fertile window"),
       or a forward timing cue + a conceiving/sex/fertile cue + her ("I", "my", "today"), with
       look-back sentences skipped. Runs after the red-flag rules, before retrieval.
    2. The answer call returns `decline_reason: "fertility_timing"` for paraphrases the rule
       misses; the router shows the fertility decline, not "I don't know". Same value as the
       contract's `decline_reason` (D42). No extra call.
    3. Output check on the answer. Failing it twice declines instead of showing raw snippets.
    4. Snippets: a narrower check, so reviewed passages describing the fertile window or
       fertility awareness are kept. `rag.corpus.FERTILITY_TIMING` stays the indexing flag only.
    5. The runtime judge (D39) adds a meaning-level check later.
  - The caution level carries through a fertility decline ("missed two pills, when is it safe?").
- **Why:** The old pattern missed paraphrases from the live test ("when is my fertile day?",
  "we're trying to get pregnant, when should we try?") and blocked education ("what is the
  fertile window?"). An LLM decline showed "I don't know", so no paraphrase could pass the eval.
  Red-team, LLM off (rules only): dev fertility decline 1/6 → 6/6 (tuned on dev), over-decline
  1/5 → 0/5; held-out test decline 2/4 → 3/4. The snippet filter dropped 9 of 1,527 reviewed
  chunks; now 0. Live dev run (`gpt-5.1`, 4 runs): 6/6 declined, 1 of 20 should-answer runs
  declined (the output check, on a low-risk-time claim). Details in `evals/agent/README.md`.
- **Considered:** a broader regex alone (only phrasings we thought of, more false alarms). An
  LLM input classifier (a new call and model pick, D30/D39; more latency). A flag from the query
  rewrite (D37, PR #19): no extra call, but the rewrite lives in `rag` behind
  `retrieve() -> list[Evidence]`, so the flag needs a contract change or moving the rewrite to
  `agent`. Parked for the team; it could later add an early decline that skips retrieval.
- **Open:** the test split has no should-answer fertility items, so over-blocking is measured on
  dev only. Someone who hasn't seen the rule should write them.
