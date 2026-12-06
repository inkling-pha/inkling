"""Inline SVG for the Cycle Clock. A plain string, so no chart dependency."""

from datetime import timedelta
from html import escape
from math import cos, pi, sin

from app.summary import phase_label, window_text
from contracts import DailyRecord, PhaseEstimate

INK, BODY, PLUM, WINE, TRACK = "#231c2a", "#4e4558", "#8a3a68", "#7a1f3d", "#ece7ef"
DEFAULT_DIAL_DAYS = 30  # the contract has no cycle length yet, so the dial is drawn at 30 days
DIAL_ROOM_DAYS = 3  # past the default, keep room after today so it never lands back on Day 1


def _point(day: float, days: int, r: float) -> tuple[float, float]:
    angle = (day - 1) / days * 2 * pi - pi / 2  # day 1 at the top, clockwise
    return 150 + r * cos(angle), 150 + r * sin(angle)


def _arc(start: float, end: float, days: int, r: float, color: str, width: int) -> str:
    x1, y1 = _point(start, days, r)
    x2, y2 = _point(end, days, r)
    large = 1 if (end - start) / days > 0.5 else 0
    return (
        f'<path d="M{x1:.1f} {y1:.1f} A{r} {r} 0 {large} 1 {x2:.1f} {y2:.1f}" fill="none" '
        f'stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>'
    )


def cycle_clock_svg(est: PhaseEstimate, records: list[DailyRecord]) -> str:
    """The dial: today, any logged bleeding, and the likely window, all from the contracts."""
    day = est.cycle_day
    days = max(DEFAULT_DIAL_DAYS, (day or 0) + DIAL_ROOM_DAYS)
    start = est.as_of - timedelta(days=(day or 1) - 1)
    day_of = lambda d: (d - start).days + 1  # noqa: E731
    parts = [f'<circle cx="150" cy="150" r="118" fill="none" stroke="{TRACK}" stroke-width="22"/>']

    bleeding = [
        day_of(r.date)
        for r in records
        if r.checkin and r.checkin.bleeding not in (None, "none") and day_of(r.date) >= 1
    ]
    if bleeding:
        parts.append(_arc(min(bleeding), max(bleeding) + 0.8, days, 118, WINE, 8))
    if est.ovulation_window:
        lo, hi = day_of(est.ovulation_window.start), day_of(est.ovulation_window.end)
        parts.append(_arc(lo, max(hi, lo + 0.5), days, 118, PLUM, 22))
    if day:
        x, y = _point(day, days, 118)
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="{INK}" '
            'stroke="#fff" stroke-width="3"/>'
        )
    title = f"Day {day}" if day else "Day unknown"
    label = phase_label(est)
    alt = f"Cycle clock. {title}. {label}. Likely window: {window_text(est) or 'not enough data'}."
    return (
        f'<svg class="cycle-clock" viewBox="0 0 300 330" role="img" aria-label="{escape(alt)}" '
        'style="width:100%;max-width:250px;display:block;margin:auto">'
        + "".join(parts)
        + f'<text x="150" y="20" text-anchor="middle" font-size="13" fill="{BODY}">Day 1</text>'
        f'<text x="150" y="162" text-anchor="middle" font-size="46" font-weight="700" '
        f'fill="{INK}">{title if day else "Day –"}</text>'
        f'<text x="150" y="190" text-anchor="middle" font-size="16" font-weight="600" '
        f'fill="{PLUM}">{escape(label)}</text>'
        + _legend(est.ovulation_window is not None)
        + "</svg>"
    )


def _legend(has_window: bool) -> str:
    """Today, plus the likely window only when one is drawn."""
    today = (
        f'<circle cx="{192 if has_window else 136}" cy="317" r="6" fill="{INK}"/>'
        f'<text x="{204 if has_window else 148}" y="322" font-size="14" fill="{BODY}">Today</text>'
    )
    if not has_window:
        return today
    return (
        f'<rect x="58" y="312" width="18" height="10" rx="3" fill="{PLUM}"/>'
        f'<text x="82" y="322" font-size="14" fill="{BODY}">Likely window</text>' + today
    )
