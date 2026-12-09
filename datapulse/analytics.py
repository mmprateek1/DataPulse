"""Fixed SQL library. Each query uses a purchase-date and customer-state cohort."""

import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sqlalchemy import text

COHORT = """WITH cohort AS (
    SELECT o.*, c.customer_unique_id, c.customer_state
    FROM fact_orders o JOIN dim_customers c USING (customer_id)
    WHERE o.purchase_day BETWEEN :start AND :end
      AND (:state = 'All states' OR c.customer_state = :state)
)
"""
SALES = " FROM cohort o JOIN fact_order_items i USING(order_id) WHERE o.order_status='delivered' "
QUERIES = {
    "Commerce totals": (
        "How much merchandise was delivered and who purchased in this period?",
        """
SELECT (SELECT coalesce(sum(i.price),0)"""
        + SALES
        + """) AS revenue,
    count(*) AS orders, count(DISTINCT customer_unique_id) AS customers,
    (SELECT count(DISTINCT product_id) FROM fact_order_items JOIN cohort USING(order_id)) AS products,
    (SELECT sum(i.price) / nullif(count(DISTINCT o.order_id),0)"""
        + SALES
        + """) AS average_order_value,
    (SELECT avg(review_score) FROM fact_reviews JOIN cohort USING(order_id)) AS average_review
FROM cohort""",
    ),
    "Monthly revenue": (
        "How does delivered merchandise value change by purchase month?",
        "SELECT date_trunc('month',purchase_day)::date AS month, sum(price) AS revenue"
        + SALES
        + "GROUP BY 1 ORDER BY 1",
    ),
    "Daily revenue": (
        "How much delivered merchandise was purchased each day?",
        "SELECT purchase_day AS day, sum(price) AS revenue"
        + SALES
        + "GROUP BY 1 ORDER BY 1",
    ),
    "Daily orders": (
        "How many orders were placed each day?",
        "SELECT purchase_day AS day, count(*) AS orders FROM cohort GROUP BY 1 ORDER BY 1",
    ),
    "Top products": (
        "Which ten products sold the most delivered units?",
        "SELECT i.product_id, count(*) AS units"
        + SALES
        + "GROUP BY 1 ORDER BY 2 DESC,1 LIMIT 10",
    ),
    "Category revenue": (
        "Which product categories contributed the most revenue?",
        """SELECT coalesce(p.product_category_name,'Unclassified') AS category, sum(i.price) AS revenue
        FROM cohort JOIN fact_order_items i USING(order_id) JOIN dim_products p USING(product_id)
        WHERE order_status='delivered' GROUP BY 1 ORDER BY 2 DESC,1""",
    ),
    "Seller revenue": (
        "How much delivered merchandise did each seller sell?",
        "SELECT seller_id, sum(i.price) AS revenue"
        + SALES
        + "GROUP BY 1 ORDER BY 2 DESC,1",
    ),
    "Purchase frequency": (
        "How many customers placed one, two or more orders within the cohort?",
        """SELECT purchases, count(*) AS customers FROM (SELECT customer_unique_id,count(*) AS purchases
        FROM cohort GROUP BY 1) f GROUP BY 1 ORDER BY 1""",
    ),
    "Order status": (
        "How are orders distributed across lifecycle states?",
        "SELECT order_status, count(*) AS orders FROM cohort GROUP BY 1 ORDER BY 2 DESC,1",
    ),
    "Payment methods": (
        "Which methods account for the most payment installments or tenders?",
        """SELECT payment_type,count(*) AS payment_records,sum(payment_value) AS paid
        FROM fact_payments JOIN cohort USING(order_id) GROUP BY 1 ORDER BY 3 DESC,1""",
    ),
    "Delivery performance": (
        "How often did delivered orders arrive by their promised calendar date?",
        """SELECT CASE WHEN order_delivered_customer_date IS NULL THEN 'Unknown'
        WHEN order_delivered_customer_date::date > order_estimated_delivery_date::date THEN 'Late'
        ELSE 'On time' END AS delivery, count(*) AS orders FROM cohort
        WHERE order_status='delivered' GROUP BY 1 ORDER BY 2 DESC""",
    ),
    "Late deliveries": (
        "How many orders arrived late by state, and by how many days on average?",
        """SELECT customer_state, count(*) AS late_orders,
        avg(order_delivered_customer_date::date-order_estimated_delivery_date::date) AS average_days_late
        FROM cohort WHERE order_status='delivered'
        AND order_delivered_customer_date::date > order_estimated_delivery_date::date GROUP BY 1 ORDER BY 2 DESC,1""",
    ),
    "Customer geography": (
        "Where do customers in the selected cohort live?",
        "SELECT customer_state,count(DISTINCT customer_unique_id) AS customers FROM cohort GROUP BY 1 ORDER BY 2 DESC,1",
    ),
    "Customer growth": (
        "When did customers in this cohort make their first recorded purchase?",
        """SELECT date_trunc('month',purchase_day)::date AS month,count(*) AS new_customers
        FROM cohort JOIN (SELECT DISTINCT ON (customer_unique_id) order_id FROM fact_orders
        JOIN dim_customers USING(customer_id) ORDER BY customer_unique_id,order_purchase_timestamp,order_id)
        first_purchase USING(order_id) GROUP BY 1 ORDER BY 1""",
    ),
    "Payment reconciliation": (
        "Which orders have missing payments, missing items or a difference above R$0.01?",
        """SELECT o.order_id,i.expected,p.paid,coalesce(p.paid,0)-coalesce(i.expected,0) AS difference,
        CASE WHEN i.expected IS NULL AND p.paid IS NULL THEN 'Missing items and payment'
             WHEN i.expected IS NULL THEN 'Missing items'
             WHEN p.paid IS NULL THEN 'Missing payment'
             ELSE 'Amount mismatch' END AS reason,
        (SELECT count(*) FROM cohort) AS cohort_orders FROM cohort o
        LEFT JOIN (SELECT order_id,sum(price+freight_value) AS expected FROM fact_order_items GROUP BY 1) i USING(order_id)
        LEFT JOIN (SELECT order_id,sum(payment_value) AS paid FROM fact_payments GROUP BY 1) p USING(order_id)
        WHERE i.expected IS NULL OR p.paid IS NULL OR abs(p.paid-i.expected)>0.01
        ORDER BY abs(coalesce(p.paid,0)-coalesce(i.expected,0)) DESC,o.order_id""",
    ),
}


