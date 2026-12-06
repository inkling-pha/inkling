from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from agent import safety
from agent.fertility_guard import is_fertility_timing
from app.cycle_clock import cycle_clock_svg
from app.nights_chart import chart_alt, nights_chart, nights_data
from app.summary import (
    SOURCE_BADGES,
    all_suggestions,
    card_topic,
    coverage_line,
    long_date,
    short_date,
    source_badge,
    today_summary,
    view_source,
    warm_streak,
)
from contracts import DailyRecord, PhaseEstimate, load_fixture
from signals.stub import estimate_phase, get_daily_records

BANNED = ("you have pcos", "you are ovulating", "you are pregnant", "% confident")


def fixture_records() -> list[DailyRecord]:
    """The 3-day contract fixture, for tests of display logic that need exact values."""
    return [DailyRecord.model_validate(r) for r in load_fixture("daily_records")]


def fixture_estimate() -> PhaseEstimate:
    return PhaseEstimate.model_validate(load_fixture("phase_estimate"))


def app() -> AppTest:
    return AppTest.from_file("../app/streamlit_app.py", default_timeout=10).run()


def texts(at: AppTest) -> str:
    blocks = (at.markdown, at.caption, at.subheader, at.info, at.warning, at.error, at.success)
    return "\n".join(element.value for block in blocks for element in block)


def go(at: AppTest, view: str) -> AppTest:
    return at.segmented_control(key="view").set_value(view).run()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def maya_card_action() -> str:
    maya = get_daily_records("synthetic-maya")
    return card_topic(estimate_phase("synthetic-maya"), maya).action


def save_label(form: str = "checkin") -> str:
    return f"FormSubmitter:{form}-Save check-in for {long_date(date.today())}"


def test_today_shows_source_coverage_limit_and_next_action():
    at = app()
    assert not at.exception
    page = texts(at)
    maya = get_daily_records("synthetic-maya")
    span = f"{short_date(maya[0].date)}–{short_date(maya[-1].date)}"
    assert "Synthetic Fitbit data · " in page and f"of {len(maya)} nights recorded, {span}" in page
    assert "Not for birth control" in page
    assert maya_card_action() in [b.label for b in at.button]


def test_today_never_shows_a_numeric_confidence_or_diagnosis():
    page = texts(app()).lower()
    assert "0.55" not in page
    assert not any(phrase in page for phrase in BANNED)


def test_next_action_opens_ask_with_the_card_quoted():
    at = app()
    button(at, maya_card_action()).click().run()
    assert not at.exception
    assert at.session_state["view"] == "Ask"
    assert at.session_state["ask_mode"] == "My own data"
    assert any("Asking about:" in m.value and "3 nights" in m.value for m in at.markdown)
    labels = [b.label for b in at.button]
    assert "What can make skin temp run above my usual?" in labels  # its suggestions


def test_quote_can_be_cleared():
    at = app()
    button(at, maya_card_action()).click().run()
    at.button(key="clear_topic").click().run()
    assert "ask_topic" not in at.session_state
    assert not any("Asking about:" in m.value for m in at.markdown)


def test_asking_a_suggestion_keeps_the_quote_in_history(monkeypatch):
    from agent import router
    from rag.stub import retrieve as canned

    monkeypatch.setattr(router, "live_retrieve", canned)
    at = app()
    button(at, "Ask about Day 34").click().run()
    at.button(key="suggest_0").click().run()
    assert not at.exception
    assert any(c.value == "Re: Day 34 · Likely luteal" for c in at.caption)
    assert "ask_topic" not in at.session_state  # cleared once sent, like a reply


def test_checkin_saves_then_undo_removes_it():
    at = go(app(), "Check-in")
    at.segmented_control(key="bleeding").set_value("Light")
    at.button(key=save_label()).click().run()
    assert not at.exception
    today = date.today()  # Maya's last day is always today
    assert any(f"Check-in saved for {long_date(today)}" in s.value for s in at.success)
    assert at.session_state["checkins"][today].bleeding == "light"
    at.button(key="undo").click().run()
    assert today not in at.session_state["checkins"]


