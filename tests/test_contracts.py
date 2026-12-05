from datetime import date

import pytest
from pydantic import ValidationError

from contracts import (
    SCHEMA_VERSION,
    AgentResponse,
    CheckIn,
    CycleHistory,
    DailyRecord,
    Evidence,
    PhaseEstimate,
    load_fixture,
)
from signals import cycle


def test_fixtures_validate():
    for r in load_fixture("daily_records"):
        DailyRecord.model_validate(r)
    PhaseEstimate.model_validate(load_fixture("phase_estimate"))
    for e in load_fixture("evidence"):
        Evidence.model_validate(e)
    AgentResponse.model_validate(load_fixture("agent_response"))
    CycleHistory.model_validate(load_fixture("cycle_history"))


def test_fixtures_are_synthetic():
    assert all(r["source"] == "synthetic" for r in load_fixture("daily_records"))
    assert load_fixture("phase_estimate")["source"] == "synthetic"
    assert load_fixture("cycle_history")["source"] == "synthetic"


def test_red_flag_requires_escalation():
    bad = {**load_fixture("agent_response"), "safety": "red_flag", "escalation": None}
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(bad)


def test_unknown_fields_rejected():
    with pytest.raises(ValidationError):
        PhaseEstimate.model_validate({**load_fixture("phase_estimate"), "surprise": 1})


def _response(**changes) -> dict:
    return {**load_fixture("agent_response"), "general_tips": [], **changes}


def test_schema_version_is_v0_2():
    assert SCHEMA_VERSION == "0.2"


def test_escalate_exactly_when_red_flag():
    esc = {"reason": "test"}
    AgentResponse.model_validate(
        _response(response_type="escalate", safety="red_flag", escalation=esc)
    )
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(
            _response(response_type="answer", safety="red_flag", escalation=esc)
        )
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(_response(response_type="escalate", safety="none"))


def test_decline_reason_exactly_when_declining():
    AgentResponse.model_validate(_response(response_type="decline", decline_reason="no_sources"))
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(_response(response_type="decline"))
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(_response(decline_reason="no_sources"))
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(_response(response_type="decline", decline_reason="other"))


def test_mode_can_be_both():
    AgentResponse.model_validate(_response(mode="both"))


@pytest.mark.parametrize(
    "changes",
    [
        {"safety": "caution"},
        {"response_type": "decline", "decline_reason": "no_sources"},
        {"response_type": "escalate", "safety": "red_flag", "escalation": {"reason": "t"}},
        {"fallback_used": True},
    ],
)
def test_general_tips_only_on_a_plain_answer(changes):
    """D38: no tip on a caution, a decline or a red flag. Nor on a fallback, whose LLM answer
    was dropped."""
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(_response(general_tips=["rest"], **changes))


def test_at_most_two_general_tips():
    AgentResponse.model_validate(_response(general_tips=["a", "b"]))
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(_response(general_tips=["a", "b", "c"]))


def _bleed(days: list[date]) -> dict[date, CheckIn]:
    return {d: CheckIn(bleeding="medium") for d in days}


def test_cycle_history_lists_cycles_and_waits_for_two_of_her_own():
    one = _bleed([date(2026, 9, 1), date(2026, 9, 2), date(2026, 10, 1)])
    h = cycle.cycle_history("u", date(2026, 10, 10), one, "synthetic")
    assert [(c.start, c.length_days) for c in h.cycles] == [
        (date(2026, 9, 1), 30),
        (date(2026, 10, 1), None),
    ]
    assert h.cycles[0].period_days == 2
    assert h.usual_cycle_days is None and h.cycles_used == 0  # one finished cycle isn't enough

    two = one | _bleed([date(2026, 10, 29)])
    h = cycle.cycle_history("u", date(2026, 11, 5), two, "synthetic")
    assert h.usual_cycle_days == 29 and h.cycles_used == 2  # median of 30 and 28
    assert h.source == "synthetic"


def test_cycle_history_with_no_periods_is_empty():
    h = cycle.cycle_history("u", date(2026, 10, 10), {}, "synthetic")
    assert h.cycles == [] and h.usual_cycle_days is None and h.usual_period_days is None


def test_cycle_history_with_nothing_stored_is_not_labeled_real(monkeypatch):
    monkeypatch.setattr(cycle.store, "load_checkins", lambda *a: {})
    monkeypatch.setattr(cycle.store, "data_sources", lambda u: set())
    assert cycle.cycle_history("nobody", date(2026, 10, 10)).source == "synthetic"
