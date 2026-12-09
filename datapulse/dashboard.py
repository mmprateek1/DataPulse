import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from .analytics import COHORT, QUERIES, historical_rates, query, report
from .catalog import SOURCES
from .database import engine, initialize, setting
from .demo import generate
from .extraction import inspect_files
from .pipeline import DEMO, HISTORICAL, run
from .incremental_demo import PREVIEW


@st.cache_resource
def connection(read_only):
    db = engine()
    if not read_only:
        with db.begin() as conn:
            initialize(conn)
    return db


def history(db):
    return query(
        db,
        """SELECT id::text AS id,pipeline,dataset,status,started_at,ended_at,
        round(extract(epoch from ended_at-started_at)::numeric,2) AS seconds,
        extracted,extracted-rejected AS validated,loaded,rejected,duplicates,missing,error
        FROM pipeline_runs ORDER BY started_at DESC""",
    )


def filters(db):
    limits = query(
        db,
        "SELECT min(purchase_day) AS first,max(purchase_day) AS last FROM fact_orders",
    ).iloc[0]
    if pd.isna(limits["first"]):
        st.info(
            "Your warehouse is empty. Open Data ingestion to import Olist CSVs or run the synthetic demonstration."
        )
        st.stop()
    left, right = st.columns([2, 1])
    period = left.date_input(
        "Purchase period",
        (limits["first"], limits["last"]),
        min_value=limits["first"],
        max_value=limits["last"],
    )
    states = query(db, "SELECT DISTINCT customer_state FROM dim_customers ORDER BY 1")
    state = right.selectbox("Customer state", ["All states", *states.customer_state])
    if len(period) != 2:
        st.info("Select the end of the purchase period.")
        st.stop()
    return dict(start=period[0], end=period[1], state=state)


@st.cache_data(ttl=300, max_entries=256, show_spinner=False)
def cached_report(_db, version, title, params, currency="BRL"):
    return report(_db, title, params, currency)


def chart(db, version, params, title, x, y, style, currency):
    data = (
        cached_report(db, version, title, params, currency).head(10)
        if style == "rank"
        else cached_report(db, version, title, params, currency)
    )
    with st.container(border=True):
        st.subheader(title)
        if data.empty:
            st.caption("No matching records.")
            return
        labels = {
            x: x.replace("_", " ").capitalize(),
            y: y.replace("_", " ").capitalize(),
        }
        if y in ("revenue", "paid"):
            labels[y] += f" ({currency})"
        if style == "trend":
            fig = px.area(data, x=x, y=y, labels=labels)
            fig.update_traces(line_color="#087F76", fillcolor="rgba(8,127,118,0.12)")
        elif style == "rank":
            data = data.copy()
            if x == "product_id":
                data[x] = data[x].str.slice(0, 10)
            fig = px.bar(data.iloc[::-1], y=x, x=y, orientation="h", labels=labels)
        else:
            fig = px.bar(data, x=x, y=y, labels=labels)
        if style != "trend":
            fig.update_traces(marker_color="#217F83")
        fig.update_layout(
            height=265, margin=dict(l=0, r=16, t=8, b=0), showlegend=False
        )
        st.plotly_chart(
            fig,
            width="stretch",
            config={
                "displayModeBar": True,
                "displaylogo": False,
                "scrollZoom": False,
                "doubleClick": "reset",
                "modeBarButtons": [["zoom2d", "zoomIn2d", "zoomOut2d", "resetScale2d"]],
            },
        )


