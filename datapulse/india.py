from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


def upi_comparison():
    st.title("UPI App Comparison")
    data = pd.read_csv(Path(__file__).with_name("upi_apps.csv"))
    periods = sorted(data.month.unique(), reverse=True)
    month = st.selectbox("Reporting month", periods, format_func=lambda m: pd.Timestamp(m).strftime("%B %Y"))
    current = data[data.month == month].sort_values("transactions", ascending=False)
    previous_month = str(pd.Period(month, freq="M") - 1)
    previous = data[data.month == previous_month].set_index("app").share_pct

    for col, row in zip(st.columns(3), current.itertuples()):
        delta = None
        if row.app in previous:
            delta = f"{row.share_pct - previous[row.app]:+.2f} pp vs prior month"
        col.metric(row.app, f"{row.share_pct:.2f}%", delta, border=True)
    st.caption("Share of transaction count across all reported UPI payer apps. Changes are in percentage points.")

    display = current[["app", "transactions", "value_crore"]].copy()
    display["transactions"] = display.transactions.map("{:,.0f}".format)
    display["value_crore"] = display.value_crore.map("{:,.2f}".format)
    display.columns = ["App", "Payments", "Payment value (₹ crore)"]
    st.dataframe(display, hide_index=True, width="stretch")

    st.subheader("Monthly share of UPI transactions")
    trend = data[data.month <= month].sort_values("month")
    chart = px.line(
        trend, x="month", y="share_pct", color="app", markers=True,
        labels={"month": "Month", "share_pct": "Share (%)", "app": "App"},
        color_discrete_map={"PhonePe": "#8856C7", "Google Pay": "#3679B6", "Paytm": "#168979"},
    )
    chart.update_traces(hovertemplate="%{x|%b %Y} · %{y:.2f}%")
    chart.update_layout(hovermode="x unified", legend_title_text="", dragmode=False)
    chart.update_xaxes(type="date", fixedrange=True)
    chart.update_yaxes(rangemode="tozero", fixedrange=True)
    st.plotly_chart(chart, config={"displayModeBar": False, "scrollZoom": False})
    st.caption(
        f"Monthly snapshot through {pd.Timestamp(periods[0]):%B %Y}. "
        "[NPCI UPI Ecosystem Statistics](https://www.npci.org.in/product/ecosystem-statistics/upi) · "
        "[Payments Report compilation](https://payments.report/upi/apps) · "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)"
    )


def phonepe():
    st.title("PhonePe payments")
    st.caption("India · National quarterly transaction counts")
    data = pd.read_csv(Path(__file__).with_name("phonepe.csv"))
    data["period"] = data.year.astype(str) + " Q" + data.quarter.astype(str)
    period = st.selectbox("Quarter", sorted(data.period.unique(), reverse=True))
    current = data[data.period == period].set_index("category")["count"]
    a, b, c = st.columns(3)
    a.metric("All payments", f"{current.sum() / 1e7:,.2f} crore", border=True)
    b.metric("Retail payments", f"{current['Retail'] / 1e7:,.2f} crore", border=True)
    c.metric("Retail share", f"{current['Retail'] / current.sum():.1%}", border=True)
    st.subheader("Payment volume through " + period)
    trend = data[data.period <= period].pivot(index="period", columns="category", values="count")
    st.line_chart(trend / 1e7, x_label="Quarter", y_label="Transactions (crore)")
    st.caption("P2P means person-to-person payments. One crore equals ten million transactions. [PhonePe Pulse open data](https://github.com/PhonePe/pulse)")


def ondc():
    st.title("ONDC retail")
    st.caption("India · Open Network for Digital Commerce")
    st.subheader("Retail network coverage")
    st.caption("Cumulative figures reported in India’s Economic Survey 2024–25.")
    a, b, c = st.columns(3)
    a.metric("Retail orders", "4.4 crore+", border=True)
    b.metric("Districts reached", "814", border=True)
    c.metric("Retail sellers involved", "2.83 lakh", border=True)
    st.caption("[Economic Survey 2024–25, chapter 8](https://www.indiabudget.gov.in/budget2025-26/economicsurvey/doc/eschapter/echap08.pdf#page=18)")
    st.subheader("Orders in three retail categories")
    st.caption("July 2024 · Monthly orders in lakh")
    categories = pd.DataFrame({
        "Category": ["Food and beverages", "Grocery", "Fashion"],
        "Orders (lakh)": [17, 14, 6],
    })
    st.bar_chart(categories, x="Category", y="Orders (lakh)", horizontal=True, color="#217F83")
    st.caption("Figures are rounded. One lakh equals 100,000 orders. [July 2024 category breakdown](https://economictimes.indiatimes.com/tech/technology/ondc-monthly-orders-hit-record-12-million-in-july/articleshow/112270111.cms)")
