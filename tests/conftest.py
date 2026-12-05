import pytest
import requests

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
