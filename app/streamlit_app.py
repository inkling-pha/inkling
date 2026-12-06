"""Inkling UI. Run from the repo root: python -m streamlit run app/streamlit_app.py

Every view shows a source, a limit and a next action (slides-08 p.15, p.26). Data comes through
the contracts, so real layers can replace the stubs without touching this file. What's still
mocked is labeled on screen. Every data view carries the same source badge (`source_badge`), so
synthetic data never passes for real.
"""

import sys
from datetime import date
from pathlib import Path

# Streamlit Cloud runs `streamlit run app/streamlit_app.py`, which doesn't put the repo root on
# the import path. Add it so `agent`, `contracts` and `signals` import the same way everywhere.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from agent.router import respond  # noqa: E402
from app.cycle_clock import cycle_clock_svg  # noqa: E402
from app.nights_chart import SELECTION, chart_alt, nights_chart  # noqa: E402
from app.summary import (  # noqa: E402
    LIMIT,
    AskTopic,
    card_topic,
    coverage_line,
    dial_topic,
    long_date,
    night_topic,
    short_date,
    source_badge,
    today_summary,
    view_source,
)
from contracts import AgentResponse, CheckIn, DailyRecord, Escalation, PhaseEstimate  # noqa: E402
from signals.stub import estimate_phase, get_daily_records  # noqa: E402

USER_ID = "synthetic-maya"
NIGHTS_SHOWN = 7  # a week of columns still fits a 390-px phone
VIEWS = ["Today", "Check-in", "Ask"]  # Trends joins here once contracts v0.2 lands (D32)
ASK_MODES = ["General question", "My own data"]
DEMO_STATES = [
    "Normal",
    "Too few nights",
    "Fitbit sync failed",
    "Live answer unavailable",
    "Red flag",
]
BLEEDING = {
    "None": "none",
    "Spotting": "spot",
    "Light": "light",
    "Medium": "medium",
    "Heavy": "heavy",
}
PAIN = {"None": 0, "Mild": 3, "Moderate": 6, "Severe": 9}  # pain scale still open, see D25
SYMPTOMS = ["Bloating", "Cramps", "Headache", "Tender breasts", "Trouble sleeping"]
SUGGESTED = ["Is a late period normal for me?", "Why do I feel so tired this week?"]
# Minimal CSS: page width, comfortable tap targets, caption contrast, and a smaller dial on phones.
CSS = """
<style>
.block-container {max-width: 960px; padding-top: 3rem;}
.stButton button, .stFormSubmitButton button {min-height: 44px;}
@media (max-width: 640px) {
  .block-container {padding-top: 1rem;}
  h1 {font-size: 1.8rem !important; padding: 0 !important;}
  svg.cycle-clock {max-width: 200px !important;}
}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
  color: #4e4558 !important; opacity: 1 !important;
}
</style>
"""
SESSION_DEFAULTS = {
    "view": "Today",
    "demo": "Normal",
    "ask_mode": ASK_MODES[0],
    "checkins": {},
    "chat": [],
    "popup_state": "not shown",  # not shown -> open -> closed, once per session
}


def go_to(view: str) -> None:
    st.session_state.view = view


def ask_about(topic: AskTopic) -> None:
    """Tap-to-ask: open Ask with this item quoted. It's about her data, so use her data."""
    st.session_state.ask_topic = topic
    st.session_state.ask_mode = "My own data"
    st.session_state.view = "Ask"


def clear_topic() -> None:
    st.session_state.pop("ask_topic", None)


def ask_button(topic: AskTopic, key: str, **kwargs) -> None:
    st.button(
        topic.action,
        key=key,
        icon=":material/chat_bubble:",
        on_click=ask_about,
        args=(topic,),
        **kwargs,
    )


def on_demo_change() -> None:
    if st.session_state.demo == "Red flag":
        st.session_state.view = "Ask"


def reset_demo() -> None:
    st.session_state.demo = "Normal"


