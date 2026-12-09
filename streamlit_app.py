import logging
from pathlib import Path

import streamlit as st

from datapulse import dashboard as ui
from datapulse import india
from datapulse.database import setting

st.set_page_config(
    page_title="DataPulse · Commerce intelligence",
    page_icon=":material/monitoring:",
    layout="wide",
)
st.html("""<style>
[data-testid="stMetric"]{background-color:var(--st-secondary-background-color)}
h1{letter-spacing:-.045em} h3{letter-spacing:-.025em}
.brand{font-size:1.85rem;font-weight:750;letter-spacing:-.055em;margin-bottom:1.6rem}
.brand span{color:#67dbca}
</style>""")
st.html(Path(__file__).parent / "datapulse" / "theme.html", unsafe_allow_javascript=True)
st.sidebar.html('<div class="brand">Data<span>Pulse</span></div>')
dataset = st.sidebar.radio("Dataset", ["Olist historical", "India payments", "ONDC retail"])
if dataset == "India payments":
    view = st.radio("Payments view", ["UPI App Comparison", "PhonePe Pulse"], horizontal=True)
    if view == "UPI App Comparison":
        india.upi_comparison()
    else:
        india.phonepe()
    st.stop()
if dataset == "ONDC retail":
    india.ondc()
    st.stop()
pages = [
    "Overview",
    "Data ingestion",
    "ETL pipeline",
    "Data quality",
    "Data explorer",
    "SQL analytics",
    "System monitoring",
]
with st.sidebar.expander("Olist tools"):
    page = st.selectbox("View", pages)
readonly = setting("READ_ONLY", "false").lower() == "true"
try:
    db = ui.connection(readonly)
    runs = ui.history(db)
    completed = runs[runs.status == "Succeeded"]
    version = str(completed.iloc[0].id) if len(completed) else "empty"
    label = completed.iloc[0].dataset if len(completed) else "Empty warehouse"
    st.caption(f"COMMERCE INTELLIGENCE　 /　 {label.upper()}")
    st.title(f"{label} overview" if page == "Overview" else page)
    if message := st.session_state.pop("receipt", None):
        st.success(message)
    if readonly:
        st.sidebar.caption("Read-only workspace")
    if page == "Overview":
        ui.overview(db, version)
    elif page == "Data ingestion":
        ui.ingestion(db, runs, readonly)
    elif page == "ETL pipeline":
        ui.pipeline(db, runs, readonly)
    elif page == "Data quality":
        ui.quality(db, runs)
    elif page == "Data explorer":
        ui.explorer(db)
    elif page == "SQL analytics":
        ui.library(db, version)
    else:
        ui.monitoring(db, runs)
except ValueError as exc:
    st.error(str(exc))
except Exception as exc:
    logging.getLogger("datapulse.ui").error("Dashboard failure: %s", type(exc).__name__)
    st.error(
        "Warehouse operation failed. Check the database configuration, server availability and execution history."
    )
