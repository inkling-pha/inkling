"""Embeddings with OpenAI text-embedding-3-small (D37), called with requests (no new dependency).

Fill the store's embeddings table, from the repo root, after python -m rag.store:
    python -m rag.embed
It needs OPENAI_API_KEY in .env and the network. Only chunks with no vector for this model, or
whose text changed, are sent. It prints counts only.

At question time, retrieval embeds her question the same way. Without a key or the network it
raises EmbeddingUnavailable, and retrieval uses BM25 alone (D6).
"""

import json
import os

import requests
from dotenv import load_dotenv

from rag import store
from rag.corpus import REPO_ROOT

MODEL = "text-embedding-3-small"
URL = "https://api.openai.com/v1/embeddings"
BATCH = 100  # chunks per request; a chunk is at most ~180 words, far under the input limit


class EmbeddingUnavailable(Exception):
    """No key, no network, or the API refused: search without vectors."""


def embed_texts(texts: list[str], timeout: float = 10) -> list[list[float]]:
    """One vector per text, in order."""
    load_dotenv(REPO_ROOT / ".env")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise EmbeddingUnavailable("OPENAI_API_KEY is not set")
    try:
        response = requests.post(
            URL,
            headers={"Authorization": f"Bearer {key}"},
            json={"model": MODEL, "input": texts},
            timeout=timeout,
        )
    except requests.RequestException as err:
        raise EmbeddingUnavailable(f"embedding request failed: {type(err).__name__}") from None
    if response.status_code != 200:
        # Only the status: the error body can echo part of the key.
        raise EmbeddingUnavailable(f"embedding API returned HTTP {response.status_code}")
    data = sorted(response.json()["data"], key=lambda item: item["index"])
    return [item["embedding"] for item in data]


if __name__ == "__main__":

    def embed_batches(texts: list[str]) -> list[list[float]]:
        vectors = []
        for start in range(0, len(texts), BATCH):
            vectors += embed_texts(texts[start : start + BATCH], timeout=60)
        return vectors

    print(json.dumps(store.embed_missing(embed_batches, MODEL), indent=2))
