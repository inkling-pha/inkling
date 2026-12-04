"""BM25 keyword retrieval over the trusted corpus.

retrieve() runs BM25 as SQL over the DuckDB store (rag.store, D40). If the store can't be used
(duckdb not installed, no store built, a DuckDB error), it falls back to BM25 computed in memory
here (D6) and logs a warning. The two tokenize differently (DuckDB: Porter stemmer, its own
stopword list), so the fallback can rank different documents for the same question.

A positive score only means a shared word, not relevance. Scope decisions (D27) can't rest on it.
"""

import logging
import math
from collections import Counter
from datetime import UTC, datetime
from functools import lru_cache

from contracts import Evidence
from rag import store
from rag.corpus import Chunk, load_chunks, tokenize

logger = logging.getLogger(__name__)

K1 = store.K1
B = store.B
SNIPPET_WORDS = 60
# At most this many chunks per document in the results, so one long page can't fill the top k.
# Dev eval (2026-12-01): 1 per doc gave Hit@5 0.79 and capped Recall@5 0.42, vs 0.75 / 0.30
# with no limit.
MAX_PER_DOC = 1
STOPWORDS = frozenset(
    "a about am an and are as at be been but by can could do does for from had has have how i if "
    "in is it its me my of on or so that the their them they this to was what when where which "
    "who why will with would you your".split()
)


ABBREVIATIONS = {"bc": ["birth", "control"]}


def normalize(token: str) -> str:
    """Fold plurals so "effect" matches "effects"."""
    if len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def expand(text: str) -> list[str]:
    """Tokens, with abbreviations spelled out ("bc" -> "birth control")."""
    return [t for token in tokenize(text) for t in ABBREVIATIONS.get(token, [token])]


def terms(text: str) -> list[str]:
    return [normalize(t) for t in expand(text) if t not in STOPWORDS]


def score_chunks(query: str, chunks: list[Chunk]) -> list[tuple[float, Chunk]]:
    """Chunks with at least one query term, best first."""
    docs = [Counter(terms(c.text)) for c in chunks]
    if not docs:
        return []
    lengths = [sum(d.values()) for d in docs]
    avg_length = sum(lengths) / len(docs)
    query_terms = set(terms(query))
    idf = {}
    for term in query_terms:
        df = sum(term in d for d in docs)
        idf[term] = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
    scored = []
    for doc, length, chunk in zip(docs, lengths, chunks, strict=True):
        score = 0.0
        for term in query_terms:
            tf = doc[term]
            score += idf[term] * tf * (K1 + 1) / (tf + K1 * (1 - B + B * length / avg_length))
        if score > 0:
            scored.append((score, chunk))
    return sorted(scored, key=lambda pair: pair[0], reverse=True)


def top_per_doc(
    scored: list[tuple[float, Chunk]], k: int, max_per_doc: int
) -> list[tuple[float, Chunk]]:
    """The best k chunks, skipping any from a document that already has max_per_doc."""
    kept: list[tuple[float, Chunk]] = []
    per_doc: Counter[str] = Counter()
    for score, chunk in scored:
        if per_doc[chunk.doc_id] < max_per_doc:
            kept.append((score, chunk))
            per_doc[chunk.doc_id] += 1
            if len(kept) == k:
                break
    return kept


def best_window(text: str, query_terms: set[str]) -> str:
    """The SNIPPET_WORDS-long stretch of the chunk with the most query terms."""
    words = text.split()
    hits = [any(t in query_terms for t in terms(word)) for word in words]
    starts = range(max(1, len(words) - SNIPPET_WORDS + 1))
    best = max(starts, key=lambda i: sum(hits[i : i + SNIPPET_WORDS]))
    return " ".join(words[best : best + SNIPPET_WORDS])


def to_evidence(chunk: Chunk, query: str, retrieved_at: datetime) -> Evidence:
    return Evidence(
        doc_id=chunk.doc_id,
        chunk_id=chunk.chunk_id,
        source_org=chunk.source_org,
        title=chunk.title,
        url=chunk.url,
        snippet=best_window(chunk.text, set(terms(query))),
        retrieved_at=retrieved_at,
    )


@lru_cache(maxsize=1)
def _corpus() -> tuple[Chunk, ...]:
    chunks = tuple(load_chunks())
    if not chunks:
        raise RuntimeError("Corpus is empty. Run: python -m rag.corpus")
    return chunks


def search_duckdb(query: str, k: int, max_per_doc: int) -> list[tuple[float, Chunk]]:
    """BM25 in SQL over the DuckDB store (D40)."""
    return store.search(" ".join(expand(query)), k, max_per_doc)


def search_memory(query: str, k: int, max_per_doc: int) -> list[tuple[float, Chunk]]:
    """BM25 in Python over the fetched corpus: the fallback when the store is unavailable."""
    return top_per_doc(score_chunks(query, list(_corpus())), k, max_per_doc)


def retrieve(
    query: str, user_context: dict | None = None, k: int = 5, max_per_doc: int = MAX_PER_DOC
) -> list[Evidence]:
    """Top-k chunks sharing a word with the query, as Evidence. Empty means no word matched."""
    now = datetime.now(UTC)
    try:
        scored = search_duckdb(query, k, max_per_doc)
    except store.StoreUnavailable as err:
        logger.warning("RAG store unavailable, using in-memory BM25: %s", err)
        scored = search_memory(query, k, max_per_doc)
    return [to_evidence(chunk, query, now) for _, chunk in scored]
