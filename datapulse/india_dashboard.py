from datetime import datetime, timezone
from http.client import HTTPException

import pandas as pd
import plotly.express as px
import streamlit as st

from .india_feed import HUBS, IST, SOURCE, fetch_reports, latest_by_city, recent


@st.cache_data(ttl=300, max_entries=1, show_spinner=False)
def poll():
    try:
        return fetch_reports()
    except (OSError, ValueError, HTTPException):
        return None


def snapshot():
    result = poll()
    if result is not None:
        st.session_state["india_last_response"] = result
    return result is None, st.session_state.get("india_last_response")


def stamp(value):
    return value.astimezone(IST).strftime("%d %b %Y, %H:%M IST")


@st.fragment(run_every="5m")
def render(compact=False):
    failed, data = snapshot()
    if compact:
        st.subheader("India logistics update")
    else:
        st.caption("INDIA  /  AIRPORT OBSERVATIONS")
        st.title("India live insights")
    if failed:
        st.warning(
            "The weather feed is unavailable. "
            + (
                "Showing the last successful response."
                if data
                else "The next check is in five minutes."
            )
        )
    if not data:
        return
    checked, rows = data
    now = datetime.now(timezone.utc)
    latest = latest_by_city(rows)
    fresh = [r for r in latest.values() if recent(r, now)]
    winds = [r for r in fresh if r["wind"] is not None]
    st.caption(
        f"{len(fresh)} of {len(HUBS)} hubs reported within 90 minutes · Last successful check {stamp(checked)}"
    )
    if compact:
        if winds:
            peak = max(winds, key=lambda r: r["wind"])
            st.write(
                f"Highest reported sustained wind among current readings: {peak['city']}, {peak['wind']:g} kt at {stamp(peak['observed'])}."
            )
        st.caption("Open India live insights for six-hour trends and station reports.")
        return
    st.markdown(
        "Airport stations report observed conditions throughout the day. This page checks for new reports every five minutes while open. [NOAA Aviation Weather Center](https://aviationweather.gov/data/api/)"
    )
    if not rows:
        st.info("No observations were returned for the six-hour window.")
        return
    table = []
    for code, city in HUBS.items():
        row = latest.get(city)
        table.append(
            {
                "Hub": city,
                "Station": code,
                "Report": ("Recent" if recent(row, now) else "Delayed")
                if row
                else "Missing",
                "Observed (IST)": stamp(row["observed"]) if row else None,
                "Temperature (°C)": row["temp"] if row else None,
                "Sustained wind (kt)": row["wind"] if row else None,
            }
        )
    st.dataframe(table, hide_index=True)
    st.subheader("Six-hour observations")
    metric = st.segmented_control(
        "Measure",
        ["Temperature (°C)", "Sustained wind (kt)"],
        default="Temperature (°C)",
        selection_mode="single",
    )
    field = "wind" if metric == "Sustained wind (kt)" else "temp"
    label = "Sustained wind (kt)" if field == "wind" else "Temperature (°C)"
    frame = pd.DataFrame(
        [
            {
                "Hub": r["city"],
                "Time (IST)": r["observed"].astimezone(IST).replace(tzinfo=None),
                label: r[field],
            }
            for r in rows
            if r[field] is not None and (now - r["observed"]).total_seconds() <= 21600
        ]
    )
    if not frame.empty:
        fig = px.line(frame, x="Time (IST)", y=label, color="Hub", markers=True)
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("No observations for this measure in the last six hours.")
    with st.expander("Inspect a station report"):
        city = st.selectbox("Airport", sorted(latest))
        st.caption(stamp(latest[city]["observed"]))
        st.code(latest[city]["raw"] or "Raw report unavailable.", language=None)