def overview(db, version):
    params = filters(db)
    covered = all(params[k].isoformat() in historical_rates() for k in ("start", "end"))
    currency = st.radio("Overview currency", ["BRL", "INR"] if covered else ["BRL"], horizontal=True)
    symbol = "₹" if currency == "INR" else "R$"
    totals = cached_report(db, version, "Commerce totals", params, currency).iloc[0]
    labels = [
        ("Delivered revenue", "revenue", symbol + " {:,.0f}"),
        ("Orders", "orders", "{:,.0f}"),
        ("Customers", "customers", "{:,.0f}"),
        ("Products sold or ordered", "products", "{:,.0f}"),
        ("Average order value", "average_order_value", symbol + " {:,.2f}"),
        ("Average review", "average_review", "{:.2f} / 5"),
    ]
    for start in (0, 3):
        for col, (label, key, fmt) in zip(st.columns(3), labels[start : start + 3]):
            value = totals[key]
            col.metric(
                label,
                fmt.format(value)
                if pd.notna(value) and np.isfinite(float(value))
                else "—",
                border=True,
            )
    st.caption(
        "Revenue sums delivered item prices and excludes freight. Dates refer to order purchase."
    )
    if currency == "INR":
        st.caption("INR equivalents use the purchase date’s reference rate, carried forward on non-reporting days. [Historical rates](https://frankfurter.dev/)")
    panels = [
        ("Monthly revenue", "month", "revenue", "trend"),
        ("Category revenue", "category", "revenue", "rank"),
        ("Daily orders", "day", "orders", "trend"),
        ("Top products", "product_id", "units", "rank"),
        ("Payment methods", "payment_type", "paid", "bar"),
        ("Order status", "order_status", "orders", "bar"),
        ("Customer growth", "month", "new_customers", "trend"),
        ("Delivery performance", "delivery", "orders", "bar"),
    ]
    for i in range(0, len(panels), 2):
        for col, panel in zip(st.columns(2), panels[i : i + 2]):
            with col:
                chart(db, version, params, *panel, currency)


def execute(db, folder, label):
    with st.spinner("Validating source records and updating PostgreSQL…"):
        result = run(db, folder, label)
    st.session_state["receipt"] = (
        f"Batch {result['id']} completed. {result['loaded']:,} changed rows loaded and {result['rejected']:,} rejected."
    )
    st.rerun()


def ingestion(db, runs, readonly):
    folder = Path(setting("DATA_DIR", "data/raw"))
    st.write("Import the seven transaction and reference files from the Olist dataset.")
    st.markdown(
        "[Download the historical dataset from Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)"
    )
    if not readonly:
        mode = st.segmented_control(
            "Source",
            ["Configured directory", "Upload CSVs", "Synthetic demo"],
            default="Configured directory",
        )
        if mode == "Synthetic demo":
            st.info(
                "This creates 18 fictional orders in an empty or synthetic warehouse."
            )
            if st.button("Import synthetic demo"):
                with TemporaryDirectory() as tmp:
                    generate(tmp)
                    execute(db, tmp, DEMO)
        else:
            with TemporaryDirectory() as tmp:
                if mode == "Upload CSVs":
                    folder = Path(tmp)
                    files = st.file_uploader(
                        "Select the seven Olist CSVs",
                        type="csv",
                        accept_multiple_files=True,
                    )
                    allowed = {s.file for s in SOURCES.values()}
                    for file in files:
                        if file.name in allowed:
                            (folder / file.name).write_bytes(file.getbuffer())
                else:
                    st.caption(f"Configured directory · {folder}")
                preview = inspect_files(folder)
                st.dataframe(preview, hide_index=True)
                if st.button(
                    "Import historical files",
                    type="primary",
                    disabled=any(r["status"] != "Ready" for r in preview),
                ):
                    execute(db, folder, HISTORICAL)
    st.subheader("Import history")
    st.dataframe(
        query(
            db,
            """SELECT r.started_at,i.source,i.extracted,i.loaded,i.rejected,i.filename,i.batch_id::text
        FROM imports i JOIN pipeline_runs r ON r.id=i.batch_id
        ORDER BY r.started_at DESC,source LIMIT 350""",
        ),
        hide_index=True,
    )


