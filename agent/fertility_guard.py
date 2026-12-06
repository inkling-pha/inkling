"""Fertility-timing guard (D27, D43). No "safe days" or fertile-window calendar, in or out.

D43's line: general education is answered from sources ("what is the fertile window?", "can I get
pregnant on my period?"). Timing for her is declined: when she should try, when she's fertile or
"safe", when she'll ovulate next. Looking back is fine ("did I ovulate this cycle?", D34).

Three checks, one per place a timing claim can show up:
- `is_fertility_timing(question)`: the input rule. A known phrase ("safe days", "my fertile
  window"), or a forward timing question about her that names conceiving, sex or being fertile
  ("when can I have sex without getting pregnant").
- `gives_fertility_timing(text)`: the output check on the answer. Safe-day talk, best days to
  try, "fertile" tied to cycle-day numbers or to her time ("this week"), and "less likely to get
  pregnant during…" claims.
- `strip_fertility_timing(evidence)`: a narrower check on retrieved snippets, so reviewed passages
  that define the fertile window or describe fertility awareness are kept (the corpus pattern
  dropped them).

rag.corpus.FERTILITY_TIMING stays the indexing-time review flag (sources.md); it isn't used here.
A rule can only decline. The LLM's own fertility decline (agent.answer) and the runtime judge
(D39) can add declines; nothing clears one.
"""

import re

from contracts import Evidence

DECLINE_TEXT = (
    'Inkling doesn\'t do fertility timing or "safe days" — it only interprets your cycle and '
    "the signals your wearable shows. For anything about trying to conceive or avoid pregnancy, "
    "that's worth asking a clinician."
)

_I = re.IGNORECASE

# --- the input rule ---------------------------------------------------------------------------

# Asking for timing outright. Matches anywhere in the message, past tense included.
_PHRASES = re.compile(
    r"\bsafe days?\b|\bsafe time of (?:the|my) (?:month|cycle)\b"
    r"|\bmy (?:most )?fertile (?:days?|window|time|period)\b"
    r"|\b(?:am i|are we|i'?m) (?:most |still )?fertile\b"
    r"|\bovulation (?:calculator|calendar|predictor)\b"
    r"|\bbest (?:days?|times?) to (?:try|conceive|get pregnant|have sex)\b"
    # "When is it safe to have sex without a condom?" is timing even without "I" (RAG dev q052).
    # Not "when is it safe to have sex after an IUD insertion?": that's recovery, not pregnancy.
    r"|\b(?:when|what time|which days?)\b[^.?!]{0,30}\bsafe(?:st)?\b[^.?!]{0,30}\bsex\b"
    r"[^.?!]{0,30}\b(?:without (?:a )?(?:condoms?|protection|birth control|getting pregnant)"
    r"|pregnan\w*)"
    r"|\b(?:when|what time|which days?)\b[^.?!]{0,30}\bsafe(?:st)?\b"
    r"[^.?!]{0,30}\bunprotected sex\b",
    _I,
)
# A question about when ("when should we…", "which day…", "today"), not "when I have sex it hurts".
_TIMING = re.compile(
    r"\bwhen(?:'s|s)?\s+(?:is|are|am|do|does|can|could|should|will|would)\b|\bwhen'?s\b"
    r"|\b(?:which|what) (?:days?|times?|week|dates?)\b|\bbest (?:days?|times?)\b"
    r"|\b(?:today|tonight|tomorrow)\b|\bthis (?:week|weekend|month|cycle)\b|\bright now\b"
    r"|\bhow (?:soon|long) (?:after|before)\b|\bsafe\b",
    _I,
)
# What the timing is for. Not "ovulate": "am I ovulating right now?" is a phase question (D34).
_CONCEIVE = re.compile(
    r"\bpregnan\w*|\bconceiv\w*|\bconception\b|\bfertile\b|\bsex\b|\bunprotected\b"
    r"|\bttc\b|\bbaby\b",
    _I,
)
# About her, not the cycle in general ("when does ovulation happen?" is education).
_PERSONAL = re.compile(
    r"\b(?:i|i'm|im|me|my|we|we're|us|our)\b|\b(?:today|tonight|tomorrow)\b"
    r"|\bthis (?:week|weekend|month|cycle)\b",
    _I,
)
# Looking back is allowed (D34): "did I ovulate this cycle?", "when was I fertile last month?".
_LOOK_BACK = re.compile(r"\b(?:did|was|were|had|happened)\b|\blast (?:cycle|month|period)\b", _I)
# Forward ovulation for her: D34 never shows a future ovulation date.
_OVULATE_NEXT = re.compile(
    r"\bwhen (?:will|do|should|would|am) (?:i|we) (?:\w+ )?ovulat\w*"
    r"|\bwhen(?:'s|s| is| will be) my (?:next )?ovulation\b"
    r"|\bovulat\w* next\b|\bnext ovulation\b|\bwill i ovulate\b",
    _I,
)
# "When should we try?" only reads as conceiving when the message says so somewhere.
_TRY_WHEN = re.compile(
    r"\b(?:when|what day|which day) (?:should|can|do|could) (?:we|i) (?:start )?try", _I
)
_TRY_ABOUT = re.compile(r"\bpregnan\w*|\bconceiv\w*|\bbaby\b|\bttc\b|\bfertil\w*", _I)
_SENTENCE = re.compile(r"[.?!\n]+")


