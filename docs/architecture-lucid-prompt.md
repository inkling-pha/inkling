# Brief: draw the Inkling architecture v0.2 in Lucid

Paste this whole file into Claude with the Lucid connector enabled.

## What to make

One Lucidchart flowchart, left to right, titled **"Inkling architecture v0.2 (draft for team review)"**.

- Five horizontal swimlanes, top to bottom: **Offline (build & evaluate)**, **Signals**, **RAG**, **Agent**, **App**.
- A legend box in the top-right corner (see "Status encoding").
- Footer text: "Draft v0.2 for team review, not final. Solid = proposed, dashed = team choice, grey dotted = stretch, amber note = still open."
- Put the contract name on each cross-lane arrow (in `code` style if possible).
- Keep labels short (≤ 6 words per box). Details go in a small note under a box only where listed below.

Inkling is a course project: a cycle-awareness app for young women using Fitbit data and trusted
health sources. It is not a medical device. Don't add components that aren't listed here.

## Status encoding (every box and arrow gets one)

| Status | Meaning | Style |
|---|---|---|
| Proposed | Agreed by Grace, pending team | Solid border, normal fill |
| Team choice | Options the team must pick between | **Dashed** border, light yellow fill; box lists the options ("Option 1 / Option 2") |
| Stretch | Only if time or evals call for it | **Grey dotted** border, grey text |
| Still open | Not decided yet | **Amber sticky note** attached to the box it affects |

## Lane 1: Offline (build & evaluate)

| Box | Status | Note under box |
|---|---|---|
| mcPHASES (local only) | Proposed | "restricted DUA; never reaches an LLM" |
| Tune + evaluate phase rules | Proposed | |
| Phase parameters + calibration table | Proposed | "aggregates only, committable" |
| ML phase model | Stretch | "only if it beats rules on held-out" |
| Personalization replay eval | Stretch | |
| Eval sets: signals / rag / agent | Proposed | "test split never feeds back" |

Arrows: mcPHASES → Tune + evaluate → Phase parameters. Phase parameters → (down to Signals lane)
"Phase estimator". Eval sets ← dashed grey "measures" arrows from Phase estimator, Retriever, and the
Agent pipeline (evaluation flows *from* runtime components into evals, not back).

## Lane 2: Signals

| Box | Status | Note |
|---|---|---|
| Fitbit (Google Health API) | Proposed | "read-only; periods are write-only" |
| Raw JSON cache `data/raw/fitbit/` | Proposed | "re-parse source + API-down fallback" |
| Sync + parse | Proposed | |
| SQLite store (check-ins, DailyRecords) | Proposed | |
| Phase estimator v1 (rules + calendar fallback) | Proposed | "anchored on check-in period starts" |
| Per-user parameters | Stretch | |
| Cycle history | Proposed | "same function feeds Trends + agent" |

Arrows: Fitbit → Raw cache → Sync + parse → SQLite store. SQLite store → Phase estimator → Cycle history.
App "Check-in" → SQLite store, labeled `save_checkin` (**draw this arrow clearly: check-ins are what
anchor cycle day 1**). Phase estimator → Agent "Context card" labeled `PhaseEstimate`. Cycle history →
Agent "Context card" labeled `CycleHistory`. Cycle history → App "Trends" labeled `CycleHistory`.
Phase estimator → App "Today" labeled `PhaseEstimate`.

## Lane 3: RAG

| Box | Status | Note |
|---|---|---|
| Trusted corpus (60 docs, 1,314 chunks) | Proposed | "US gov + open-access papers (D26)" |
| Retriever | **Team choice** | Box text: "Retrieval method: A BM25 (current) / B Embeddings / C Hybrid" |
| Query rewrite | Stretch | |

Amber note on Retriever: "D12 embedding model open (only if B or C)".
Arrows: Corpus → Retriever. Retriever → Agent step 4 labeled `Evidence`. Query rewrite (grey dotted) → Retriever.

## Lane 4: Agent (the question pipeline, numbered, left to right)

Draw as a chain of numbered boxes:

1. **Red-flag rules** (Proposed). Note: "rules decide; LLM can never clear a hit". Amber note: "D5 rule list + check-in fields open". Branch arrow up/right: "hit" → **Escalation (template, no LLM)** → App "Ask".
2. **Fertility input rule** (Proposed). Branch: "hit" → "Decline (fertility_timing)" → App "Ask".
3. **Context card** (Proposed). Note: "opt-in; facts computed in code, with ids".
4. **Retrieve** (Proposed), fed by the RAG Retriever.
5. **One LLM call → JSON** (Proposed). Note: "answer/decline + cited chunk ids + fact ids". Amber note: "D8 model open".
6. **Output checks** (**Team choice**). Box text: "Option 1: code checks / Option 2: code checks + LLM judge". Note: "stricter only; fail → regenerate once → safe fallback".
7. **Mode derived from citations** (Proposed). Note: "education / summary / both".

Also in this lane, off to the side:
- **LLM red-flag fact extraction** (Stretch), grey dotted arrow into step 1, labeled "can only add a hit".
- **Decline review** (Stretch), grey dotted, attached to step 6.
- **Fallback: "what our sources say"** (Proposed), arrow from step 5 labeled "LLM down".

Step 7 → App "Ask" labeled `AgentResponse`.

Also: the App "Check-in" save → step 1's rules (a separate arrow labeled "rules on save"), and the rules → App "Today" banner.
Red-flag rules also read the SQLite store (arrow labeled "history rules: 90+ days, long bleeding").

## Lane 5: App (Streamlit)

| Box | Status | Note |
|---|---|---|
| Today (Cycle Clock) | Proposed | "red-flag banner shows here" |
| Check-in | Proposed | "saved; past-date + last-period onboarding; conditional 'soaking hourly?'" |
| Trends (new) | Proposed | "cycle-day overlay default; by-date with phase bands" |
| Ask (chatbot) | Proposed | "data opt-in toggle; decline card with next step" |
| Escalation view | Proposed | "on-screen clinician summary, static care links" |
| Clinician summary PDF | Stretch | |
| NPI care lookup | Stretch | |
| Real / synthetic badge | Proposed | small tag attached to every App box |

Amber notes in this lane: "Chat memory across visits: open (session-only in v1)" on Ask;
"Coaching-tips idea: open" on Ask.

## Final check before finishing

- Every box above appears exactly once, with its status style.
- Exactly two dashed "Team choice" boxes: **Retriever** and **Output checks**.
- Red-flag rules sit **before** the LLM call, and nothing downstream points back into them except
  the stretch "LLM fact extraction" (labeled "can only add a hit").
- No arrow from mcPHASES to anything in the Agent lane or to any LLM.
