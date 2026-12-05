"""Embeddings with OpenAI text-embedding-3-small (D37), called with requests (no new dependency).

Fill the store's embeddings table, from the repo root, after python -m rag.store:
    python -m rag.embed
It needs OPENAI_API_KEY in .env and the network. Only chunks with no vector for this model, or
whose text changed, are sent. It prints counts only.

At question time, retrieval embeds her question the same way. Without a key or the network it
raises ApiUnavailable, and retrieval uses BM25 alone (D6).
"""

import json

from rag import openai_api, store

MODEL = "text-embedding-3-small"
BATCH = 100  # chunks per request; a chunk is at most ~180 words, far under the input limit


def embed_texts(texts: list[str], timeout: float = 10) -> list[list[float]]:
    """One vector per text, in order. Raises ApiUnavailable."""
    response = openai_api.post("embeddings", {"model": MODEL, "input": texts}, timeout)
    data = sorted(response["data"], key=lambda item: item["index"])
    return [item["embedding"] for item in data]


if __name__ == "__main__":

    def embed_batches(texts: list[str]) -> list[list[float]]:
        vectors = []
        for start in range(0, len(texts), BATCH):
            vectors += embed_texts(texts[start : start + BATCH], timeout=60)
        return vectors

    print(json.dumps(store.embed_missing(embed_batches, MODEL), indent=2))
