import csv
import os
import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text

from datapulse.analytics import QUERIES, report
from datapulse.catalog import SOURCES
from datapulse.database import engine
from datapulse.demo import generate
from datapulse.extraction import extract, inspect_files
from datapulse.pipeline import DEMO, HISTORICAL, run
from datapulse.validation import transform


@pytest.fixture
def files(tmp_path):
    generate(tmp_path)
    return tmp_path


@pytest.fixture
def db():
    # All test tables are confined to a fresh private schema, even on a shared server.
    admin = (
        create_engine(os.environ["TEST_DATABASE_URL"])
        if "TEST_DATABASE_URL" in os.environ
        else engine()
    )
    schema = "test_" + uuid.uuid4().hex
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    isolated = create_engine(
        admin.url, connect_args={"options": f"-c search_path={schema}"}
    )
    try:
        yield isolated
    finally:
        isolated.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


def append(folder, spec, row):
    with (folder / spec.file).open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=spec.fields).writerow(row)


def test_extraction_and_contract(files):
    assert all(x["status"] == "Ready" for x in inspect_files(files))
    assert len(list(extract(files, SOURCES["orders"]))) == 18
    (files / SOURCES["orders"].file).write_text("wrong_header\n")
    assert "Missing columns" in str(inspect_files(files))
    (files / SOURCES["products"].file).unlink()
    assert "File missing" in str(inspect_files(files))


def test_transform(files):
    spec = SOURCES["orders"]
    raw = next(extract(files, spec))
    row, errors = transform(
        dict(raw, order_id="  demo-o0 ", order_approved_at=""), spec
    )
    assert (
        not errors and row["order_id"] == "demo-o0" and row["order_approved_at"] is None
    )
    _, errors = transform(
        dict(raw, order_id="", order_status="bogus", order_purchase_timestamp="bad"),
        spec,
    )
    assert {
        "Missing order_id",
        "Invalid order_status",
        "Invalid order_purchase_timestamp",
    } <= set(errors)
    item = SOURCES["order_items"]
    raw = next(extract(files, item))
    assert transform(raw, item)[0]["price"] == Decimal(50)
    assert "Invalid price" in transform(dict(raw, price="-1"), item)[1]


def test_incremental_and_sql(db, files):
    first = run(db, files, DEMO)
    assert first["loaded"] == 94 and first["rejected"] == 0
    assert run(db, files, DEMO)["loaded"] == 0
    spec = SOURCES["order_items"]
    rows = list(extract(files, spec))
    rows[0]["price"] = "60"
    with (files / spec.file).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=spec.fields)
        writer.writeheader()
        writer.writerows(rows)
    append(files, spec, dict(rows[0], order_item_id=2, price=5))
    assert run(db, files, DEMO)["loaded"] == 2
    params = dict(start=date(2024, 1, 1), end=date(2024, 12, 31), state="All states")
    for title in QUERIES:
        result = report(db, title, params)
        assert len(result.columns) > 0
    summary = report(db, "Commerce totals", params).iloc[0]
    assert summary.orders == 18 and summary.customers == 14 and summary.products == 3
    assert summary.revenue == sum(50 + i * 2 for i in range(18)) + 15
    assert summary.average_order_value == pytest.approx(summary.revenue / 18)
    assert len(report(db, "Payment reconciliation", params)) == 1
    assert report(db, "Commerce totals", dict(params, state="RJ")).iloc[0].orders == 9
    assert (
        report(db, "Commerce totals", dict(params, end=date(2024, 1, 1))).iloc[0].orders
        == 1
    )


def test_quality_and_failure_rollback(db, files):
    spec = SOURCES["order_items"]
    raw = next(extract(files, spec))
    append(files, spec, raw)
    append(files, spec, dict(raw, order_item_id=2, product_id="unknown"))
    append(files, spec, dict(raw, order_item_id=3, price=""))
    counts = run(db, files, DEMO)
    assert (
        counts["rejected"] == 3 and counts["duplicates"] == 1 and counts["missing"] == 1
    )
    with db.connect() as conn:
        reasons = (
            conn.execute(text("SELECT reason FROM rejected_records")).scalars().all()
        )
        assert set(reasons) == {
            "Duplicate source key",
            "Unknown product_id",
            "Missing price",
        }
    with pytest.raises(ValueError, match="separate database"):
        run(db, files, HISTORICAL)
    (files / SOURCES["reviews"].file).unlink()
    with pytest.raises(ValueError, match="File missing"):
        run(db, files, DEMO)
    with db.connect() as conn:
        assert (
            conn.execute(text("SELECT count(*) FROM fact_order_items")).scalar_one()
            == 18
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM pipeline_runs WHERE status='Failed'")
            ).scalar_one()
            == 2
        )


def test_late_csv_failure_is_atomic_and_retryable(db, files):
    reviews = files / SOURCES["reviews"].file
    original = reviews.read_bytes()
    # CSV headers are valid. The broken final file fails after six sources have loaded.
    with reviews.open("ab") as stream:
        stream.write(b'"unterminated')
    with pytest.raises(csv.Error):
        run(db, files, DEMO)
    with db.connect() as conn:
        for table in (
            "raw_records",
            "stg_customers",
            "dim_customers",
            "fact_orders",
            "imports",
        ):
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
        assert (
            conn.execute(text("SELECT status FROM pipeline_runs")).scalar_one()
            == "Failed"
        )
    reviews.write_bytes(original)
    assert run(db, files, DEMO)["loaded"] == 94
