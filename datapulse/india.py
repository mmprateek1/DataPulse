from pathlib import Path

import pandas as pd
import streamlit as st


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