def pipeline(db, runs, readonly):
    st.markdown("**Extract**　→　**Transform**　→　**Validate**　→　**Load**")
    st.subheader("Incremental loading demo")
    st.caption(
        "Three measured ETL runs on a separate synthetic dataset. The final run changes a R$50 item to R$60 and adds a R$5 item."
    )
    st.dataframe(json.loads(PREVIEW.read_text()), hide_index=True)
    if not readonly and st.button("Run configured historical pipeline", type="primary"):
        execute(db, Path(setting("DATA_DIR", "data/raw")), HISTORICAL)
    if not runs.empty:
        latest = runs.iloc[0]
        st.subheader("Latest execution")
        st.caption(f"{latest.pipeline} · {latest.status} · {latest.id}")
        for col, field in zip(
            st.columns(4), ("extracted", "validated", "loaded", "rejected")
        ):
            col.metric(field.capitalize(), f"{latest[field]:,}", border=True)
        if pd.notna(latest.seconds):
            st.caption(f"Completed in {latest.seconds:,.2f} seconds.")
    st.subheader("Execution history")
    st.dataframe(
        runs,
        hide_index=True,
        column_order=(
            "started_at",
            "status",
            "seconds",
            "extracted",
            "loaded",
            "rejected",
            "id",
            "pipeline",
            "dataset",
            "ended_at",
            "validated",
            "duplicates",
            "missing",
            "error",
        ),
    )


def quality(db, runs):
    good = runs[runs.status == "Succeeded"]
    if good.empty:
        st.info("Import a dataset to see validation results.")
        return
    batch = st.selectbox("Completed batch", good.id.tolist(), format_func=str)
    row = good[good.id == batch].iloc[0]
    score = f"{row.validated / row.extracted:.2%}" if row.extracted else "—"
    for col, (label, value) in zip(
        st.columns(4),
        [
            ("Valid rows", score),
            ("Rejected", row.rejected),
            ("Duplicates", row.duplicates),
            ("Missing field values", row.missing),
        ],
    ):
        col.metric(label, value, border=True)
    st.caption(
        f"{row.extracted:,} rows checked · {row.validated:,} valid. Missing values include permitted blanks."
    )
    st.subheader("Validation results by source")
    st.dataframe(
        query(
            db,
            "SELECT source,extracted,extracted-rejected AS valid,rejected FROM imports WHERE batch_id=:id ORDER BY source",
            id=batch,
        ),
        hide_index=True,
    )
    st.subheader("Rejected records")
    st.dataframe(
        query(
            db,
            "SELECT source,line_no,source_id,reason,detected_at FROM rejected_records WHERE batch_id=:id ORDER BY source,line_no LIMIT 1000",
            id=batch,
        ),
        hide_index=True,
    )
    st.subheader("Payment reconciliation")
    st.caption(
        "Current warehouse · missing item or payment records and differences above one cent are flagged for review."
    )
    anomalies = report(
        db,
        "Payment reconciliation",
        dict(start=date(1900, 1, 1), end=date(2200, 1, 1), state="All states"),
    )
    if anomalies.empty:
        st.info("No orders flagged for reconciliation.")
        return
    total = int(anomalies.cohort_orders.iloc[0])
    absolute = anomalies.difference.abs()
    a, b, c = st.columns(3)
    a.metric("Orders flagged", f"{len(anomalies):,}", border=True)
    b.metric("Share of orders", f"{len(anomalies) / total:.2%}", border=True)
    c.metric("Total absolute difference", f"R$ {absolute.sum():,.2f}", border=True)
    st.caption(
        "Difference is payments minus items and freight. A missing side contributes zero to the amount. This measures discrepancies, not losses."
    )
    summary = (
        anomalies.assign(absolute_brl=absolute)
        .groupby("reason", as_index=False)
        .agg(orders=("order_id", "size"), absolute_brl=("absolute_brl", "sum"))
    )
    st.dataframe(summary, hide_index=True)
    reason = st.selectbox("Discrepancy type", summary.reason)
    group = anomalies[anomalies.reason == reason]
    order = st.selectbox("Inspect order", group.order_id)
    st.dataframe(
        group[group.order_id == order][["order_id", "expected", "paid", "difference"]],
        hide_index=True,
    )
    st.write("Order items and freight")
    st.dataframe(
        query(
            db,
            "SELECT order_item_id,product_id,price,freight_value FROM fact_order_items WHERE order_id=:id ORDER BY order_item_id",
            id=order,
        ),
        hide_index=True,
    )
    st.write("Payment records")
    st.dataframe(
        query(
            db,
            "SELECT payment_sequential,payment_type,payment_value FROM fact_payments WHERE order_id=:id ORDER BY payment_sequential",
            id=order,
        ),
        hide_index=True,
    )


