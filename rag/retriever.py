"""Retrieval over the trusted corpus: query rewrite + hybrid search, with fallbacks (D6, D37).

retrieve() adds a small model's rewrite of her question as search terms (rag.rewrite), embeds
that, and runs BM25 and vector search as one SQL query over the DuckDB
store (rag.store, D40), merged with reciprocal rank fusion. Each step down logs a warning:
- rewrite fails or takes over 2 seconds: search with her question alone;
- no key or no network (embeddings unavailable): BM25 alone, in SQL;
- no store (duckdb not installed, no store built, a DuckDB error): BM25 computed in memory here.
The two BM25s skip the same stopwords, but DuckDB stems with Porter and drops digits, so they can
rank different documents for the same question.

A score only ranks chunks; it doesn't say a chunk is relevant. Scope (D27) can't rest on it.
"""

import logging
import math
from collections import Counter
from datetime import UTC, datetime
from functools import lru_cache

from contracts import Evidence
from rag import embed, openai_api, rewrite, store
from rag.corpus import Chunk, load_chunks, tokenize

logger = logging.getLogger(__name__)

K1 = store.K1
B = store.B
SNIPPET_WORDS = 60
# At most this many chunks per document in the results, so one long page can't fill the top k.
# Dev eval (2026-12-01): 1 per doc gave Hit@5 0.79 and capped Recall@5 0.42, vs 0.75 / 0.30
# with no limit.
MAX_PER_DOC = 1
# "I don't know" (D37): with embeddings, retrieve() returns nothing when the closest chunk's cosine
# similarity to her question plus the rewrite is below this. Dev (2026-12-05): halfway between the
# highest off-topic question (0.397, tamiflu) and the lowest answerable one (0.423, exam stress).
# Declines 3 of 5 should-decline items, 0 of 25 answerable. The other 2 (fertile days, sex without
# a condom) score like answerable ones: the corpus covers those topics, so rules decline them (D25).
# Used only when the rewrite succeeded: on her question alone, 4 of 25 answerable fall below it.
IDK_CUTOFF = 0.41
STOPWORDS = store.STOPWORDS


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


@lru_cache(maxsize=256)
def embed_query(text: str) -> tuple[float, ...]:
    """Her question's vector, cached so a repeated question costs one call."""
    return tuple(embed.embed_texts([text], timeout=3)[0])


def search_hybrid(
    query: str, k: int, max_per_doc: int, use_bm25: bool = True, use_vectors: bool = True
) -> list[tuple[float, Chunk]]:
    """BM25 and vector search in SQL, merged by RRF (D37). Raises ApiUnavailable."""
    return store.search(
        " ".join(expand(query)),
        k,
        max_per_doc,
        vector=list(embed_query(query)),
        model=embed.MODEL,
        use_bm25=use_bm25,
        use_vectors=use_vectors,
    )


def too_far(query: str) -> bool:
    """True when even the closest chunk is below IDK_CUTOFF: nothing in the corpus is about this."""
    similarity = store.top_similarity(list(embed_query(query)), embed.MODEL)
    return similarity is not None and similarity < IDK_CUTOFF


def search_memory(query: str, k: int, max_per_doc: int) -> list[tuple[float, Chunk]]:
    """BM25 in Python over the fetched corpus: the fallback when the store is unavailable."""
    return top_per_doc(score_chunks(query, list(_corpus())), k, max_per_doc)


def search_text(question: str) -> str:
    """Her question plus the rewrite's search terms (D37), or her question if the rewrite fails."""
    try:
        return f"{question} {rewrite.rewrite(question)}"
    except openai_api.ApiUnavailable as err:
        logger.warning("Query rewrite unavailable, searching with her question: %s", err)
        return question


def retrieve(
    query: str, user_context: dict | None = None, k: int = 5, max_per_doc: int = MAX_PER_DOC
) -> list[Evidence]:
    """Top-k chunks for the query, as Evidence.

    Empty means nothing matched, or (with embeddings) nothing was close enough: the agent then
    says "I don't know". No cutoff when the rewrite failed or on the BM25 fallbacks.
    """
    now = datetime.now(UTC)
    search = search_text(query)
    rewritten = search != query
    try:
        try:
            # The cutoff was tuned on question + rewrite. Her question alone scores short or vague
            # questions low ("which method should i use?" 0.354), so without a rewrite, answer.
            if rewritten and too_far(search):
                logger.info("Closest chunk is below the I-don't-know cutoff; returning nothing")
                return []
            scored = search_hybrid(search, k, max_per_doc)
        except openai_api.ApiUnavailable as err:
            logger.warning("Embeddings unavailable, using BM25 alone: %s", err)
            scored = search_duckdb(search, k, max_per_doc)
    except store.StoreUnavailable as err:
        logger.warning("RAG store unavailable, using in-memory BM25: %s", err)
        scored = search_memory(search, k, max_per_doc)
    return [to_evidence(chunk, search, now) for _, chunk in scored]