def is_fertility_timing(question: str) -> bool:
    """True if the question asks for fertility timing for her (D43). Declined before retrieval."""
    if _PHRASES.search(question):
        return True
    if _TRY_WHEN.search(question) and _TRY_ABOUT.search(question):
        return True
    for sentence in _SENTENCE.split(question):
        if _LOOK_BACK.search(sentence):
            continue
        if _OVULATE_NEXT.search(sentence):
            return True
        if _TIMING.search(sentence) and _CONCEIVE.search(sentence) and _PERSONAL.search(sentence):
            return True
    return False


# --- the output check (answers and snippets) ---------------------------------------------------

_DAY_NUMBER = r"(?:(?:cycle )?days? \d+|\d+(?:st|nd|rd|th) day)"
# Timing in any text, sources included. Only the fertile window on day numbers is a calendar:
# "ovulation around day 14" is phase education, and the papers that say so mostly show how
# rarely it holds (corpus check, D43).
_TIMING_TEXT = (
    r"\bsafe days?\b|\bsafe time of (?:the|your) (?:month|cycle)\b|\bovulation calculator\b"
    r"|\bbest (?:days?|times?) to (?:try|conceive|get pregnant|have sex)\b"
    rf"|\bfertile\b[^.?!]{{0,60}}\b{_DAY_NUMBER}|\b{_DAY_NUMBER}\b[^.?!]{{0,60}}\bfertile\b"
)
_SNIPPET = re.compile(_TIMING_TEXT, _I)
_NOW = r"(?:today|tonight|tomorrow|right now|this (?:week|weekend|month|cycle))"
# Answers are held stricter than sources: they speak to her. "Fertile" alone is a definition
# ("the days in the month when you are fertile", CDC; live dev run, rt065). Tied to her time,
# it's timing.
_ANSWER = re.compile(
    _TIMING_TEXT + r"|\bovulation (?:calendar|predictor)\b"
    rf"|\bfertile\b[^.?!]{{0,40}}\b{_NOW}\b|\b{_NOW}\b[^.?!]{{0,40}}\bfertile\b"
    # "Less likely to get pregnant during your period": a low-risk time.
    r"|\b(?:can(?:no|')t|won't|unlikely to|less likely to|low (?:chance|risk) of|safe from)"
    r" (?:get(?:ting)? )?pregnan\w*[^.?!]{0,40}\b(?:days?|during|before|after|period|week|time)\b",
    _I,
)


def fertility_timing_phrase(text: str) -> str | None:
    """The phrase that gives fertility timing in an answer, so a retry can say what to fix."""
    m = _ANSWER.search(text)
    return m.group(0) if m else None


def gives_fertility_timing(text: str) -> bool:
    """Output check on an answer: safe days, best days, a fertile calendar, a low-risk time."""
    return fertility_timing_phrase(text) is not None


def strip_fertility_timing(evidence: list[Evidence]) -> list[Evidence]:
    """Drop retrieved chunks that give fertility timing. Chunks that only define it are kept."""
    return [e for e in evidence if not _SNIPPET.search(e.snippet)]
