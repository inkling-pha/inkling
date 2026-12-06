"""Real agent: fertility guard (D27, D43) + red-flag/caution rules (D5) in front of retrieval.

Replaces agent.stub for "education" mode. Rules decide the safety level before anything else
runs — a red flag never reaches retrieval or the LLM path (CLAUDE.md: rules decide first, the
LLM never overrides a rule). "summary" mode still delegates to agent.stub: routing between the
two modes (D7) and what user data may reach an LLM (D14) are still open, so summary stays
data-chips-only until those are decided.

Education answers go through agent.answer: one LLM call over the retrieved chunks, code output
checks, and "what our sources say" if the LLM is down or fails the checks twice (D30, D31, D6).
No user data reaches the LLM yet: the context card and its opt-in (D14) aren't built.
`fallback_used` flags either fallback: the snippets instead of an LLM answer, or the canned fixture
when the corpus hasn't been fetched locally (`python -m rag.corpus`).
"""

import logging
from typing import Literal

from agent import safety
from agent.answer import answer
from agent.fertility_guard import DECLINE_TEXT, is_fertility_timing, strip_fertility_timing
from agent.stub import respond as stub_respond
from contracts import AgentResponse, DataChip, Escalation, Evidence
from rag.retriever import retrieve as live_retrieve
from rag.stub import retrieve as canned_retrieve
from signals.stub import estimate_phase

log = logging.getLogger(__name__)


def _phase_chip(est) -> DataChip:
    return DataChip(
        label="Estimated phase",
        value=f"{est.phase} (day {est.cycle_day})",
        chart_ref=est.chart_ref,
        source=est.source,
    )


def _uncertainty_note(est) -> str:
    window = est.ovulation_window
    if window:
        return f"Ovulation window {window.start} to {window.end}, confidence {est.confidence:.2f}."
    return "Not enough data yet to estimate ovulation."


def _retrieve(question: str, user_context: dict) -> tuple[list[Evidence], bool]:
    try:
        return live_retrieve(question, user_context), False
    except Exception as e:
        # Corpus not fetched locally, or another retrieval failure (D6's fallback).
        log.warning("Retrieval failed, showing the canned example: %s", type(e).__name__)
        return canned_retrieve(question, user_context), True


CANNED_TEXT = (
    "I couldn't reach the trusted-source index just now, so here's a saved example "
    "instead of a live search."
)


def _red_flag_response(
    mode: Literal["education", "summary"], result: safety.SafetyResult
) -> AgentResponse:
    return AgentResponse(
        mode=mode,
        text=result.reason,
        uncertainty_note="Triggered by a safety rule (D5), not the AI.",
        safety="red_flag",
        escalation=Escalation(
            reason=result.reason,
            nearby_care="Contact campus health or an urgent care clinic today.",
        ),
    )


def _fertility_decline(
    mode: Literal["education", "summary"], est, safety_level: Literal["none", "caution"]
) -> AgentResponse:
    # A caution still shows: "missed two pills, when is it safe to have sex?" keeps missed_pills.
    return AgentResponse(
        mode=mode,
        text=DECLINE_TEXT,
        data_chips=[_phase_chip(est)],
        uncertainty_note="Out of scope: no fertility-timing advice (D27, D43).",
        safety=safety_level,
    )


def respond(
    question: str,
    user_id: str = "synthetic-maya",
    mode: Literal["education", "summary"] = "education",
) -> AgentResponse:
    est = estimate_phase(user_id)

    # Safety rules decide first (CLAUDE.md), even over the fertility guard: a message that's both
    # fertility-timing and a red flag ("when's my fertile window? also I passed out") must escalate.
    result = safety.assess(safety.extract_facts(question))
    if result.safety == "red_flag":
        return _red_flag_response(mode, result)

    if is_fertility_timing(question):
        return _fertility_decline(mode, est, result.safety)

    if mode == "summary":
        return stub_respond(question, user_id, mode).model_copy(update={"safety": result.safety})

    evidence, canned = _retrieve(question, {"phase": est.phase})
    evidence = strip_fertility_timing(evidence)
    if canned:
        text, cited, fallback_used = CANNED_TEXT, evidence, True
    else:
        a = answer(question, evidence)
        if a.decline_reason == "fertility_timing":  # the LLM or the output check caught it (D43)
            return _fertility_decline(mode, est, result.safety)
        text, cited, fallback_used = a.text, a.cited, a.fallback_used
    return AgentResponse(
        mode=mode,
        text=text,
        evidence_chips=cited,
        data_chips=[_phase_chip(est)],
        uncertainty_note=_uncertainty_note(est),
        safety=result.safety,
        fallback_used=fallback_used,
    )
