import pytest

from agent import answer
from agent.llm import LLMUnavailable


@pytest.fixture(autouse=True)
def _no_network_llm(monkeypatch):
    """No test reaches the OpenAI API, even with a key in .env. Tests that need an answer pass
    a fake LLM or patch `agent.answer.chat_json` themselves."""

    def unavailable(system, user):
        raise LLMUnavailable("tests never call the API")

    monkeypatch.setattr(answer, "chat_json", unavailable)