def test_severe_checkin_points_to_a_clinician():
    at = go(app(), "Check-in")
    at.segmented_control(key="pain").set_value("Severe")
    at.button(key=save_label()).click().run()
    assert any("clinician" in w.value for w in at.warning)


def test_ask_shows_the_fallback_answer_and_its_sources(monkeypatch):
    """LLM down (D6): the answer is the labeled "what our sources say" fallback, with its chips.

    Retrieval is pinned to the canned fixture so the test doesn't depend on whether the corpus
    was fetched locally, and tests/conftest.py keeps the LLM down.
    """
    from agent import answer, router
    from rag.stub import retrieve as canned

    monkeypatch.setattr(router, "live_retrieve", canned)  # conftest keeps the LLM down
    at = go(app(), "Ask")
    at.chat_input[0].set_value("Why do I feel so tired?").run()
    assert not at.exception
    page = texts(at)
    assert answer.FALLBACK_INTRO in page
    assert "Live answer unavailable" in page
    assert "MedlinePlus" in page


def test_red_flag_pauses_the_conversation():
    at = app()
    at.selectbox(key="demo").set_value("Red flag").run()
    assert at.session_state["view"] == "Ask"
    assert any("911" in e.value for e in at.error)
    assert len(at.chat_input) == 0


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("Too few nights", "Not enough data yet"),
        ("Fitbit sync failed", "Could not reach Fitbit"),
    ],
)
def test_failure_states_are_visible(state, expected):
    at = app()
    at.selectbox(key="demo").set_value(state).run()
    assert not at.exception
    assert expected in texts(at)


def test_live_answer_fallback_is_labeled():
    at = app()
    at.selectbox(key="demo").set_value("Live answer unavailable").run()
    go(at, "Ask").chat_input[0].set_value("What is a luteal phase?").run()
    assert any("Showing a fallback" in w.value for w in at.warning)


def test_summary_needs_two_warm_nights_to_call_it_a_pattern():
    records = fixture_records()
    assert warm_streak(records) == 1
    assert today_summary(fixture_estimate(), records)[0] == "Too early to tell"


def test_coverage_counts_missing_nights():
    est = fixture_estimate()
    assert "2 of 3" in coverage_line(est, fixture_records())
    assert "no nights" in coverage_line(est, [])


def test_dial_and_chart_have_text_alternatives_and_mark_missing_nights():
    records = fixture_records()
    assert "Likely window: Oct 17–21" in cycle_clock_svg(fixture_estimate(), records)
    assert "no data" in [row["label"] for row in nights_data(records)]
    assert "no data" in chart_alt(records)
    nights_chart(records).to_dict()  # builds a valid Vega-Lite spec


def test_chart_colours_warm_and_cool_nights_differently():
    sides = {row["label"]: row["side"] for row in nights_data(fixture_records())}
    assert "warm" in sides.values()
    assert sides["no data"] == "none"


# --- synthetic Maya in the app -------------------------------------------------------------


def test_maya_today_card_is_driven_by_her_phase():
    est, records = estimate_phase("synthetic-maya"), get_daily_records("synthetic-maya")
    assert est.source == "synthetic" and est.phase == "luteal" and est.cycle_day == 34
    assert est.ovulation_window is None  # calendar estimates carry no fertility timing (D25)
    headline, body = today_summary(est, records)
    assert headline != "Not enough data yet"
    assert "Day 34 · Likely luteal · Low confidence." in body
    assert not any(ch.isdigit() for ch in body.replace("Day 34", ""))  # no dates, no numbers


def test_unknown_phase_still_says_not_enough_data():
    est = fixture_estimate().model_copy(update={"phase": "unknown", "ovulation_window": None})
    assert today_summary(est, fixture_records())[0] == "Not enough data yet"


def test_nights_chart_shows_the_last_week():
    at = app()
    assert any(e.label == "See the last 7 nights" for e in at.expander)


def test_dial_never_puts_today_on_day_one_and_hides_an_empty_legend():
    from app.cycle_clock import DIAL_ROOM_DAYS, _point

    est = estimate_phase("synthetic-maya")
    svg = cycle_clock_svg(est, get_daily_records("synthetic-maya"))
    assert "Likely window</text>" not in svg  # no window drawn, so no legend for one
    x, _ = _point(est.cycle_day, est.cycle_day + DIAL_ROOM_DAYS, 118)
    assert x < 140  # left of the top: not on Day 1
    assert "Likely window</text>" in cycle_clock_svg(fixture_estimate(), fixture_records())