def load_data(demo: str) -> tuple[PhaseEstimate, list[DailyRecord]]:
    est = estimate_phase(USER_ID)
    records = get_daily_records(USER_ID)
    if demo == "Too few nights":
        records = records[:1]
        est = est.model_copy(
            update={
                "phase": "unknown",
                "ovulation_est_date": None,
                "ovulation_window": None,
                "confidence": 0.1,
                "method": "calendar",
                "signals_used": [],
            }
        )
    elif demo == "Fitbit sync failed":
        records = records[:-1]
    return est, records


def red_flag_response() -> AgentResponse:
    """Preview only, for the demo selector. The real router (agent.router, D5) fires the same way
    from the chat input itself now — try asking about soaking a pad hourly."""
    return AgentResponse(
        mode="summary",
        text="Soaking a pad every hour is something a clinician should look at. "
        "Inkling can’t assess this and won’t try to explain it here.",
        uncertainty_note="Triggered by a safety rule, not the AI.",
        safety="red_flag",
        escalation=Escalation(
            reason="This is worth getting care today.",
            nearby_care="Contact campus health or an urgent care clinic today.",
        ),
    )


def header(source: str) -> None:
    """Title, the source of the data she's looking at, and the tabs."""
    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        st.title("Inkling", width="content")
        st.markdown(source_badge(source), width="content")
    st.segmented_control(
        "Go to",
        VIEWS,
        key="view",
        required=True,
        label_visibility="collapsed",
        width="stretch",
    )


def demo_control() -> None:
    """Last on the page, so her data comes first on a phone (slides-08 p.15)."""
    with st.expander("Demo · preview other states", icon=":material/science:"):
        st.selectbox(
            "State to preview",
            DEMO_STATES,
            key="demo",
            on_change=on_demo_change,
            help="Forces a failure or safety state for testing and the mock demo.",
        )


def footer() -> None:
    st.caption("Patterns, not a diagnosis. Inkling isn’t a medical device.")


def nights_view(records: list[DailyRecord]) -> None:
    st.markdown(f"**Skin temp vs. your usual (°C)** {source_badge(*(r.source for r in records))}")
    event = st.altair_chart(
        nights_chart(records),
        key="nights_chart",
        on_select="rerun",
        selection_mode=SELECTION,
        width="stretch",
        alt=chart_alt(records),
    )
    picked = event.selection.get(SELECTION) if event else None
    by_date = {r.date.isoformat(): r for r in records}
    record = by_date.get(picked[0].get("date")) if picked else None
    if record:
        ask_button(night_topic(record), key="ask_night", type="secondary", width="stretch")
    else:
        st.caption("Tap a night to ask about it.")


def today_view(est: PhaseEstimate, records: list[DailyRecord], demo: str) -> None:
    if demo == "Fitbit sync failed":
        st.warning(
            f"Could not reach Fitbit. Showing cached data through {short_date(records[-1].date)}."
        )
        st.button("Retry sync", on_click=reset_demo)
    dial, card = st.columns(2, gap="medium")
    with dial:
        st.markdown(cycle_clock_svg(est, records), unsafe_allow_html=True)
        st.markdown(source_badge(est.source), text_alignment="center")
        with st.container(horizontal_alignment="center"):
            ask_button(dial_topic(est), key="ask_dial", type="tertiary")
    headline, body = today_summary(est, records)
    with card.container(border=True):
        st.subheader(headline)
        st.write(body)
        st.markdown(f"**{coverage_line(est, records)}**")  # source + coverage label the card
        st.caption(LIMIT)
        recent = records[-NIGHTS_SHOWN:]
        with st.expander(f"See the last {len(recent)} nights"):
            nights_view(recent)
            latest = next((r for r in reversed(records) if r.rhr_bpm is not None), None)
            if latest:
                st.caption(f"Resting HR {latest.rhr_bpm:.0f} bpm on {short_date(latest.date)}")
    ask_button(card_topic(est, records), key="ask_card", type="primary", width="stretch")
    st.button(
        f"Check in for {long_date(est.as_of)}",
        icon=":material/edit_note:",
        on_click=go_to,
        args=("Check-in",),
        width="stretch",
    )


