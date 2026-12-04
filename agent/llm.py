"""The one LLM call (D30), to OpenAI (D8) over plain HTTP, so no new dependency.

The model comes from OPENAI_MODEL in .env (D8: gpt-5.1 with OPENAI_REASONING_EFFORT=low, or gpt-4.1
with no effort set). `reasoning_effort` is only sent when OPENAI_REASONING_EFFORT is set, because
non-reasoning models like gpt-4.1 reject it. With no key or no model set, or on any network or
format error, this raises LLMUnavailable and the caller shows its fallback (D6). Tests and CI never
reach the network.
"""

import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]
API_URL = "https://api.openai.com/v1/chat/completions"
TIMEOUT_S = 20


class LLMUnavailable(Exception):
    """No key or model configured, the API failed or timed out, or the reply wasn't JSON."""


def request_body(model: str, system: str, user: str, effort: str | None = None) -> dict:
    """The chat completions request. `effort` is reasoning_effort, left out when empty."""
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {"type": "json_object"},
    }
    if effort:
        body["reasoning_effort"] = effort
    return body


def chat_json(system: str, user: str) -> dict:
    """Send one system + user message and return the reply parsed as a JSON object."""
    load_dotenv(REPO_ROOT / ".env")
    key, model = os.environ.get("OPENAI_API_KEY"), os.environ.get("OPENAI_MODEL")
    if not key or not model:
        raise LLMUnavailable("Set OPENAI_API_KEY and OPENAI_MODEL in .env (see .env.example).")
    try:
        resp = requests.post(
            API_URL,
            headers={"Authorization": f"Bearer {key}"},
            json=request_body(model, system, user, os.environ.get("OPENAI_REASONING_EFFORT")),
            timeout=TIMEOUT_S,
        )
        resp.raise_for_status()
        reply = json.loads(resp.json()["choices"][0]["message"]["content"])
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as e:
        raise LLMUnavailable(f"{type(e).__name__}: {e}") from e
    if not isinstance(reply, dict):
        raise LLMUnavailable("The reply wasn't a JSON object.")
    return reply
