"""Measure three real ETL runs on a fresh synthetic warehouse."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from sqlalchemy import text

from .catalog import SOURCES
from .database import engine, initialize
from .demo import generate
from .extraction import extract
from .pipeline import DEMO, run

PREVIEW = Path(__file__).with_name("incremental_preview.json")


def measure(db):
    with db.begin() as conn:
        initialize(conn)
        if conn.execute(text("SELECT count(*) FROM pipeline_runs")).scalar_one():
            raise ValueError("Use an empty, disposable demonstration database.")
    counts_sql = " + ".join(
        f"(SELECT count(*) FROM {s.target})" for s in SOURCES.values()
    )
    previous_count = previous_revenue = 0
    results = []
    with TemporaryDirectory() as folder:
        generate(folder)
        for step in (
            "Initial import",
            "Identical replay",
            "Price correction and new item",
        ):
            if len(results) == 2:
                spec = SOURCES["order_items"]
                rows = list(extract(folder, spec))
                rows[0]["price"] = "60"
                rows.append(dict(rows[0], order_item_id="2", price="5"))
                with (Path(folder) / spec.file).open(
                    "w", newline="", encoding="utf-8"
                ) as f:
                    writer = csv.DictWriter(f, fieldnames=spec.fields)
                    writer.writeheader()
                    writer.writerows(rows)
            batch = run(db, folder, DEMO)
            with db.connect() as conn:
                count = conn.execute(text("SELECT " + counts_sql)).scalar_one()
                revenue = conn.execute(
                    text("""SELECT sum(price) FROM fact_order_items
                    JOIN fact_orders USING(order_id) WHERE order_status='delivered'""")
                ).scalar_one()
            inserted = count - previous_count
            results.append(
                {
                    "Run": step,
                    "Inserted": inserted,
                    "Updated": batch["loaded"] - inserted,
                    "Unchanged": batch["extracted"]
                    - batch["rejected"]
                    - batch["loaded"],
                    "Rejected": batch["rejected"],
                    "Revenue (BRL)": float(revenue),
                    "Change (BRL)": float(revenue - previous_revenue),
                }
            )
            previous_count, previous_revenue = count, revenue
    return results


if __name__ == "__main__":
    print(json.dumps(measure(engine()), indent=2))
