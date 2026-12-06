"""Turns contract objects into the words on screen. No Streamlit here, so it's easy to test.

Wording follows the safety stance in CLAUDE.md and D25/D27: describe the recorded change first,
name other explanations, and state the limit. slides-08 p.27: confidence stays a word (no number
or bar) until its meaning is validated in the Sprint 2 eval.
"""

from datetime import date
from typing import NamedTuple

from contracts import DailyRecord, PhaseEstimate

PHASE_LABELS = {
    "menstrual": "Likely period",
    "follicular": "Likely follicular",
    "ovulatory": "Near likely window",
    "luteal": "Likely luteal",
    "unknown": "Phase unclear",
}
LIMIT = "An estimate, not a test. Accuracy not validated yet. Not for birth control or timing."
# One label style for every data view: a Streamlit Markdown badge, so it works in any text element.
SOURCE_BADGES = {
    "synthetic": ":orange-badge[:material/science: Synthetic data]",
    "real": ":green-badge[:material/check_circle: Real data]",
    "mixed": ":violet-badge[:material/join: Real + synthetic data]",
}


def view_source(*sources: str) -> str:
    """One source for a view built from several objects: the shared one, or "mixed"."""
    distinct = set(sources)
    if not distinct:
        raise ValueError("a data view needs at least one source")
    return distinct.pop() if len(distinct) == 1 else "mixed"


def source_badge(*sources: str) -> str:
    """The data-source label for a view, as Markdown. An unknown source fails loudly (KeyError)."""
    return SOURCE_BADGES[view_source(*sources)]


def long_date(d: date) -> str:
    return f"{d:%a %b} {d.day}"


def short_date(d: date) -> str:
    return f"{d:%b} {d.day}"


def phase_label(est: PhaseEstimate) -> str:
    return PHASE_LABELS[est.phase]


def window_text(est: PhaseEstimate) -> str | None:
    window = est.ovulation_window
    if window is None:
        return None
    if window.start.month == window.end.month:
        return f"{short_date(window.start)}–{window.end.day}"
    return f"{short_date(window.start)}–{short_date(window.end)}"


def confidence_word(confidence: float) -> str:
    if confidence < 0.4:
        return "Low"
    return "Medium" if confidence < 0.7 else "Higher"


def coverage_line(est: PhaseEstimate, records: list[DailyRecord]) -> str:
    """Source, coverage and dates. Coverage is what arrived, not a confidence score (p.26)."""
    origin = "Synthetic" if est.source == "synthetic" else est.source.capitalize()
    if not records:
        return f"{origin} Fitbit data · no nights recorded"
    recorded = sum(r.skin_temp_dev_c is not None for r in records)
    span = f"{short_date(records[0].date)}–{short_date(records[-1].date)}"
    return f"{origin} Fitbit data · {recorded} of {len(records)} nights recorded, {span}"


def warm_streak(records: list[DailyRecord]) -> int:
    """Recorded nights in a row, newest first, above her usual. Missing nights are skipped."""
    streak = 0
    for record in reversed(records):
        if record.skin_temp_dev_c is None:
            continue
        if record.skin_temp_dev_c <= 0:
            break
        streak += 1
    return streak