def save_checkin(day: date, checkin: CheckIn) -> None:
    saved = st.session_state.checkins
    st.session_state.last_save = (day, saved.get(day))
    saved[day] = checkin


def undo_checkin() -> None:
    day, previous = st.session_state.pop("last_save")
    if previous is None:
        del st.session_state.checkins[day]
    else:
        st.session_state.checkins[day] = previous


def checkin_form(day: date, form: str, prefix: str = "") -> bool:
    """The 15-second check-in. Shared by the Check-in tab and the pop-up. True once saved."""
    with st.form(form):
        bleeding = st.segmented_control("Bleeding", list(BLEEDING), key=f"{prefix}bleeding")
        energy = st.segmented_control(
            "Energy (1 low, 5 high)", [1, 2, 3, 4, 5], key=f"{prefix}energy"
        )
        pain = st.segmented_control("Pain", list(PAIN), key=f"{prefix}pain")
        symptoms = st.multiselect("Anything else?", SYMPTOMS, key=f"{prefix}symptoms")
        submitted = st.form_submit_button(
            f"Save check-in for {long_date(day)}", type="primary", width="stretch"
        )
    if submitted:
        save_checkin(
            day,
            CheckIn(
                energy=energy,
                bleeding=BLEEDING[bleeding] if bleeding else None,
                pain=PAIN[pain] if pain else None,
                symptoms=[s.lower() for s in symptoms],
            ),
        )
    return submitted


def saved_status(prefix: str = "", on_done=None) -> bool:
    """Saved date + Undo (slides-08 p.30). Returns True when she taps Done."""
    if "last_save" not in st.session_state:
        return False
    saved_day = st.session_state.last_save[0]
    st.success(f"Check-in saved for {long_date(saved_day)}")
    checkin = st.session_state.checkins[saved_day]
    if checkin.bleeding == "heavy" or (checkin.pain or 0) >= PAIN["Severe"]:
        st.warning(
            "Very heavy bleeding or severe pain is worth asking a clinician about. "
            "If you feel faint or dizzy, call 911 or go to an emergency room."
        )
    undo, done = st.columns(2)
    undo.button("Undo", key=f"{prefix}undo", on_click=undo_checkin, width="stretch")
    return done.button("Done", key=f"{prefix}done", on_click=on_done, width="stretch")


SESSION_ONLY = "Kept for this session only. Nothing is shared. Saving between visits is not built."


def checkin_view(est: PhaseEstimate) -> None:
    day = est.as_of
    st.subheader(f"Check-in for {long_date(day)}")
    st.caption("About 15 seconds. Skip anything.")
    checkin_form(day, "checkin")
    saved_status(on_done=lambda: go_to("Today"))
    st.caption(SESSION_ONLY)


def close_popup() -> None:
    st.session_state.popup_state = "closed"


@st.dialog("How are you today?", on_dismiss=close_popup)
def checkin_dialog(day: date) -> None:
    """Asked once per session on open, if she hasn't checked in yet this session (demo rule (a):
    check-ins aren't stored yet, so Maya always sees it)."""
    st.caption(f"Check-in for {long_date(day)}. About 15 seconds. Skip anything.")
    checkin_form(day, "checkin_popup", prefix="popup_")
    if saved_status(prefix="popup_", on_done=close_popup):
        st.rerun()
    if "last_save" not in st.session_state and st.button(
        "Not now", key="popup_later", on_click=close_popup, type="tertiary", width="stretch"
    ):
        st.rerun()
    st.caption(SESSION_ONLY + " You can check in any time from the Check-in tab.")


def maybe_prompt_checkin(est: PhaseEstimate, demo: str) -> None:
    """Open on the first visit to Today, then stay open across reruns until she saves, taps
    "Not now" or closes it. It never comes back in the same session."""
    state = st.session_state
    if state.popup_state == "not shown":
        if demo != "Normal" or state.view != "Today" or est.as_of in state.checkins:
            return
        state.popup_state = "open"
    if state.popup_state == "open":
        checkin_dialog(est.as_of)