# --- source labels ---------------------------------------------------------------------------


def test_source_badge_names_each_source():
    assert "Synthetic data" in source_badge("synthetic")
    assert "Real data" in source_badge("real")
    assert "Real + synthetic data" in source_badge("real", "synthetic")
    assert view_source("synthetic", "synthetic") == "synthetic"
    assert set(SOURCE_BADGES) == {"real", "synthetic", "mixed"}


def test_source_badge_fails_loudly_on_bad_input():
    with pytest.raises(KeyError):
        source_badge("made-up")
    with pytest.raises(ValueError):
        view_source()


def test_every_data_view_on_today_is_labeled():
    at = app()
    badge = source_badge("synthetic")
    labeled = [m.value for m in at.markdown if badge in m.value]
    assert len(labeled) >= 3  # header, Cycle Clock, nights chart title
    assert "Synthetic Fitbit data · " in texts(at)  # the card's coverage line names it
    assert "SYNTHETIC DATA" not in texts(at)  # the old fixed header badge is gone


def test_header_follows_the_data_source(monkeypatch):
    import signals.stub

    real = [r.model_copy(update={"source": "real"}) for r in get_daily_records("synthetic-maya")]
    monkeypatch.setattr(signals.stub, "get_daily_records", lambda _user: real)
    at = app()
    assert any(source_badge("mixed") == m.value for m in at.markdown)


def test_ask_data_chips_use_the_same_badge(monkeypatch):
    from agent import router
    from rag.stub import retrieve as canned

    monkeypatch.setattr(router, "live_retrieve", canned)
    at = go(app(), "Ask")
    at.segmented_control(key="ask_mode").set_value("My own data").run()
    at.chat_input[0].set_value("How long is my cycle?").run()
    chips = [m.value for m in at.markdown if m.value.startswith("**From your data")]
    assert chips and all(source_badge("synthetic") in c for c in chips)
    assert not any("data: synthetic" in m.value for m in at.markdown)


# --- check-in pop-up ---------------------------------------------------------------------------


def test_checkin_popup_shows_once_per_session():
    at = app()
    assert "Not now" in [b.label for b in at.button]
    at.button(key="popup_later").click().run()
    assert not at.exception
    go(at, "Check-in")
    go(at, "Today")
    assert "Not now" not in [b.label for b in at.button]


def test_checkin_popup_saves():
    at = app()
    at.segmented_control(key="popup_energy").set_value(2)
    at.button(key=save_label("checkin_popup")).click().run()
    assert at.session_state["checkins"][date.today()].energy == 2
    assert any("Check-in saved" in s.value for s in at.success)


def test_checkin_popup_stays_out_of_demo_states():
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=10)
    at.session_state["demo"] = "Fitbit sync failed"
    at.run()
    assert "Not now" not in [b.label for b in at.button]


# --- tap-to-ask suggestions --------------------------------------------------------------------


def suggestion_cases():
    maya = (estimate_phase("synthetic-maya"), get_daily_records("synthetic-maya"))
    unknown = fixture_estimate().model_copy(
        update={"phase": "unknown", "cycle_day": None, "ovulation_window": None}
    )
    return [maya, (fixture_estimate(), fixture_records()), (unknown, fixture_records())]


@pytest.mark.parametrize("case", range(3))
def test_suggested_questions_pass_the_agents_own_rules(case):
    """Suggestions are fixed templates: never fertility timing, a red flag or a diagnosis."""
    est, records = suggestion_cases()[case]
    for question in all_suggestions(est, records):
        assert not is_fertility_timing(question), question
        assert safety.assess(safety.extract_facts(question)).safety == "none", question
        assert not any(phrase in question.lower() for phrase in BANNED), question


def test_every_tappable_night_names_its_date():
    from app.summary import night_topic

    for record in fixture_records():
        topic = night_topic(record)
        assert short_date(record.date) in topic.action and topic.source == record.source
