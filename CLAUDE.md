# Inkling: working rules

Inkling is a personal health assistant that helps young women understand their menstrual
cycle using Fitbit data and trusted sources. It is a course project and **not a medical device**.

## Safety stance (non-negotiable)
- Never use diagnosis language ("you have PCOS", "you are ovulating", "you are pregnant").
  Describe patterns ("your temperature has been higher than your usual") and add
  "worth asking a clinician" where it fits.
- No fertility timing: ovulation dates only look back ("likely happened Oct 17–19"); never show a
  future ovulation or fertile window (D25, D27, D34).
- Always show uncertainty: an estimate comes with its window/confidence, or says "not enough data yet".
- Red flags (e.g. soaking a pad hourly, severe pain, 90+ days without a period) pause the
  conversation and route to care. Rules decide first; the LLM never overrides a rule.
- Education answers cite the trusted corpus. If nothing relevant is retrieved, say "I don't know".
  The only uncited content allowed is a short general tip in its own section, labeled "not from our
  sources", within D38's limits (low-risk topics, never on a red flag, caution or decline).

## Architecture
- `docs/timeline.md` lists the open work (task, status, PR). Check it to see what's next. Anyone can
  pick up any task; scope for Dec 11 is D16. Only course deadlines are fixed.
- `docs/architecture.md` describes the current design (v0.3). `docs/decisions.md` wins if they disagree.
  If a task depends on an open decision or would change the architecture, stop and propose it to the
  team first rather than implementing.
- `docs/decisions.md` starts with an index of every decision and its status. Anything marked **proposed**,
  **open** or **team choice** isn't settled: don't build on it until the team agrees.
- Layers: `signals/`, `rag/`, `agent/`, `app/`. They talk only through the models in `contracts/models.py`.
- Contracts, fixtures and stubs are a **v0.2 draft** (D42) and will change as we learn what data is accessible.
- Work on whichever layer your task touches. Keep changes to a layer's internals inside that layer.
- **Changing a contract:** update `contracts/models.py`, the matching `contracts/fixtures/*.json`,
  bump `SCHEMA_VERSION`, and add an entry to `docs/decisions.md`, all in the same PR.
- Each layer keeps a `stub.py` with the contract's signature. Real code replaces it behind the same interface.
- Update the stubbed-vs-real table in `docs/architecture.md` when something becomes real.

## Data rules
- `docs/data.md` describes each source's access, structure and quirks. Update it when you learn something.
- Every data view and output is labeled `real` or `synthetic` (the `source` fields in the contracts).
- Never commit mcPHASES/PhysioNet data (the terms forbid redistribution), secrets, or real personal
  health data. Only synthetic fixtures are committable. Raw data goes in `data/raw/` (gitignored).
- Notebooks are committed with outputs stripped (`nbstripout`, checked in CI).

## mcPHASES (PhysioNet restricted-access DUA, see D18)
- Everyone needs their own PhysioNet access. Never pass files around.
- Claude never reads raw files or the mcPHASES notebook (denied in `.claude/settings.json`, plus a Bash
  hook). Claude writes the analysis code, a person runs it, and only schema and aggregates come back
  (counts, % missing, summary stats). Never rows.
- No raw rows go to any LLM API, coding assistants included.
- Public outputs (poster, demo, writeup) show aggregates or synthetic data, never one participant's series.
- Never try to identify anyone. Flag anything that looks identifying so it can be reported to
  PHI-report@physionet.org.

## Definition of done
Merged to main, runs from a clean clone, has at least one test or eval, and the UI labels its data source.

## Commands
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
nbstripout --install                          # once per clone: strip notebook outputs on commit
pytest                                        # all tests
ruff check . && ruff format .                 # lint + format
python -m streamlit run app/streamlit_app.py  # run the app (from repo root)
```

Evals: each layer's eval is `evals/<layer>/run.py`, run as `python -m evals.<layer>.run`. It prints a
JSON dict of metrics (aggregate only, never data rows).

## Style
- Python 3.11+, type hints on public functions, ruff (config in `pyproject.toml`).
- Tests live in `tests/test_<layer>.py`.
- Prefer simple code. Plain functions over classes; no framework unless the team has agreed to it.
- Ask before adding a dependency or framework, and log the choice in `docs/decisions.md`.
- Don't pick or change the LLM, embedding or judge model (D8, D37, D39) on your own. The design
  (not all built yet, see the timeline): retrieval is hybrid BM25 + embeddings with a query rewrite,
  and BM25 alone as the fallback (D37). Output checks are code checks, then a runtime judge that can
  only make answers stricter (D39). Check
  `docs/decisions.md` for what's open.
