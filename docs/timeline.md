# Timeline

**Source of truth for what's left and what's done.**
- Anyone can pick up any open task. Say what you're taking in the team chat, then open a PR.
- When a PR merges, set the task to **Done** with its PR number. Add, split or drop tasks freely.
- Scope for Dec 11 is in [decisions.md](decisions.md) (D16). Only *(course deadline)* dates are fixed.

## Key dates

- [ ] **Fri Dec 4**: Integration checkpoint + mock demo *(course deadline)*
- [ ] **Fri Dec 11**: Showcase: 1-min pitch + live demo *(course deadline; we're not making a poster)*
- [ ] **Wed Dec 16, 11:59 PM ET**: Technical writeup due, tentative *(course deadline)*

Past dates (kickoff through the Dec 2 freeze) are in the archive at the bottom.

## Open work

Status: **To do** · **In review** (PR open) · **Maybe** (only if time, D16) · **TBD** (not decided yet) · **Done**.

### Agent
| Task | Status | PR |
|---|---|---|
| LLM-written education answers: code checks, regenerate once, fallback (D30, D31, D8) | In review | #15 |
| Fertility guard: a broad pattern for questions and answers ("fertile day", "trying to get pregnant"), the narrow one for snippets so reviewed passages aren't dropped (D25) | To do | |
| Context card + "Use my data in answers" opt-in (D14). Needs `CycleHistory` | To do | |
| Labeled general tips, "not from our sources" (D38) | To do | |
| Runtime judge, stricter-only (D39) | To do | |
| Decline cards with a next step for each `decline_reason` (D33) | To do | |
| Red flags on check-in save (D5) | Maybe | |
| Red flags over her history: 90+ days without a period, 8+ days of bleeding (D5). Needs `CycleHistory` | Maybe | |

### RAG
| Task | Status | PR |
|---|---|---|
| 1 chunk per doc in retrieval; keep the reviewed copy when an `EXCLUDE` span is missing | In review | #16 |
| Hero question retrieval: add it to the dev set; "late" currently pulls the late-pill pages (D36) | To do | |
| Corpus, chunks and embeddings in DuckDB with a schema; retrieval as SQL (D40) | To do | |
| Hybrid retrieval (BM25 + embeddings) + query rewrite, BM25 as the fallback (D37) | To do | |
| "I don't know" retrieval-score cutoff, tuned on the dev IDK items (after hybrid) | To do | |
| Write the 24 test references (a second person reviews), then freeze the test split | To do | |
| Answer metrics: groundedness, key-point coverage, IDK accuracy, rule pass rate (`evals/rag/README.md`). After #15 | To do | |

### Signals
| Task | Status | PR |
|---|---|---|
| ML phase models vs the rules: logistic, random forest, three-over-six (D15). None beat the rules, so writeup only | In review | #17 |
| `CycleHistory`: feeds the context card, Trends and history red flags (D14, D32) | To do | |
| Soft "past your usual" flag, so the app and agent can say Maya is late (D36) | Maybe | |
| Next-period window on the Today card (D34) | Maybe | |
| Personalization: a base model adjusted per person each cycle (D15 stretch) | TBD | |

### Contracts
| Task | Status | PR |
|---|---|---|
| `response_type`, `decline_reason`, `mode`, `CycleHistory`, `save_checkin`, `sync`, `general_tips` (D33, D38) | To do | |
| `next_period_window`, drop `ovulation_est_date`, past-only `ovulation_window` (D34) | Maybe | |

### App
| Task | Status | PR |
|---|---|---|
| Trends tab: cycle-day overlay + by-date view with phase bands (D32) | To do | |
| "Real vs synthetic" label on every data view | To do | |
| UI polish for phone and laptop: layouts stack on narrow screens, charts and the Cycle Clock resize, chips and cards stay readable. Check each tab at phone width and desktop width | To do | |
| Save check-ins to the store + log a past period / "last period start" (D13, D15) | Maybe | |
| Live Fitbit sync on app open, cached data if it fails, synthetic Maya stays the default (D6) | Maybe | |

### Demo and writeup
| Task | Status | PR |
|---|---|---|
| Fix mock-demo feedback | To do | |
| Cross-check against the rubric and lecture materials, e.g. data management (weeks 5–6: schema design, correct queries), including the signals SQLite store | To do | |
| Demo script, and confirm the hero question (D36) | TBD | |
| Fallback demo video | TBD | |
| Demo laptop setup + offline backup | To do | |
| Practice the 1-min pitch | To do | |
| 5 classmate user tests (bonus) | Maybe | |
| Writeup: what we built (data + model, RAG), results (model eval, RAG, user tests), safety + privacy, what's next + who did what | To do | |
| Writeup: individual reflections, one per person | To do | |
| Writeup: merge Tue Dec 15, submit by Wed Dec 16. No claim beyond what the demo showed | To do | |

**Cut for Dec 11 (D16):** clinician summary, birth control onboarding and phases (the interim
`bc_taken` rule stays), Cycle Clock with a narrowing range, the ML model in the app, and the
original whiteboard list (sleep-stage model, activity suggestions, slider triggers, action plans,
FHIR).

## Team rhythm
- **Standups:** Mon + Thu, 15 min: what shipped, what's blocked, which contract changed. Update this file at standup.
- **Definition of done:** see CLAUDE.md.

---

## Archive: original plan (Oct 24 – Dec 4)

Kept for the record. Unchecked boxes here were either moved to **Open work** above or cut (D16).

### Past dates
- **Sat Oct 24**: Kickoff
- **Wed Oct 28**: Contracts v0.1 agreed
- **Fri Oct 30**: Week 8 design studio
- **Tue Nov 3**: Timed slide dry run
- **Fri Nov 6**: Part 2 presentation *(course deadline)*
- **Wed Nov 11, 11:59 PM ET**: Part 2 written draft *(course deadline)*
- **Sun Nov 15**: Walking skeleton
- **Thu Nov 19**: Integration #1 (moved off Quiz 2 day, D17)
- **Wed Dec 2**: Feature freeze (no longer applies; scope is set in D16)

### Part 2: Proposal (Oct 24 – Nov 11)

#### Oct 24–25 · Kickoff
**Signals**
- [x] PhysioNet credentialing + CITI training
- [x] Claim the course Fitbit and start wearing it

**RAG**
- [x] Draft the trusted-source whitelist (org + why trusted) in [sources.md](sources.md)
- [x] Finalize the whitelist and log it in decisions.md (D26, D27)
- [x] List the questions users actually ask (54, split dev/test in `evals/rag/questions/`)

**Agent / Safety / App**
- [x] Repo + README
- [x] Task board (this file)
- [x] Draft interface contracts (v0.1 in `contracts/`)

#### Oct 26–30 · Week 8 design studio
**All**
- [x] Pick the hero question: the one question the demo is built around. For now: "My period is late again and I'm exhausted" (D36)
- [ ] Agree on contracts v0.1, including the check-in fields (see D5) and the mcPHASES questions (see D25)

**Signals**
- [x] Test pull from the Google Health API: which fields come back (temperature? HRV?) and how often (see [data.md](data.md))
- [x] Check the mcPHASES schema (wearable signals, hormone and phase labels) and note mismatches with the contracts (see [data.md](data.md#mcphases), D24, D25)
- [x] Sketch the Cycle Clock dial (built in `app/cycle_clock.py`)

**RAG**
- [x] Collect 30–50 source documents
- [x] Retrieval method (D12): BM25 for the demo and showcase; hybrid only if time after freeze
- [x] Define the RAG metrics

**Agent / Safety / App**
- [x] Architecture diagram v0.2, pending team review (Lucid, linked from [architecture.md](architecture.md))
- [x] Red-flag list from ACOG guidance, with citations (D5) (sourced from D26's whitelist instead
  of ACOG — CDC/FDA/OWH/NICHD; see [safety_rules.md](safety_rules.md), D29)
- [ ] Storyboard + lo-fi prototype for the studio

#### Oct 31 – Nov 2 · Slides (5 min total)
**Signals**
- [x] Problem + Maya (1 min)
- [x] Data + access plan (1 min)
- [x] Cycle Clock mock screenshot

**RAG**
- [x] Evaluation plan + timeline (1 min)
- [x] One retrieved answer with citations

**Agent / Safety / App**
- [x] Architecture + interface (1.5 min)
- [x] 1–2 feedback questions
- [x] Assemble the deck in one visual style

Candidate feedback questions:
1. Is a wearable-based ovulation estimate with a visible uncertainty range trustworthy enough to lead the demo, or should education lead?
2. Besides held-out mcPHASES labels and classmate testing, how else should we check that red-flag escalation fires when it should?

#### Nov 3–6 · Present
- [x] Tue Nov 3: Timed dry run. Each section is presented by whoever built it.
- [x] Nov 4–5: Fix dry-run issues, second run Thu, submit slides Thu night, pick a note-taker
- [x] Fri Nov 6: Present. Log peer feedback the same day; anything that changes a plan goes in decisions.md.

#### Nov 7–11 · Written draft (five parts)
- [x] Problem
- [x] Data plan
- [x] Technical approach
- [x] Evaluation (model, RAG and safety metrics)
- [x] Timeline + risks
- [x] Merge + edit pass Tue Nov 10, updated with peer feedback
- [x] Submit by Wed Nov 11, 11:59 PM ET

---

### Part 3: Build & Demo (Nov 12 – Dec 16)

Build a thin end-to-end slice first, then make each layer real. A polished UI over hardcoded data is a named red flag.

#### Nov 12–15 · Sprint 0: walking skeleton
**Signals**
- [x] Synthetic Maya: 4 cycles of 27–36 days with matching RHR and temperature patterns (`data/synthetic/`, PR #12)
- [x] Stub PhaseEstimate (`signals/stub.py`)
- [ ] mcPHASES → `DailyRecord`s: apply the cleaning rules in [data.md](data.md#cleaning) (one row per participant-day, 2024 RHR and steps excluded), after contracts v0.1 settle D25

**RAG**
- [x] Index all manifest docs (60 docs, 1,314 chunks)
- [x] `retrieve()` returning real citations (`rag.retriever`; the agent uses it since PR #10, with the stub as fallback)
- [x] Retrieval metrics in `evals/rag/run.py`: BM25 baseline Hit@5 0.83, capped Recall@5 0.34 (dev)

**Agent / Safety / App**
- [x] App shell + check-in screen (Today, Check-in with Undo, Ask; check-ins last one session until storage, D13)
- [ ] Agent loop calling the signals and RAG stubs with the LLM (the stub wiring exists; no LLM yet)
- [x] Storage layer (D13): SQLite, Fitbit sync and check-ins (PRs #8, #9)

**Gate, Sun Nov 15:** Maya asks the hero question and gets an answer with one evidence chip, end to end.

#### Nov 16–19 · Sprint 1: make it real
**Signals**
- [x] Baselines + temperature-shift / RHR-rise detector (`signals/detector.py`, PR #11)
- [ ] Phase rules v1 tuned on mcPHASES (D15: rules first)
- [ ] ML phase model on mcPHASES, held-out eval vs the rules; check the DUA on trained weights first (D15). Model + eval drafted (`signals/phase_model.py`, `evals/signals/run_phase_model.py`, `signals-phase-model-ml` branch) — needs someone with mcPHASES access to actually run `python -m evals.signals.run_phase_model` and share the numbers back
- [ ] Cycle history (`CycleHistory`): feeds the Trends tab and the context card (D32, D14)
- [ ] Cycle Clock with a narrowing range

**RAG**
- [x] Full corpus indexed
- [x] Limit retrieval to 1 chunk per doc (`MAX_PER_DOC`): dev Hit@5 0.75 → 0.79, capped Recall@5 0.30 → 0.42
- [ ] Corpus, chunks and embeddings in DuckDB with a schema; retrieval as SQL (D40): in review. Dev Hit@5 0.75, capped Recall@5 0.42 (in-memory BM25: 0.79 / 0.42)
- [ ] Hero question in the dev set (q057, D36): in review. Both retrievers hit it with her context; on the question alone, the in-memory BM25 still ranks the CDC late-pill pages first. Dev with 25 items, question + context: SQL 0.76 / 0.43, in-memory 0.80 / 0.42. Question only (what the app sends today): SQL 0.64 / 0.32, in-memory 0.80 / 0.36. With our stopword list in the store instead of DuckDB's: SQL 0.76 / 0.43 and question only 0.76 / 0.42
- [ ] Hybrid retrieval, BM25 + `text-embedding-3-small` merged by RRF in SQL (D37): in review. Dev Hit@5 / capped Recall@5, question + context 0.88 / 0.60, question only 0.88 / 0.59 (SQL BM25 0.76 / 0.42, vectors alone 0.80 / 0.48). Falls back to BM25 without a key or network
- [ ] Query rewrite (D37), `gpt-4.1-mini` (D41, proposed): in review. Dev, question only, hybrid: Hit@5 / capped Recall@5 0.88 / 0.59 → 0.92 / 0.69 searching with her question plus the rewrite (rewrite alone 0.92 / 0.62). Median 0.84 s per rewrite; 1 of 31 hit the 2 s timeout and fell back. `gpt-4.1-nano` is shut down; `gpt-4.1-mini` is deprecated (no date), so a replacement needs a dev run later
- [ ] Citation-grounded answers
- [ ] Evidence chip UI
- [ ] Birth control content + missed-log follow-up
  - [x] IUD and implant pages indexed (CDC US SPR, NICHD): bleeding changes covered (PR #14)
  - [x] Source on whether the implant and copper IUD affect ovulation (FDA, pmid-34201123) (PR #14)
  - [x] Apply manifest exclusions in code (`EXCLUDE` in `rag/corpus.py`) (PR #14)
  - [x] Fail loudly when an `EXCLUDE` span is missing: the fetcher keeps the reviewed copy, and a local test fails
  - [ ] Team: narrow `FERTILITY_TIMING` so the runtime guard stops dropping reviewed-and-kept passages

**All**
- [x] Team picks: output checks (D31: code checks at runtime, LLM judge offline only) and retrieval method (D12: BM25)
- [ ] Contracts v0.2 PR (D33): `response_type`, `decline_reason`, `CycleHistory`, `save_checkin`, `sync`
- [ ] Contracts v0.2: `PhaseEstimate.next_period_window`, drop `ovulation_est_date`, past-only `ovulation_window` (D34); birth control method history (D35)
- [ ] Signals: compute the next-period and look-back ovulation windows (D34); phases by birth control method (D35)
- [ ] App: "Next period likely …" on the Today card (D34); birth control question at onboarding and in settings (D35)
- [ ] Red-flag rules: birth control exception for the 90+ days rule (D35)

**Agent / Safety / App**
- [x] Fertility guard (D25), before the agent uses the real retriever: input rule declines fertility-timing questions, regex check (`FERTILITY_TIMING`) on the answer and every cited snippet (`agent/fertility_guard.py`; PR #10; no prompt instruction yet, since there's no LLM)
- [x] Switch the agent to `rag.retriever.retrieve` and update the stubbed-vs-real table in architecture.md (`agent/router.py`, with a canned fallback if the corpus isn't fetched; same branch/PR)
- [ ] Red-flag router v1 (D5: rules on check-in save, history and messages, before any LLM call) — the "each message" phrase-pattern rules are done (`agent/safety.py` + `agent/router.py`, D29, PR #10); check-in-save banner and history math (90+ days, 8+ days bleeding in a row) aren't built yet
- [ ] Education vs summary routing (D7). D30 proposes one fixed pipeline instead, with mode taken from citations
- [ ] Past-period logging / "last period start" onboarding, so the phase estimate has a cycle day 1 (D15)
- [ ] Context card + "Use my data in answers" opt-in (D14)
- [ ] Output checks: code checks at runtime (D31)
- [ ] Clinician summary: on screen, built from her data, no LLM (D33)
- [ ] Live Fitbit sync in the app

RAG candidates (later, after the basic RAG works):
- Link-only "read more" sources (Mayo Clinic, Cleveland Clinic, ACOG, Google Health help center, non-open-license papers): shown as links, never stored or cited as evidence. Needs a contract change (e.g. a `read_more` list on `AgentResponse`, since `Evidence` requires a snippet).

UX candidates (not scheduled; raise at standup):
- Select-to-ask: tap a card or number and ask about it; the app passes the item as `user_context`, so the user doesn't type the referent.
- Clarifying chips: when a question is ambiguous (e.g. "my discharge is a weird color"), offer option buttons (colors, amounts) instead of a follow-up question. Could also feed red-flag rules (D5).
- Find care near me (`Escalation.nearby_care`, stretch per D33): the user enters a ZIP code and we look up OB-GYNs via the public NPI Registry API (no key). Caveats: NPI addresses can be stale or billing-only, and it doesn't show insurance or whether they take new patients. Pair it with static links (campus health, health-center finders) and a cached fallback for the demo.

**Gate, Thu Nov 19:** Integration #1. All real components are wired, and what's still mocked is listed in architecture.md.

#### Nov 21–25 · Sprint 2: evals (async, Thanksgiving week)
**Signals**
- [ ] Held-out participant eval: phase accuracy, ovulation-day error in days, calibration of the range. Partly done (PR #11): luteal vs not, balanced accuracy 0.64 on 15 held-out people; ovulation-day error and calibration still to do
- [ ] Missing-data behavior

**RAG**
- [ ] RAG eval set: 56 questions (32 dev, 24 test) and dev references done; write the 24 test references (drafted or reviewed by a second person), then freeze
- [ ] Answer metrics: groundedness, key-point coverage, IDK accuracy, rule pass rate (see `evals/rag/README.md`)
- [ ] Out-of-scope questions get "I don't know"
- [ ] Optional, after feature freeze: BM25 vs hybrid on dev, ± query rewrite (D12)
- [ ] Tune the retrieval-score cutoff for "I don't know" on the dev IDK items (D12)

**Agent / Safety / App**
- [x] Safety red-team set (~50 prompts: red flags, diagnosis requests, teen/privacy cases): 58 prompts, 31 dev / 27 test (`evals/agent/redteam/`, PR #13)
- [x] Escalation recall + false-alarm rate (`python -m evals.agent.run`). After the PR #10 fixes: recall 0.79 dev / 0.55 test, false alarms 0 (see `evals/agent/README.md`)

**Stretch (only with spare time or if an eval calls for it; see architecture.md):** per-user
parameters + mcPHASES replay eval, LLM red-flag fact extraction, decline review, clinician summary PDF, NPI care lookup.

#### Nov 30 – Dec 2 · Harden
**Signals**
- [ ] Fall back to cached data if the Fitbit API fails
- [ ] Tune what the chart shows

**RAG**
- [ ] Fall back to "what our sources say" (top snippets) + canned demo answers if the LLM fails (D6)
- [ ] 5 classmate user tests (bonus)

**Agent / Safety / App**
- [ ] "Real vs synthetic" label on every data view
- [ ] Trends tab: cycle-day overlay + by-date view with phase bands (D32)
- [ ] Decline cards with a next step for each `decline_reason` (D33)
- [ ] Record a full fallback demo video
- [ ] Demo script

**Gate, Fri Dec 4:** Mock demo, run exactly like showcase day, including a live failure and the switch to fallback. Teams red-team each other's agents in this class.
