"""The trusted corpus in DuckDB (D40): three tables with keys, and retrieval as one SQL query.

Build after fetching (python -m rag.corpus), from the repo root: python -m rag.store
It reads rag/manifest.csv and the fetch cache in data/raw/corpus/, and writes data/rag.duckdb
(gitignored). Run it online once: it installs DuckDB's full-text search extension, which
retrieval then loads from the local cache, offline. Stop the app while it runs.

The store isn't checked against the manifest or the cache: after a fetch or a manifest change,
rebuild it, or retrieval keeps using the old copy.
"""

import json
from collections.abc import Callable
from pathlib import Path

from rag.corpus import CORPUS_DIR, REPO_ROOT, Chunk, load_chunks, manifest

try:
    import duckdb
except ImportError:  # requirements not reinstalled since D40: retrieval uses in-memory BM25
    duckdb = None

DB_PATH = REPO_ROOT / "data" / "rag.duckdb"
INSTALL_HINT = "duckdb is not installed. Run: pip install -r requirements.txt"
# BM25 parameters, the same as the in-memory retriever's (DuckDB's default k is 1.2).
K1 = 1.5
B = 0.75
# Words BM25 skips, shared with the in-memory retriever. DuckDB's own English list (~570 words)
# also drops "late", "again", "usually": dev question-only Hit@5 0.64 with it, 0.76 with this one.
STOPWORDS = frozenset(
    "a about am an and are as at be been but by can could do does for from had has have how i if "
    "in is it its me my of on or so that the their them they this to was what when where which "
    "who why will with would you your".split()
)

# Child tables reference their parent, so rows are deleted child first (DuckDB has no CASCADE).
SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id     VARCHAR PRIMARY KEY,
    source_org VARCHAR NOT NULL,
    title      VARCHAR NOT NULL,
    url        VARCHAR NOT NULL CHECK (url LIKE 'https://%'),
    doc_type   VARCHAR NOT NULL CHECK (doc_type IN ('page', 'research', 'device_docs')),
    license    VARCHAR NOT NULL
               CHECK (license IN ('public domain', 'CC BY', 'CC BY-NC', 'CC BY 4.0')),
    fetched_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id VARCHAR PRIMARY KEY,  -- '<doc_id>#<position>'
    doc_id   VARCHAR NOT NULL REFERENCES documents (doc_id),
    position INTEGER NOT NULL CHECK (position >= 0),
    heading  VARCHAR,              -- section heading, filled later (D40); NULL for now
    text     VARCHAR NOT NULL CHECK (length(text) > 0),
    UNIQUE (doc_id, position)
);
CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id    VARCHAR NOT NULL REFERENCES chunks (chunk_id),
    embed_model VARCHAR NOT NULL,
    text_hash   VARCHAR NOT NULL,  -- md5 of the text that was embedded
    embedding   FLOAT[1536] NOT NULL,
    PRIMARY KEY (chunk_id, embed_model)
);
"""

# BM25 over the full-text index, then the best chunk of each document, then the top k.
SEARCH = """
WITH scored AS (
    SELECT chunk_id, doc_id, position, text,
           fts_main_chunks.match_bm25(chunk_id, $query, k := $k1, b := $b) AS bm25
    FROM chunks
),
ranked AS (
    SELECT *, row_number() OVER (PARTITION BY doc_id ORDER BY bm25 DESC, position) AS rank_in_doc
    FROM scored
    WHERE bm25 IS NOT NULL  -- NULL: the chunk shares no word with the query
)
SELECT r.bm25 AS score, r.doc_id, r.chunk_id, d.source_org, d.title, d.url, r.text, r.position
FROM ranked AS r
JOIN documents AS d USING (doc_id)
WHERE r.rank_in_doc <= $max_per_doc
ORDER BY r.bm25 DESC, r.chunk_id
LIMIT $k
"""

# Hybrid (D37): rank chunks by BM25 and by cosine similarity to the question's vector, then merge
# the two rankings with reciprocal rank fusion, 1 / (60 + rank) from each list a chunk appears in.
# $use_bm25 and $use_vectors (1 or 0) switch a list off, so the eval can measure each one alone.
HYBRID = """
WITH bm25 AS (
    SELECT chunk_id, row_number() OVER (ORDER BY score DESC, chunk_id) AS rank
    FROM (
        SELECT chunk_id, fts_main_chunks.match_bm25(chunk_id, $query, k := $k1, b := $b) AS score
        FROM chunks
    )
    WHERE score IS NOT NULL
),
vectors AS (
    SELECT chunk_id,
           row_number() OVER (
               ORDER BY array_cosine_similarity(embedding, $vector::FLOAT[1536]) DESC, chunk_id
           ) AS rank
    FROM embeddings
    WHERE embed_model = $model
),
fused AS (
    SELECT chunk_id,
           coalesce($use_bm25 / (60 + b.rank), 0)
           + coalesce($use_vectors / (60 + v.rank), 0) AS rrf
    FROM bm25 AS b
    FULL OUTER JOIN vectors AS v USING (chunk_id)
),
ranked AS (
    SELECT f.rrf, c.doc_id, c.chunk_id, c.position, c.text,
           row_number() OVER (PARTITION BY c.doc_id ORDER BY f.rrf DESC, c.position) AS rank_in_doc
    FROM fused AS f
    JOIN chunks AS c USING (chunk_id)
    WHERE f.rrf > 0
)
SELECT r.rrf AS score, r.doc_id, r.chunk_id, d.source_org, d.title, d.url, r.text, r.position
FROM ranked AS r
JOIN documents AS d USING (doc_id)
WHERE r.rank_in_doc <= $max_per_doc
ORDER BY r.rrf DESC, r.chunk_id
LIMIT $k
"""

# How close the best chunk is to the question, for the "I don't know" cutoff. RRF scores come
# from ranks only (about 0.03 for every question), so they can't say "nothing here is relevant".
TOP_SIMILARITY = """
SELECT max(array_cosine_similarity(embedding, $vector::FLOAT[1536])) AS top
FROM embeddings
WHERE embed_model = $model
"""


class StoreUnavailable(Exception):
    """The store can't be searched: duckdb not installed, no store built, or a DuckDB error."""


