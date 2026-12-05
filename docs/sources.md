# Trusted sources

The RAG corpus whitelist (D26). Education answers cite only these; if nothing relevant is
retrieved, the answer is "I don't know". The per-document list lives in `rag/manifest.csv`.

## What we store

We store text only if we're allowed to: US government work (public domain) or an open license.

| Source | Why trusted | License | Covers |
|---|---|---|---|
| **Office on Women's Health** (HHS) | Federal women's-health office, written for a lay audience | Public domain | Cycle, PMS, period problems, PCOS, birth control methods, yeast infections |
| **NICHD** (NIH) | Federal research institute for reproductive health | Public domain | Irregular periods, amenorrhea, PCOS, vaginitis, contraception FAQs |
| **MedlinePlus** (NLM), health-topic pages only | NIH's consumer health site, no ads | Public domain | Menstruation, PMS, period pain, vaginitis |
| **CDC** | Federal public-health agency; sets US contraception guidance (US SPR) | Public domain | Birth control methods, missed pills, heavy bleeding, BV, condoms |
| **FDA** | Federal regulator of menstrual products | Public domain | Tampon safety and toxic shock syndrome |
| **Peer-reviewed papers** (PubMed Central) | Peer-reviewed; meta-analyses and large cohorts preferred | CC BY or CC BY-NC | How wearable signals change across the cycle and with birth control; sleep, mood, stress; exercise; cycle length |
| **Google Health API docs** | Defines how the Fitbit metrics are computed | CC BY 4.0 | What each signal measures (skin temperature, HRV, resting heart rate, sleep) |

Papers must be about the cycle or a signal the app shows. Developer docs explain measurement only,
never health claims.

## What we don't store

- **Fertility-timing content** (D25): OWH's ovulation calculator, fertility pages, and papers built
  to predict ovulation or the fertile window.
- **Copyrighted text:** MedlinePlus Medical Encyclopedia and drug pages, AHA, Mayo Clinic,
  Cleveland Clinic, ACOG, and Google's help center. These may come back later as link-only
  "read more" sources (see the timeline).
- **OpenStax textbooks:** CC BY-NC-SA, and the pages forbid ingestion into LLMs or generative AI.
- **NHS:** openly licensed, but UK guidance. Replaced with US equivalents.
- **Forums, marketing pages, low-quality journals.**

## Rules

- Each document has a `doc_type`: `page`, `research` or `device_docs`.
- Research is phrased as "studies found, on average", never applied to one person as a diagnosis.
- Each paper's manifest row says who was studied (`population`). Answers that cite a paper say so
  and note when it may not fit the user (e.g. a study of medical students only).
- Fertility-review decisions are recorded in the manifest `notes`. Passages to exclude are listed in
  `rag/corpus.py` (`EXCLUDE`, verbatim first and last words) and cut out before chunking. If a
  re-fetched page no longer has a listed passage, the fetcher keeps the old, reviewed copy and
  reports `needs review`, and a local test fails (it skips where no corpus is fetched, as in CI).
  Re-read the new page, update `EXCLUDE`, and fetch again.
- At indexing time, chunks mainly about fertility timing are flagged for review by a person.
- Known limitation: the runtime guard (`agent/fertility_guard.py`) drops any retrieved snippet the
  `FERTILITY_TIMING` regex matches, including passages a person reviewed and kept (e.g. the
  fertility-awareness descriptions). Safe direction, but it can turn those answers into "I don't
  know". Narrowing the regex is proposed for the team.
- Only documents in the manifest are indexed; links found on pages are never followed.

## Store (D40)

- `python -m rag.corpus` fetches into `data/raw/corpus/` (the cache). `python -m rag.store` then
  builds `data/rag.duckdb` from the manifest and the cache, with the exclusions already cut.
  Run it online once per machine: it installs DuckDB's `fts` extension, which retrieval then
  loads offline.
- Re-run `python -m rag.store` after every fetch or manifest change. Nothing checks that the store
  matches the cache, so a stale store keeps answering from the old copy.
- DuckDB's full-text search uses the Porter stemmer and drops digits. Its default English
  stopword list (about 570 words) drops "late", "again", "usually", "last", "first" and "new", which
  everyday questions depend on, so the store uses the in-memory retriever's short list instead
  (`STOPWORDS` in `rag/store.py`). Dev, 25 items, question + context / question only (Hit@5):
  DuckDB's list 0.76 / 0.64, ours 0.76 / 0.76; without stemming 0.72 / 0.72–0.76.
