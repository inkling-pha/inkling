"""Interface contracts between layers. Single source of truth.

v0.2 (D33, D38, D42): adds `response_type`, `decline_reason`, `general_tips` and mode "both" to
AgentResponse, and the CycleHistory contract. Still a draft: fields change as we learn.

Changing a model? Update the matching fixture in contracts/fixtures/ in the same PR,
bump SCHEMA_VERSION, and add an entry to docs/decisions.md.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "0.2"

DataSource = Literal["real", "synthetic"]
MixedSource = Literal["real", "synthetic", "mixed"]
Bleeding = Literal["none", "spot", "light", "medium", "heavy"]
Phase = Literal["menstrual", "follicular", "ovulatory", "luteal", "unknown"]
Safety = Literal["none", "caution", "red_flag"]
Mode = Literal["education", "summary", "both"]  # from what the answer cites (D30)
ResponseType = Literal["answer", "decline", "escalate"]
DeclineReason = Literal[
    "out_of_scope", "no_sources", "not_enough_data", "fertility_timing", "no_consent"
]


class Contract(BaseModel):
    # Unknown fields are an error, so contract drift fails loudly instead of silently.
    model_config = ConfigDict(extra="forbid")
    schema_version: str = SCHEMA_VERSION


# --- signals -> agent ---------------------------------------------------------


class CheckIn(Contract):
    """The 15-second self-report. Every field is optional: a skipped question is None."""

    energy: int | None = Field(None, ge=1, le=5)
    bleeding: Bleeding | None = None
    pain: int | None = Field(None, ge=0, le=10)
    symptoms: list[str] = []
    bc_taken: bool | None = None  # birth control taken today; None = not on BC or not logged


class DailyRecord(Contract):
    """One user-day. Missing wearable values are None, never 0."""

    user_id: str
    date: date
    rhr_bpm: float | None = None
    hrv_rmssd_ms: float | None = None
    skin_temp_dev_c: float | None = None  # deviation from personal baseline, degrees C
    sleep_min: int | None = None
    steps: int | None = None
    checkin: CheckIn | None = None
    source: DataSource


class OvulationWindow(Contract):
    start: date
    end: date

    @model_validator(mode="after")
    def _ordered(self):
        if self.end < self.start:
            raise ValueError("ovulation_window.end is before start")
        return self


class PhaseEstimate(Contract):
    """Best guess plus honest uncertainty. A wide window or phase='unknown' is a valid answer."""

    user_id: str
    as_of: date
    phase: Phase
    cycle_day: int | None = Field(None, ge=1)
    ovulation_est_date: date | None = None
    ovulation_window: OvulationWindow | None = None
    confidence: float = Field(ge=0, le=1)
    method: Literal["calendar", "wearable"]
    signals_used: list[str] = []
    source: MixedSource
    chart_ref: str | None = None  # key the app resolves to a chart, e.g. "cycle_clock"


class Cycle(Contract):
    """One cycle: from a period start to the day before the next. The latest may still be going."""

    start: date
    period_end: date  # last logged bleeding day of the period that starts the cycle
    period_days: int = Field(ge=1)
    length_days: int | None = Field(None, ge=1)  # None while the cycle is still going

    @model_validator(mode="after")
    def _ordered(self):
        if self.period_end < self.start:
            raise ValueError("period_end is before start")
        return self


class CycleHistory(Contract):
    """Her logged cycles, for the context card (D14), Trends (D32) and history red flags (D5).

    Returned by signals.cycle_history(user_id). Trends lines DailyRecords up by cycle day from
    these starts, so the chart and the agent use the same boundaries. The usual lengths are None
    until she has enough finished cycles of her own; `cycles_used` says how many they're based on.
    """

    user_id: str
    as_of: date
    cycles: list[Cycle] = []  # oldest first
    usual_cycle_days: int | None = Field(None, ge=1)
    usual_period_days: int | None = Field(None, ge=1)
    cycles_used: int = Field(0, ge=0)  # finished cycles behind usual_cycle_days
    source: MixedSource


# --- rag -> agent -------------------------------------------------------------


class Evidence(Contract):
    """One retrieved, citable chunk. Returned by rag.retrieve(query, user_context)."""

    doc_id: str
    chunk_id: str
    source_org: str  # must be on the trusted-source whitelist
    title: str
    url: str
    snippet: str
    retrieved_at: datetime


# --- agent -> app -------------------------------------------------------------


class DataChip(Contract):
    label: str
    value: str
    chart_ref: str | None = None
    source: MixedSource


class Escalation(Contract):
    reason: str
    summary_pdf: str | None = None  # path or URL to the clinician summary
    nearby_care: str | None = None


class AgentResponse(Contract):
    mode: Mode
    response_type: ResponseType
    decline_reason: DeclineReason | None = None  # set exactly when response_type is "decline"
    text: str
    evidence_chips: list[Evidence] = []
    data_chips: list[DataChip] = []
    uncertainty_note: str = Field(min_length=1)
    safety: Safety
    escalation: Escalation | None = None
    fallback_used: bool = False  # true when a cached/canned path answered instead of the live one
    # "General tip, not from our sources" (D38): 1-2 short options, only on a plain answer,
    # never on a fallback (the LLM answer it came with was dropped).
    general_tips: list[str] = Field([], max_length=2)

    @model_validator(mode="after")
    def _consistent(self):
        if self.safety == "red_flag" and self.escalation is None:
            raise ValueError("safety='red_flag' requires an escalation")
        if (self.response_type == "escalate") != (self.safety == "red_flag"):
            raise ValueError("response_type='escalate' exactly when safety='red_flag'")
        if (self.response_type == "decline") != (self.decline_reason is not None):
            raise ValueError("decline_reason is set exactly when response_type='decline'")
        if self.general_tips and (
            self.response_type != "answer" or self.safety != "none" or self.fallback_used
        ):
            raise ValueError("general_tips only on a live answer with safety='none' (D38)")
        return self
