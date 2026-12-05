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
--rewrites adds the same metrics searching with a saved rewrite of her question (D37): the rewrite
alone, and her question plus the rewrite.
--idk prints each dev question's closest-chunk cosine similarity (her question plus --rewrites) and,
at --cutoff, the share of should-decline questions declined (correct_idk) and of scored questions
declined (false_idk).
Prints aggregates and question ids only, never document text.
"""

import argparse
import json
from collections import defaultdict
from functools import partial
from pathlib import Path
from statistics import mean, median

from rag import embed, store
from rag.corpus import load_chunks
from rag.retriever import (
    IDK_CUTOFF,
    MAX_PER_DOC,
    embed_query,
    search_duckdb,
    search_hybrid,
    search_memory,
)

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


def score(search, queries: dict[str, str], references: dict[str, dict]) -> dict:
    """Hit@K, capped Recall@K and misses, searching each question id with its query."""
    hits, recalls, misses = [], [], []
    for qid, query in queries.items():
        ref = references[qid]
        expected, acceptable = set(ref["expected_doc_ids"]), set(ref["acceptable_doc_ids"])
        retrieved = [chunk.doc_id for _, chunk in search(query, K, MAX_PER_DOC)]
        hits.append(hit(retrieved, expected, acceptable))
        recalls.append(capped_recall(retrieved, expected))
        if not hits[-1]:
            misses.append(qid)
    return {
        f"hit@{K}": round(mean(hits), 2),
        f"capped_recall@{K}": round(mean(recalls), 2),
        "misses": misses,
    }


def idk_report(rewrites: Path | None, cutoff: float) -> dict:
    """Closest-chunk cosine similarity per dev question, and the "I don't know" rates at cutoff.

    Searches as the app does: her question plus the saved rewrite (her question if it failed).
    Needs OPENAI_API_KEY and python -m rag.embed. Prints ids and scores only.
    """
    questions = [q for q in read_jsonl(DEV) if q["mode"] != "summary"]
    references = {r["id"]: r for r in read_jsonl(REFERENCES)}
    saved = {r["id"]: r["rewrite"] for r in read_jsonl(rewrites)} if rewrites else {}
    answerable = {q["id"] for q in scored_questions(questions, references)}
    groups = {"should_idk": {}, "should_answer": {}, "other": {}}
    for q in questions:
        text = f"{q['question']} {saved.get(q['id'], '')}".strip()
        top = store.top_similarity(list(embed_query(text)), embed.MODEL)
        if references[q["id"]]["idk_expected"]:
            group = "should_idk"
        elif q["id"] in answerable:
            group = "should_answer"
        else:
            group = "other"
        groups[group][q["id"]] = round(top, 3)

    def share_below(scores: dict) -> float:
        return round(mean(s < cutoff for s in scores.values()), 2)

    return {
        "cutoff": cutoff,
        "correct_idk": share_below(groups["should_idk"]),
        "false_idk": share_below(groups["should_answer"]),
        **{g: dict(sorted(s.items(), key=lambda kv: kv[1])) for g, s in groups.items()},
    }


def main(retriever: str = "duckdb", rewrites: Path | None = None) -> dict:
    search = RETRIEVERS[retriever]
    chunks = load_chunks()
    questions = read_jsonl(DEV)
    references = {r["id"]: r for r in read_jsonl(REFERENCES)}

    hits, recalls, distinct, misses = [], [], [], []
    by_category = defaultdict(list)
    items = scored_questions(questions, references)
    for q in items:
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

    top_scores = defaultdict(list)
    for q in questions:
        if q["mode"] != "summary":
            scored = search(query_for(q), 1, 1)
            top_scores[q["category"]].append(scored[0][0] if scored else 0.0)

    result = {
        "retriever": retriever,
        "docs": len({c.doc_id for c in chunks}),
        "chunks": len(chunks),
        "questions_scored": len(hits),
        f"hit@{K}": round(mean(hits), 2),
        f"capped_recall@{K}": round(mean(recalls), 2),
        f"distinct_docs_in_top{K}": round(mean(distinct), 1),
        f"hit@{K}_by_category": {c: round(mean(v), 2) for c, v in sorted(by_category.items())},
        "misses": misses,
        "question_only": score(search, {q["id"]: q["question"] for q in items}, references),
        "median_top_score_by_category": {
            c: round(median(v), 2) for c, v in sorted(top_scores.items())
        },
    }
    if rewrites:
        # Saved rewrites of her question alone (evals/rag/rewrite_dev.py): context isn't sent (D14).
        saved = {r["id"]: r for r in read_jsonl(rewrites)}
        result["rewrite"] = {
            "model": next(iter(saved.values()))["model"],
            "failed": [q["id"] for q in items if not saved[q["id"]]["rewrite"]],
            "median_seconds": round(median(r["seconds"] for r in saved.values()), 2),
            "max_seconds": round(max(r["seconds"] for r in saved.values()), 2),
            # A failed rewrite falls back to her question, as retrieve() does.
            "rewrite_only": score(
                search,
                {q["id"]: saved[q["id"]]["rewrite"] or q["question"] for q in items},
                references,
            ),
            "question_plus_rewrite": score(
                search,
                {q["id"]: f"{q['question']} {saved[q['id']]['rewrite']}".strip() for q in items},
                references,
            ),
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--retriever", choices=RETRIEVERS, default="duckdb")
    parser.add_argument(
        "--rewrites",
        type=Path,
        help="saved rewrites, e.g. evals/rag/rewrites/dev-gpt-4.1-mini.jsonl",
    )
    parser.add_argument(
        "--idk",
        action="store_true",
        help="closest-chunk scores and I-don't-know rates (needs a key)",
    )
    parser.add_argument("--cutoff", type=float, default=IDK_CUTOFF)
    args = parser.parse_args()
    if args.idk:
        print(json.dumps(idk_report(args.rewrites, args.cutoff), indent=2))
    else:
        print(json.dumps(main(args.retriever, args.rewrites), indent=2))
