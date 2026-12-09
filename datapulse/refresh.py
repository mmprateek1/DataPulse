"""Publish the reviewed Olist analytical projection in one transaction."""

import os
from decimal import Decimal
from sqlalchemy import create_engine, text
from .database import engine

# Explicit export contract. Raw payloads, review text, postal codes and errors stay private.
# A blank postal prefix satisfies the original non-null warehouse schema.
TABLES = {
    "pipeline_runs": (
        "id",
        "id pipeline dataset started_at ended_at status extracted loaded rejected missing duplicates",
    ),
    "imports": (
        "batch_id source",
        "batch_id source filename extracted loaded rejected",
    ),
    "dim_date": ("day", "day year month weekday"),
    "dim_customers": (
        "customer_id",
        "customer_id customer_unique_id customer_zip_code_prefix customer_city customer_state",
    ),
    "dim_products": (
        "product_id",
        "product_id product_category_name product_name_lenght product_description_lenght product_photos_qty product_weight_g product_length_cm product_height_cm product_width_cm",
    ),
    "dim_sellers": (
        "seller_id",
        "seller_id seller_zip_code_prefix seller_city seller_state",
    ),
    "fact_orders": (
        "order_id",
        "order_id customer_id order_status order_purchase_timestamp order_approved_at order_delivered_carrier_date order_delivered_customer_date order_estimated_delivery_date purchase_day",
    ),
    "fact_order_items": (
        "order_id order_item_id",
        "order_id order_item_id product_id seller_id shipping_limit_date price freight_value",
    ),
    "fact_payments": (
        "order_id payment_sequential",
        "order_id payment_sequential payment_type payment_installments payment_value",
    ),
    "fact_reviews": (
        "review_id order_id",
        "review_id order_id review_score review_creation_date review_answer_timestamp",
    ),
}
REVENUE_SQL = """SELECT sum(price) FROM fact_order_items JOIN fact_orders USING(order_id)
                 WHERE order_status='delivered'"""
EXPECTED_COUNTS = dict(
    dim_customers=99441,
    dim_products=32951,
    dim_sellers=3095,
    fact_orders=99441,
    fact_order_items=112650,
    fact_payments=103886,
    fact_reviews=99224,
)
EXPECTED_REVENUE = Decimal("13221498.11")


def validate_snapshot(conn):
    for table, expected in EXPECTED_COUNTS.items():
        if (
            conn.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one()
            != expected
        ):
            raise ValueError(f"Historical snapshot count mismatch in {table}")
    if conn.exec_driver_sql(REVENUE_SQL).scalar_one() != EXPECTED_REVENUE:
        raise ValueError("Historical snapshot revenue mismatch")


def copy_table(src, dst, table, batch_id):
    keys, columns = (s.split() for s in TABLES[table])
    names = ",".join(columns)
    selection = ",".join(
        "''::text" if c.endswith("_zip_code_prefix") else c for c in columns
    )
    source_sql = f"SELECT {selection} FROM {table}"
    if table in ("pipeline_runs", "imports"):
        field = "id" if table == "pipeline_runs" else "batch_id"
        # batch_id comes directly from a UUID column.
        source_sql += f" WHERE {field}='{batch_id}'::uuid"
    dst.exec_driver_sql(
        f"CREATE TEMP TABLE incoming ON COMMIT DROP AS SELECT {names} FROM {table} WITH NO DATA"
    )
    with (
        src.connection.driver_connection.cursor() as a,
        dst.connection.driver_connection.cursor() as b,
    ):
        with (
            a.copy(f"COPY ({source_sql}) TO STDOUT (FORMAT BINARY)") as output,
            b.copy("COPY incoming FROM STDIN (FORMAT BINARY)") as input_stream,
        ):
            buf = bytearray()
            for block in output:
                buf.extend(block)
                if len(buf) >= 524288:
                    input_stream.write(buf)
                    buf.clear()
            if buf:
                input_stream.write(buf)
    nonkeys = [c for c in columns if c not in keys]
    updates = ",".join(f"{c}=excluded.{c}" for c in nonkeys)
    changes = " OR ".join(f"t.{c} IS DISTINCT FROM excluded.{c}" for c in nonkeys)
    dst.exec_driver_sql(f"""INSERT INTO {table} AS t ({names}) SELECT {names} FROM incoming
        ON CONFLICT ({",".join(keys)}) DO UPDATE SET {updates} WHERE {changes}""")
    dst.exec_driver_sql("DROP TABLE incoming")


def publish(source, target):
    with source.begin() as src, target.begin() as dst:
        src.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        dst.exec_driver_sql("SELECT pg_advisory_xact_lock(82916421)")
        validate_snapshot(src)
        batch = src.exec_driver_sql("""SELECT id FROM pipeline_runs WHERE status='Succeeded'
            AND dataset='Olist historical' AND rejected=0 AND extracted=550688 ORDER BY ended_at DESC LIMIT 1""").scalar_one()
        for table in TABLES:
            copy_table(src, dst, table, batch)
        validate_snapshot(dst)
        dst.execute(
            text("""INSERT INTO warehouse_refreshes(batch_id,orders,revenue)
            VALUES (:id,:orders,:revenue) ON CONFLICT(batch_id) DO NOTHING"""),
            {
                "id": batch,
                "orders": EXPECTED_COUNTS["fact_orders"],
                "revenue": EXPECTED_REVENUE,
            },
        )
    return batch


if __name__ == "__main__":
    print(
        "Published verified historical batch",
        publish(engine(), create_engine(os.environ["HOSTED_REFRESH_URL"])),
    )