- SQL BM25 now scores dev Hit@5 0.76 / capped Recall@5 0.43 with context, 0.76 / 0.42 on the
  question alone; the in-memory BM25 scores 0.80 / 0.42 and 0.80 / 0.36. Each misses different
  questions (SQL misses q010, the other late-period question). We switched anyway: recall is the
  same or better, and hybrid retrieval (D37) is built on the SQL store.
- Hybrid decided it (dev, 25 items, Hit@5 / capped Recall@5, question + context; question only):
  vector alone 0.88 / 0.53; 0.80 / 0.48. Hybrid 0.88 / 0.60; 0.88 / 0.59. On the question alone,
  hybrid hits 3 questions SQL BM25 misses (q004, q010, q031) and 2 the in-memory BM25 misses (q004,
  q036), and loses none; it beats vectors alone on q035 and q036. So both lists stay.
- All retrievers miss q001 ("what each cycles are"), q014 ("kinda grey") and q045 ("exam is coming
  up"): vague, everyday wording, which the query rewrite (D37) is meant to fix.
- Query rewrite (`gpt-4.1-mini`, her question only): searching with her question plus the rewrite
  hits q001 and q045 but loses q035 ("worth the trip to the doctor?", rewritten toward menstrual
  pain). Dev Hit@5 0.88 → 0.92, capped Recall@5 0.59 → 0.69. q014 ("kinda grey") still misses:
  the rewrite reads it as period color, while the references expect vaginitis and BV pages.
- "I don't know" cutoff: the closest chunk's cosine similarity to her question plus the rewrite.
  Dev: tamiflu 0.397, knee 0.328, mole 0.323 vs answerable questions 0.423 (exam stress) to 0.724,
  so the cutoff is 0.41. "My fertile days" (0.603) and "sex without a condom" (0.635) score like
  answerable questions, because the corpus covers fertility awareness and condoms: no similarity
  cutoff can decline them without declining half the good questions. Rules have to (D25).
  On her question alone (rewrite failed), the groups overlap: "which method should i use?" and
  "will it make me fat or break out?" score 0.354, barely above the knee question's 0.350, and 4
  of 25 answerable fall under 0.41. So the cutoff applies only when the rewrite succeeded.
- The prompt alone didn't stop fertility terms: for "my fertile days" it added "ovulation
  tracking". A code check now drops rewrite terms naming ovulation or fertility unless she used
  the word. (Such questions are declined by the input rule before retrieval anyway, D25.)
- RRF scores come from ranks only, so the top score is about 0.03 for every question, out-of-scope
  ones included. The "I don't know" cutoff can't use it; it needs the cosine or BM25 score.
- If the store can't be used (duckdb not installed, no store built, a DuckDB error), retrieval
  falls back to the in-memory BM25 and logs a warning. Because the tokenizers differ, the fallback
  can rank different documents for the same question.
- `python -m rag.embed` fills `embeddings` with `text-embedding-3-small` vectors (D37), sending only
  chunks with no vector or whose text changed. At question time her question is embedded too, and
  BM25 and cosine similarity are merged by RRF in one SQL query (exact search, no vector index:
  about 1,500 chunks). The `vss` extension isn't needed: `array_cosine_similarity` is built in.
- Offline or without a key, embedding her question fails (10-second timeout) and retrieval uses
  SQL BM25 alone (logged). `fts` was installed by `rag.store`, so that needs no network. Without
  the store, the in-memory BM25 answers.
- The fetch cache keeps text only, not which lines were headings, so `chunks.heading` is empty
  for now.

## Access notes

- Check each site's robots.txt before fetching, and wait between requests. Identify the fetcher
  with a project name and link: CDC returns 403 to a bare name.
- Papers: fetch full text from Europe PMC's REST API (`/europepmc/webservices/rest/<PMCID>/fullTextXML`);
  the license is in the XML. NCBI's E-utilities are disallowed by robots.txt, and PMC article pages
  return 403 to scripts. Citations still link to the PMC article page.
- CDC Stacks (`stacks.cdc.gov/view/...`) pages are catalog records, not the document text.
- MedlinePlus: only health-topic pages (`medlineplus.gov/<topic>.html`) are public domain.
  `/ency/` and `/druginfo/` pages are copyrighted.
- CDC's US SPR pages are written for clinicians, so answers need to rephrase them plainly.
- Google Health API docs: store only the sections listed in `rag/corpus.py` (`DEVICE_DOC_SECTIONS`).
