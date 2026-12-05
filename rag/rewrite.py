"""Query rewrite (D37): one small-model call turns her question into search terms.

Used for retrieval only; the answer still sees her own question. The model is
OPENAI_REWRITE_MODEL, default gpt-4.1-mini (proposed, see docs/decisions.md). If the call fails or
takes longer than TIMEOUT seconds, retrieval searches with her question as asked (D6).
Retrieval searches with her question plus the rewrite: dev Hit@5 0.88 -> 0.92, capped Recall@5
0.59 -> 0.69 (the rewrite alone: 0.92 / 0.62).
"""

import os

from rag import openai_api

DEFAULT_MODEL = "gpt-4.1-mini"
# Code check after the prompt (D25): rewrite terms with these are dropped unless she used them.
FERTILITY_WORDS = ("ovulat", "fertil")
TIMEOUT = 2.0  # seconds: past this, searching with her own words is better than waiting
PROMPT = (
    "You turn a question about periods, the menstrual cycle, birth control, symptoms or wearable "
    "data into search terms for a library of health pages. Reply with 3 to 8 short terms, comma "
    "separated, in the words a health page would use, keeping her main words. Do not answer the "
    "question. Do not add a diagnosis, and do not add ovulation or fertility-timing terms she "
    "didn't use."
)


def model() -> str:
    return os.environ.get("OPENAI_REWRITE_MODEL") or DEFAULT_MODEL


def rewrite(question: str, model_name: str | None = None, timeout: float = TIMEOUT) -> str:
    """Search terms for her question. Raises ApiUnavailable."""
    response = openai_api.post(
        "chat/completions",
        {
            "model": model_name or model(),
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": question},
            ],
            "temperature": 0,
            "max_tokens": 40,
        },
        timeout,
    )
    text = drop_added_fertility_terms(question, response["choices"][0]["message"]["content"])
    if not text:
        raise openai_api.ApiUnavailable("chat/completions returned an empty rewrite")
    return text


def drop_added_fertility_terms(question: str, text: str) -> str:
    """The rewrite's comma-separated terms, without fertility terms she didn't use herself."""
    asked = question.lower()
    terms = [term.strip() for term in text.split(",")]
    kept = [
        term
        for term in terms
        if term and not any(w in term.lower() and w not in asked for w in FERTILITY_WORDS)
    ]
    return ", ".join(kept)
