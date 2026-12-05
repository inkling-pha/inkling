"""Save query rewrites of the dev questions, once per model, so the eval is reproducible.

From the repo root, with OPENAI_API_KEY set (see .env.example):
    python -m evals.rag.rewrite_dev --model gpt-4.1-mini
Writes evals/rag/rewrites/dev-<model>.jsonl (question id, rewrite, seconds) and prints counts and
timings only. Her question alone is sent, never her context (D14 is open). A failed call is saved
with an empty rewrite: the eval then searches with her question, as retrieve() would.
"""

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from statistics import median

from evals.rag.run import DEV, HERE, read_jsonl
from rag import openai_api, rewrite

REWRITES = HERE / "rewrites"


def main(model: str) -> dict:
    rows, errors = [], Counter()
    for q in read_jsonl(DEV):
        if q["mode"] == "summary":
            continue
        start = time.perf_counter()
        try:
            text = rewrite.rewrite(q["question"], model)
        except openai_api.ApiUnavailable as err:
            text = ""
            errors[str(err)] += 1  # e.g. "chat/completions returned HTTP 404", never the key
        seconds = round(time.perf_counter() - start, 2)
        rows.append({"id": q["id"], "model": model, "rewrite": text, "seconds": seconds})
    REWRITES.mkdir(exist_ok=True)
    path = REWRITES / f"dev-{model}.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    seconds = [r["seconds"] for r in rows]
    return {
        "model": model,
        "file": str(path.relative_to(Path.cwd())) if path.is_relative_to(Path.cwd()) else str(path),
        "rewritten": sum(bool(r["rewrite"]) for r in rows),
        "failed": sum(not r["rewrite"] for r in rows),
        "errors": dict(errors),
        "median_seconds": round(median(seconds), 2),
        "max_seconds": max(seconds),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=rewrite.DEFAULT_MODEL)
    print(json.dumps(main(parser.parse_args().model), indent=2))
