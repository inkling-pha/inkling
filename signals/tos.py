"""The "three-over-six" (TOS) rule: a decades-old, clinically validated temperature-shift test
for ovulation (Barrett & Marshall 1969, refined by McCarthy & Rockette 1983) — a different, more
specific rule than detector.py's baseline/recent-median comparison. A wrist-temperature wearable
study found it catches the shift in 82% of cycles (vs detector.py's 70% and the ML models' ~77%
on held-out mcPHASES test people, evals/signals/run.py and run_phase_model.py) — worth trying
head-to-head rather than assuming our hand-rolled baseline/recent comparison is as good as an
established clinical method.

A day is "luteal-like" when it, and the two days before it, are *all* above the highest reading
in the six days before that — by at least `threshold` (the clinical rule uses 0.3 C on oral BBT;
evals/signals/run_tos.py tunes the threshold's scale on train only, same discipline as
detector.py's own held-out grid search). Classically temperature-only — unlike detector.py, this
doesn't vote across signals.

Only past and present nights are used, same look-back-only spirit as detector.py (D34).
"""

from __future__ import annotations

from datetime import date, timedelta

from contracts import DailyRecord

SIX_DAYS = 6
MIN_SIX_NIGHTS = 4  # fewer than this and the six-day baseline is too thin to trust
THRESHOLD = 0.3  # the clinical rule's margin, in the signal's own units
FIELD = "skin_temp_dev_c"
DIRECTION = 1  # temperature rises in the luteal phase


def _shifted(values: dict[date, float], day: date, direction: int, threshold: float) -> bool | None:
    """True if `day` and the two days before it are all past the six days before *that* (in the
    luteal direction) by threshold. None without enough history to tell."""
    three_days = [day - timedelta(days=i) for i in (2, 1, 0)]
    if any(d not in values for d in three_days):
        return None
    six_start = three_days[0] - timedelta(days=SIX_DAYS)
    six_end = three_days[0] - timedelta(days=1)
    six = [v for d, v in values.items() if six_start <= d <= six_end]
    if len(six) < MIN_SIX_NIGHTS:
        return None
    baseline_extreme = max(six) if direction > 0 else min(six)
    return all(direction * (values[d] - baseline_extreme) > threshold for d in three_days)


def detect(
    records: list[DailyRecord],
    field: str = FIELD,
    direction: int = DIRECTION,
    threshold: float = THRESHOLD,
) -> dict[date, bool | None]:
    """date -> luteal_like or None ("not enough data yet"), per the three-over-six rule."""
    values = {r.date: getattr(r, field) for r in records if getattr(r, field) is not None}
    days = sorted({r.date for r in records})
    return {day: _shifted(values, day, direction, threshold) for day in days}