def today_summary(est: PhaseEstimate, records: list[DailyRecord]) -> tuple[str, str]:
    """(headline, body) for the Today card.

    Driven by the phase when there's no window (D34's proposal): the calendar estimate never has
    an ovulation window (D25), so waiting for one would say "not enough data" forever. No future
    dates are shown either way.
    """
    if est.phase == "unknown":
        return (
            "Not enough data yet",
            "Inkling needs a logged period and more nights before it can place you in your "
            "cycle. Checking in and wearing your Fitbit tonight will help.",
        )
    window = window_text(est)
    if window is None:
        day = f"Day {est.cycle_day} · " if est.cycle_day else ""
        level = f"{day}{phase_label(est)} · {confidence_word(est.confidence)} confidence."
    else:
        level = f"{confidence_word(est.confidence)} confidence. Likely window {window}."
    streak = warm_streak(records)
    if window is None and streak < 2:
        warm = f"{streak or 'No'} warm night{'' if streak == 1 else 's'} in a row"
        return (phase_label(est), f"{level} {warm} isn’t a pattern yet.")
    if streak >= 2:
        pattern = "That pattern often follows ovulation."
        return (
            f"Skin temp above your usual for {streak} nights",
            (f"{level} {pattern}" if window is None else f"{pattern} {level}")
            + " Stress, sleep or getting sick can look similar.",
        )
    return (
        "Too early to tell",
        f"{streak or 'No'} warm night{'' if streak == 1 else 's'} isn’t a pattern yet. {level}",
    )


# --- tap-to-ask ------------------------------------------------------------------------------
# Tapping an insight opens Ask with that item quoted above the input, plus suggested questions.
# The suggestions are fixed templates filled from the same data as the card: no LLM, the same for
# every user. They never ask for fertility timing or a diagnosis (tests/test_app.py checks them
# against the agent's own fertility guard and red-flag rules).

TEMP_ABOVE = "What can make skin temp run above my usual?"
TEMP_BELOW = "What can make skin temp run below my usual?"
HOW_COUNTED = "How does Inkling work out my cycle day?"


class AskTopic(NamedTuple):
    """One tappable insight: a button that names the action, the quote, and suggested questions."""

    action: str
    quote: str
    suggestions: tuple[str, ...]
    source: str


def card_topic(est: PhaseEstimate, records: list[DailyRecord]) -> AskTopic:
    """The Today card's main action. Follows the same cases as today_summary."""
    source = view_source(est.source, *(r.source for r in records))
    headline, _ = today_summary(est, records)
    if est.phase == "unknown":
        return AskTopic(
            "Ask what Inkling needs",
            headline,
            ("What does Inkling need to place me in my cycle?", HOW_COUNTED),
            source,
        )
    streak = warm_streak(records)
    if streak >= 2:
        return AskTopic(
            f"Ask about the {streak} warm nights",
            headline,
            (TEMP_ABOVE, "Can stress or poor sleep change my skin temp?"),
            source,
        )
    label = phase_label(est)
    return AskTopic(
        f"Ask about “{label}”",
        headline,
        (f"What does “{label}” mean?", HOW_COUNTED),
        source,
    )


def dial_topic(est: PhaseEstimate) -> AskTopic:
    """The Cycle Clock: her cycle day and phase label."""
    label = phase_label(est)
    if est.cycle_day is None:
        return AskTopic("Ask why my phase is unclear", label, (HOW_COUNTED,), est.source)
    suggestions = [HOW_COUNTED, f"What does “{label}” mean?"]
    if est.cycle_day >= 30:
        suggestions.insert(0, f"Is it normal to reach day {est.cycle_day} without a period?")
    return AskTopic(
        f"Ask about Day {est.cycle_day}",
        f"Day {est.cycle_day} · {label}",
        tuple(suggestions),
        est.source,
    )


def night_topic(record: DailyRecord) -> AskTopic:
    """One night in the nights chart."""
    day = short_date(record.date)
    dev = record.skin_temp_dev_c
    if dev is None:
        quote = f"{day}: no skin temp recorded"
        suggestions = ("Why might a night have no reading?",)
    else:
        quote = f"{day}: skin temp {dev:+.1f} °C vs your usual"
        suggestions = (TEMP_ABOVE if dev >= 0 else TEMP_BELOW,)
    return AskTopic(f"Ask about {day}", quote, suggestions, record.source)


def all_suggestions(est: PhaseEstimate, records: list[DailyRecord]) -> set[str]:
    """Every suggested question the app can show for this data, for tests."""
    topics = [card_topic(est, records), dial_topic(est), *(night_topic(r) for r in records)]
    return {q for t in topics for q in t.suggestions}