def explorer(db):
    source = st.selectbox("Dataset", list(SOURCES))
    spec = SOURCES[source]
    cols = [c for c in spec.fields if "zip_code" not in c]
    left, right = st.columns(2)
    field = left.selectbox("Search field", cols)
    term = right.text_input("Contains")
    left, right = st.columns(2)
    order = left.selectbox("Sort by", cols)
    direction = right.selectbox("Direction", ["Ascending", "Descending"])
    where = (
        f" FROM {spec.target} WHERE strpos(lower(cast({field} as text)), lower(:term)) > 0"
        if term
        else f" FROM {spec.target}"
    )
    params = {"term": term} if term else {}
    count = int(query(db, "SELECT count(*) AS n" + where, **params).iloc[0, 0])
    page = st.number_input(
        "Page", 1, max(1, (count + 49) // 50), 1, key=f"page_{source}_{field}_{term}"
    )
    sql = (
        f"SELECT {','.join(cols)}"
        + where
        + f" ORDER BY {order} {'DESC' if direction == 'Descending' else 'ASC'}, {','.join(spec.keys)}"
    )
    st.caption(f"{count:,} matching records · 50 rows per page")
    st.dataframe(
        query(db, sql + " LIMIT 50 OFFSET :offset", offset=(page - 1) * 50, **params),
        hide_index=True,
    )
    if st.button("Prepare filtered CSV"):
        export = query(db, sql, **params)
        st.download_button(
            "Download CSV",
            export.to_csv(index=False),
            file_name=f"{source}.csv",
            mime="text/csv",
        )


def library(db, version):
    params = filters(db)
    title = st.selectbox("Analysis", list(QUERIES))
    question, sql = QUERIES[title]
    st.subheader(question)
    st.code(COHORT + sql, language="sql")
    st.dataframe(cached_report(db, version, title, params), hide_index=True)


def monitoring(db, runs):
    st.success("PostgreSQL connected")
    st.subheader("Last verified hosted refresh")
    refresh = query(
        db,
        "SELECT refreshed_at,orders,revenue,batch_id::text FROM warehouse_refreshes ORDER BY refreshed_at DESC LIMIT 1",
    )
    if refresh.empty:
        st.caption("No hosted publication recorded in this database.")
    else:
        st.dataframe(refresh, hide_index=True)
    finished = runs[runs.status.isin(["Succeeded", "Failed"])]
    rate = f"{(finished.status == 'Succeeded').mean():.1%}" if len(finished) else "—"
    for col, (label, value) in zip(
        st.columns(3),
        [
            ("Success rate", rate),
            ("Failed runs", int((runs.status == "Failed").sum())),
            ("Rows checked across committed runs", f"{runs.extracted.sum():,}"),
        ],
    ):
        col.metric(label, value, border=True)
    st.subheader("Latest execution")
    st.dataframe(runs.head(1), hide_index=True)
    st.subheader("Warehouse inventory")
    sql = " UNION ALL ".join(
        f"SELECT '{n}' AS source,count(*) AS records FROM {s.target}"
        for n, s in SOURCES.items()
    )
    st.dataframe(query(db, sql), hide_index=True)
