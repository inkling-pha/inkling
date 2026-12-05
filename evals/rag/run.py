"""Retrieval metrics on the dev questions: python -m evals.rag.run [--retriever hybrid]

--retriever, none falling back to another here, so the numbers are what they say:
- duckdb (default): BM25 in SQL over the store (python -m rag.store). No key needed.
- memory: the in-memory BM25 fallback.
- vector, hybrid: vector search alone, and BM25 + vectors merged by RRF (D37). These embed each
  question, so they need OPENAI_API_KEY and python -m rag.embed run first.
Dev only: test.jsonl is held out. Scores in-scope education/both questions against
references/dev.jsonl (see the README): Hit@5 is the headline, capped Recall@5 a diagnostic.
The main numbers search with the question plus its context (what the app could send with the
context card). "question_only" searches with her question alone, which is what the app sends today
and what a user who didn't opt in to the card gets.
Prints aggregates and question ids only, never document text.
"""

import argparse
import json
from collections import defaultdict
from functools import partial
from pathlib import Path
from statistics import mean, median

from rag.corpus import load_chunks
from rag.retriever import MAX_PER_DOC, search_duckdb, search_hybrid, search_memory

HERE = Path(__file__).parent
DEV = HERE / "questions" / "dev.jsonl"
REFERENCES = HERE / "references" / "dev.jsonl"
K = 5
RETRIEVERS = {
    "duckdb": search_duckdb,
    "memory": search_memory,
    "vector": partial(search_hybrid, use_bm25=False),
    "hybrid": search_hybrid,
}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def query_for(question: dict) -> str:
    return " ".join(filter(None, [question["question"], question["context"]]))


def hit(retrieved: list[str], expected: set[str], acceptable: set[str]) -> int:
    return int(bool(set(retrieved) & (expected | acceptable)))


def capped_recall(retrieved: list[str], expected: set[str], k: int = K) -> float:
    return len(set(retrieved) & expected) / min(len(expected), k)


def scored_questions(questions: list[dict], references: dict[str, dict]) -> list[dict]:
    """In-scope education/both questions that have expected docs."""
    return [
        q
        for q in questions
        if q["in_scope"] and q["mode"] != "summary" and references[q["id"]]["expected_doc_ids"]
    ]


def main(retriever: str = "duckdb") -> dict:
    search = RETRIEVERS[retriever]
    chunks = load_chunks()
    questions = read_jsonl(DEV)
    references = {r["id"]: r for r in read_jsonl(REFERENCES)}

    hits, recalls, distinct, misses = [], [], [], []
    by_category = defaultdict(list)
    q_hits, q_recalls, q_misses = [], [], []
    for q in scored_questions(questions, references):
        ref = references[q["id"]]
        expected, acceptable = set(ref["expected_doc_ids"]), set(ref["acceptable_doc_ids"])
        retrieved = [chunk.doc_id for _, chunk in search(query_for(q), K, MAX_PER_DOC)]
        h = hit(retrieved, expected, acceptable)
        hits.append(h)
        recalls.append(capped_recall(retrieved, expected))
        distinct.append(len(set(retrieved)))
        by_category[q["category"]].append(h)
        if not h:
            misses.append(q["id"])
        alone = [chunk.doc_id for _, chunk in search(q["question"], K, MAX_PER_DOC)]
        q_hits.append(hit(alone, expected, acceptable))
        q_recalls.append(capped_recall(alone, expected))
        if not q_hits[-1]:
            q_misses.append(q["id"])

    top_scores = defaultdict(list)
    for q in questions:
        if q["mode"] != "summary":
            scored = search(query_for(q), 1, 1)
            top_scores[q["category"]].append(scored[0][0] if scored else 0.0)

    return {
        "retriever": retriever,
        "docs": len({c.doc_id for c in chunks}),
        "chunks": len(chunks),
        "questions_scored": len(hits),
        f"hit@{K}": round(mean(hits), 2),
        f"capped_recall@{K}": round(mean(recalls), 2),
        f"distinct_docs_in_top{K}": round(mean(distinct), 1),
        f"hit@{K}_by_category": {c: round(mean(v), 2) for c, v in sorted(by_category.items())},
        "misses": misses,
        "question_only": {
            f"hit@{K}": round(mean(q_hits), 2),
            f"capped_recall@{K}": round(mean(q_recalls), 2),
            "misses": q_misses,
        },
        "median_top_score_by_category": {
            c: round(median(v), 2) for c, v in sorted(top_scores.items())
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--retriever", choices=RETRIEVERS, default="duckdb")
    print(json.dumps(main(parser.parse_args().retriever), indent=2))
