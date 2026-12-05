"""The one place rag/ calls the OpenAI API (D8), with requests: embeddings and the query rewrite.

The key comes from OPENAI_API_KEY in .env and is never logged or printed. Tests block this module's
network calls (tests/conftest.py).
"""

import os

import requests
from dotenv import load_dotenv

from rag.corpus import REPO_ROOT

BASE_URL = "https://api.openai.com/v1/"


class ApiUnavailable(Exception):
    """No key, no network, a timeout, or the API refused: the caller falls back (D6)."""


def post(path: str, payload: dict, timeout: float) -> dict:
    """POST to an OpenAI endpoint ("embeddings", "chat/completions") and return the JSON."""
    load_dotenv(REPO_ROOT / ".env")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ApiUnavailable("OPENAI_API_KEY is not set")
    try:
        response = requests.post(
            BASE_URL + path,
            headers={"Authorization": f"Bearer {key}"},
            json=payload,
            timeout=timeout,
        )
    except requests.RequestException as err:
        raise ApiUnavailable(f"{path} request failed: {type(err).__name__}") from None
    if response.status_code != 200:
        # Only the status: the error body can echo part of the key.
        raise ApiUnavailable(f"{path} returned HTTP {response.status_code}")
    return response.json()
