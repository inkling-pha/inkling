"""The "last N nights" chart: skin temp vs. her usual, one tappable column per night.

Altair ships with Streamlit, so this adds no dependency. Tapping a night selects it, and the app
offers "Ask about <date>" (tap-to-ask). Change from her baseline is diverging data: warm and cool
poles around a zero line (slides-08 p.35), checked with the dataviz palette validator against the
app background. Every bar keeps its number, so colour never carries the meaning alone (p.34).
Missing nights say "no data" instead of showing 0.
"""

import altair as alt

from app.summary import short_date
from contracts import DailyRecord

WARM, COOL = "#c0583a", "#2f74b5"  # validated pair on #f7f5f8: contrast, chroma, CVD all pass
INK, BODY, GRID = "#231c2a", "#4e4558", "#d9d2de"
SELECTION = "night"  # the selection name the app reads back from st.altair_chart
HEIGHT = 170
BAR_SIZE = 22  # thin marks: capped under 24 px so each column keeps some air


def nights_data(records: list[DailyRecord]) -> list[dict]:
    """One row per night, in order. Missing values stay None and get a "no data" label."""
    rows = []
    for i, r in enumerate(records):
        dev = r.skin_temp_dev_c
        rows.append(
            {
                "order": i,
                "day": short_date(r.date),
                "date": r.date.isoformat(),
                "dev": dev,
                "label": "no data" if dev is None else _signed(dev),
                "side": "none" if dev is None else ("warm" if dev >= 0 else "cool"),
            }
        )
    return rows


def nights_chart(records: list[DailyRecord]) -> alt.LayerChart:
    rows = nights_data(records)
    devs = [r["dev"] for r in rows if r["dev"] is not None]
    lo, hi = min([0.0, *devs]), max([0.0, *devs])
    pad = max(hi - lo, 0.3) * 0.2  # room past each bar end for its number
    lo, hi = lo - pad, hi + pad
    x = alt.X(
        "day:N",
        sort=alt.SortField("order"),
        title=None,
        axis=alt.Axis(labelAngle=0, labelColor=BODY, ticks=False, domain=False, labelFontSize=12),
    )
    y_scale = alt.Scale(domain=[lo, hi])
    # Numbers sit just past the bar's end; "no data" sits on the zero line.
    for r in rows:
        dev = r["dev"]
        r["pos"] = pad / 2 if dev is None else dev + (pad / 2 if dev >= 0 else -pad / 2)
    pick = alt.selection_point(
        name=SELECTION, fields=["date"], on="click", clear="dblclick", empty=False
    )
    base = alt.Chart(alt.Data(values=rows)).encode(x=x)

    # A full-height column per night: a bigger hit target than the bar, and the only way to tap a
    # night with no data. Invisible until tapped, then a soft tint marks the chosen night. (The
    # selection lives on this layer only: a condition on it from another layer blanks the chart.)
    hit = (
        base.mark_bar(color=INK)
        .encode(
            y=alt.value(0),
            y2=alt.value(HEIGHT),
            opacity=alt.condition(pick, alt.value(0.08), alt.value(0.001)),
            tooltip=[alt.Tooltip("day:N", title="Night"), alt.Tooltip("label:N", title="°C")],
        )
        .add_params(pick)
    )
    # Its own one-row chart with a field, so the rule spans the full width. (A `datum` rule, or
    # one sharing the per-night x, blanks the whole layered chart in Streamlit.)
    zero = (
        alt.Chart(alt.Data(values=[{"zero": 0}]))
        .mark_rule(color=GRID)
        .encode(y=alt.Y("zero:Q", scale=y_scale, axis=None))
    )
    bars = (
        base.transform_filter("datum.dev !== null")
        .mark_bar(size=BAR_SIZE, cornerRadiusEnd=4)
        .encode(
            y=alt.Y("dev:Q", scale=y_scale, axis=None),
            y2=alt.datum(0),
            color=alt.Color(
                "side:N",
                scale=alt.Scale(domain=["warm", "cool"], range=[WARM, COOL]),
                legend=None,
            ),
            tooltip=[alt.Tooltip("day:N", title="Night"), alt.Tooltip("label:N", title="°C")],
        )
    )
    labels = base.mark_text(fontSize=12, color=INK).encode(
        y=alt.Y("pos:Q", scale=y_scale, axis=None), text="label:N"
    )
    return (
        alt.layer(zero, bars, labels, hit)
        .properties(height=HEIGHT)
        .configure_view(stroke=None)
        .configure_axis(grid=False)
    )


def _signed(dev: float) -> str:
    """+0.4 / -0.2, and a plain 0.0 for values that round to zero (never "-0.0")."""
    rounded = round(dev, 1)
    return "0.0" if rounded == 0 else f"{rounded:+.1f}"


def chart_alt(records: list[DailyRecord]) -> str:
    """Text alternative for screen readers: every night's value, in words."""
    nights = ", ".join(f"{r['day']} {r['label']}" for r in nights_data(records))
    return f"Skin temperature compared with your usual, in degrees C, by night: {nights}."
