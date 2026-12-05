import pytest

from rag import embed, retriever


@pytest.fixture(autouse=True)
def no_embedding_api(monkeypatch):
    """Tests never call the OpenAI API: embeddings are unavailable unless a test fakes them."""

    def unavailable(texts, timeout=10):
        raise embed.EmbeddingUnavailable("tests never call the embedding API")

    monkeypatch.setattr(embed, "embed_texts", unavailable)
    retriever.embed_query.cache_clear()
    yield
    retriever.embed_query.cache_clear()
