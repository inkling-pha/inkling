import pytest
import requests

from agent import answer
from agent.llm import LLMUnavailable
from rag import openai_api, retriever


@pytest.fixture(autouse=True)
def no_openai_api(monkeypatch):
    """Tests never reach the network through requests.post (OpenAI calls fail as if offline)."""

    def offline(*args, **kwargs):
        raise requests.ConnectionError("tests never call the OpenAI API")

    monkeypatch.setattr(openai_api.requests, "post", offline)
    retriever.embed_query.cache_clear()
    yield
    retriever.embed_query.cache_clear()


@pytest.fixture(autouse=True)
def _no_network_llm(monkeypatch):
    """No test reaches the OpenAI API, even with a key in .env. Tests that need an answer pass
    a fake LLM or patch `agent.answer.chat_json` themselves."""

    def unavailable(system, user):
        raise LLMUnavailable("tests never call the API")

    monkeypatch.setattr(answer, "chat_json", unavailable)