def render_response(r: AgentResponse) -> None:
    if r.fallback_used:
        st.warning("Live answer unavailable. Showing a fallback, not an AI-written answer.")
    if r.safety == "red_flag":
        st.error(f"**Paused: this needs a person. {r.escalation.reason}**")
        st.write(r.text)
        st.error(
            "If you feel faint, dizzy or short of breath, call 911 or go to an emergency room."
        )
        if r.escalation.nearby_care:
            st.markdown(f"**Next step:** {r.escalation.nearby_care}")
        st.caption(r.uncertainty_note)
        return
    if r.safety == "caution":
        st.warning("Worth asking a clinician about.")
    st.write(r.text)
    for chip in r.data_chips:
        st.markdown(f"**From your data · {chip.label}:** {chip.value} {source_badge(chip.source)}")
    for i, ev in enumerate(r.evidence_chips, 1):
        st.markdown(f"**[{i}] From trusted sources:** [{ev.source_org}: {ev.title}]({ev.url})")
        with st.expander("See the passage"):
            st.write(ev.snippet)
    st.caption(r.uncertainty_note)


def quote_block(topic: AskTopic) -> None:
    """What she tapped, quoted above the input (like replying to part of a message)."""
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center", wrap=False):
            st.markdown(
                f":material/format_quote: **Asking about:** {topic.quote} "
                f"{source_badge(topic.source)}"
            )
            st.button(
                ":material/close:",
                key="clear_topic",
                on_click=clear_topic,
                type="tertiary",
                help="Stop asking about this",
            )


def ask_view(demo: str) -> None:
    if demo == "Red flag":
        st.chat_message("user").write(
            "I’ve been soaking through a pad every hour since this morning"
        )
        render_response(red_flag_response())
        st.caption("Preview of the red-flag state, forced here for the demo.")
        st.button("Back to chat", on_click=reset_demo)
        return

    st.info(
        "Prototype: the fertility guard and red-flag/caution rules (D5, D25) are live. "
        "Education answers are written by an LLM from the trusted sources only, and cite them. "
        "If it is down, you see what our sources say, word for word."
    )
    st.segmented_control("What are you asking about?", ASK_MODES, key="ask_mode", required=True)
    topic = st.session_state.get("ask_topic")
    if topic:
        quote_block(topic)
    with st.container(horizontal=True):
        for i, prompt in enumerate(topic.suggestions if topic else SUGGESTED):
            if st.button(prompt, key=f"suggest_{i}"):
                st.session_state.pending = prompt
    typed = st.chat_input("Ask about your cycle…")
    question = typed or st.session_state.pop("pending", None)
    if question:
        mode = "education" if st.session_state.ask_mode == ASK_MODES[0] else "summary"
        with st.spinner("Checking sources…"):
            # Only her question goes to the agent; the quote is on screen only until the agent
            # can take it as context (respond() has no context argument yet).
            r = respond(question, mode=mode)
        if demo == "Live answer unavailable":
            r = r.model_copy(update={"fallback_used": True})
        st.session_state.chat.append((question, r, topic.quote if topic else None))
        clear_topic()
        st.rerun()
    for asked, r, quote in reversed(st.session_state.chat):
        with st.chat_message("user"):
            if quote:
                st.caption(f"Re: {quote}")
            st.write(asked)
        with st.chat_message("assistant"):
            render_response(r)


st.set_page_config(page_title="Inkling", page_icon="🌙", layout="centered")
st.markdown(CSS, unsafe_allow_html=True)
for key, default in SESSION_DEFAULTS.items():
    st.session_state.setdefault(key, default)

demo = st.session_state.demo
estimate, nights = load_data(demo)
header(view_source(estimate.source, *(r.source for r in nights)))
maybe_prompt_checkin(estimate, demo)
if st.session_state.view == "Today":
    today_view(estimate, nights, demo)
elif st.session_state.view == "Check-in":
    checkin_view(estimate)
else:
    ask_view(demo)
footer()
demo_control()