def query(db, sql, **params):
    with db.connect() as conn:
        return pd.read_sql_query(text(sql), conn, params=params)


@lru_cache(maxsize=1)
def historical_rates():
    source = json.loads(Path(__file__).with_name("olist_fx.json").read_text())
    quotes = source["rates"]
    day = date.fromisoformat(min(quotes))
    rates = {}
    while day <= date.fromisoformat(max(quotes)):
        key = day.isoformat()
        if key in quotes:
            rate = quotes[key]["INR"]
        rates[key] = rate
        day += timedelta(days=1)
    return rates


def report(db, title, filters, currency="BRL"):
    sql = QUERIES[title][1]
    if currency != "INR" or title not in {
        "Commerce totals", "Monthly revenue", "Category revenue", "Payment methods"
    }:
        return query(db, COHORT + sql, **filters)

    rates = historical_rates()
    if not all(filters[key].isoformat() in rates for key in ("start", "end")):
        raise ValueError("Historical INR rates do not cover the selected period.")
    # Convert at purchase-day rates before summing or ranking any amounts.
    converted = """, fx AS (
        SELECT key::date AS purchase_day, value::numeric AS rate
        FROM jsonb_each_text(CAST(:rates AS jsonb))
    ), priced_items AS (
        SELECT i.order_id, i.product_id, i.price * fx.rate AS price
        FROM fact_order_items i JOIN cohort USING(order_id) JOIN fx USING(purchase_day)
    ), priced_payments AS (
        SELECT p.order_id, p.payment_type, p.payment_value * fx.rate AS payment_value
        FROM fact_payments p JOIN cohort USING(order_id) JOIN fx USING(purchase_day)
    ) """
    sql = sql.replace("fact_order_items", "priced_items").replace("fact_payments", "priced_payments")
    return query(db, COHORT + converted + sql, rates=json.dumps(rates), **filters)