def documents(corpus_dir: Path = CORPUS_DIR) -> list[tuple]:
    """One documents row per manifest doc that has been fetched."""
    rows = []
    for row in manifest():
        path = corpus_dir / f"{row['doc_id']}.json"
        if path.exists():
            doc = json.loads(path.read_text(encoding="utf-8"))
            rows.append(
                (
                    row["doc_id"],
                    doc["source_org"],
                    doc["title"],
                    doc["url"],
                    row["doc_type"],
                    row["license"],
                    doc["fetched_at"],
                )
            )
    return rows


def build(db_path: Path = DB_PATH, corpus_dir: Path = CORPUS_DIR) -> dict[str, int]:
    """Rebuild the tables from the manifest and fetch cache, keeping still-valid embeddings.

    The load and the full-text index run in one transaction, so a failure leaves the previous
    store as it was.
    """
    if duckdb is None:
        raise RuntimeError(INSTALL_HINT)
    docs = documents(corpus_dir)
    chunks = [(c.chunk_id, c.doc_id, c.position, None, c.text) for c in load_chunks(corpus_dir)]
    if not chunks:
        raise RuntimeError("Corpus is empty. Run: python -m rag.corpus")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as con:
        con.execute("INSTALL fts")
        con.execute("LOAD fts")
        con.execute("BEGIN")
        try:
            con.execute(SCHEMA)
            con.execute("CREATE TEMP TABLE old_embeddings AS SELECT * FROM embeddings")
            con.execute("DROP TABLE embeddings")
            con.execute("DROP TABLE chunks")
            con.execute("DROP TABLE documents")
            con.execute(SCHEMA)
            con.executemany("INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?)", docs)
            con.executemany("INSERT INTO chunks VALUES (?, ?, ?, ?, ?)", chunks)
            # A vector stays only if its chunk still exists with the same text.
            con.execute(
                """
                INSERT INTO embeddings
                SELECT o.* FROM old_embeddings AS o
                JOIN chunks AS c USING (chunk_id)
                WHERE o.text_hash = md5(c.text)
                """
            )
            con.execute("CREATE OR REPLACE TABLE stopwords (sw VARCHAR PRIMARY KEY)")
            con.executemany("INSERT INTO stopwords VALUES (?)", [[w] for w in sorted(STOPWORDS)])
            # The full-text index doesn't follow table changes: rebuild it after every load.
            con.execute(
                "PRAGMA create_fts_index('chunks', 'chunk_id', 'text', "
                "stemmer = 'porter', stopwords = 'stopwords', overwrite = 1)"
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        return {
            table: con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in ("documents", "chunks", "embeddings")
        }


def embed_missing(
    embed: Callable[[list[str]], list[list[float]]], model: str, db_path: Path = DB_PATH
) -> dict[str, int]:
    """Embed the chunks that have no vector for this model, or whose text changed since."""
    if duckdb is None:
        raise RuntimeError(INSTALL_HINT)
    with duckdb.connect(str(db_path)) as con:
        todo = con.execute(
            """
            SELECT c.chunk_id, c.text FROM chunks AS c
            LEFT JOIN embeddings AS e ON e.chunk_id = c.chunk_id AND e.embed_model = ?
            WHERE e.chunk_id IS NULL OR e.text_hash <> md5(c.text)
            ORDER BY c.chunk_id
            """,
            [model],
        ).fetchall()
        if todo:
            vectors = embed([text for _, text in todo])
            con.execute("BEGIN")
            con.executemany(
                "INSERT OR REPLACE INTO embeddings VALUES (?, ?, md5(?), ?)",
                [
                    [chunk_id, model, text, vector]
                    for (chunk_id, text), vector in zip(todo, vectors, strict=True)
                ],
            )
            con.execute("COMMIT")
        total = con.execute("SELECT count(*) FROM embeddings WHERE embed_model = ?", [model])
        return {"embedded": len(todo), "total": total.fetchone()[0]}


def search(
    query: str,
    k: int,
    max_per_doc: int,
    db_path: Path | None = None,
    vector: list[float] | None = None,
    model: str = "",
    use_bm25: bool = True,
    use_vectors: bool = True,
) -> list[tuple[float, Chunk]]:
    """Top-k (score, chunk) pairs, at most max_per_doc per document.

    Without a vector: BM25, scored by BM25. With the question's vector: hybrid, scored by RRF.
    Raises StoreUnavailable when the store can't be searched, so the caller can fall back.
    """
    params = {"query": query, "k1": K1, "b": B, "max_per_doc": max_per_doc, "k": k}
    sql = SEARCH
    if vector is not None:
        sql = HYBRID
        params |= {
            "vector": vector,
            "model": model,
            "use_bm25": int(use_bm25),
            "use_vectors": int(use_vectors),
        }
    rows = query_rows(sql, params, db_path)
    # Columns map to Chunk fields by name, so reordering the SELECT can't swap title and url.
    return [(row.pop("score"), Chunk(**row)) for row in rows]


def top_similarity(vector: list[float], model: str, db_path: Path | None = None) -> float | None:
    """Cosine similarity of the closest chunk to the question's vector; None with no vectors."""
    rows = query_rows(TOP_SIMILARITY, {"vector": vector, "model": model}, db_path)
    return rows[0]["top"]


def query_rows(sql: str, params: dict, db_path: Path | None = None) -> list[dict]:
    """Run a read-only query; rows as dicts. Raises StoreUnavailable if the store can't be used."""
    path = db_path or DB_PATH
    if duckdb is None:
        raise StoreUnavailable(INSTALL_HINT)
    if not path.exists():
        raise StoreUnavailable(f"No RAG store at {path}. Run: python -m rag.store")
    try:
        with duckdb.connect(str(path), read_only=True) as con:
            con.execute("LOAD fts")
            cursor = con.execute(sql, params)
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    except duckdb.Error as err:
        raise StoreUnavailable(str(err)) from err


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
