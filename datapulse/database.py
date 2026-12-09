import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .catalog import SOURCES
from .migrations import migrate


def setting(key, default=""):
    if key in os.environ:
        return os.environ[key]
    path = Path(".env")
    if path.exists():
        for line in path.read_text().splitlines():
            name, _, value = line.partition("=")
            if name == key:
                return value.strip()
    return default


def engine():
    url = make_url(setting("DATABASE_URL"))
    if url.get_backend_name() not in ("postgresql", "postgres"):
        raise ValueError("Configure a PostgreSQL DATABASE_URL.")
    return create_engine(url.set(drivername="postgresql+psycopg"), pool_pre_ping=True)


def initialize(conn):
    conn.execute(text("SELECT pg_advisory_xact_lock(82916421)"))
    ddl = [
        """CREATE TABLE IF NOT EXISTS pipeline_runs (
        id uuid PRIMARY KEY, pipeline text NOT NULL, dataset text NOT NULL, started_at timestamptz DEFAULT now(),
        ended_at timestamptz, status text NOT NULL, extracted int DEFAULT 0, loaded int DEFAULT 0,
        rejected int DEFAULT 0, missing int DEFAULT 0, duplicates int DEFAULT 0, error text)""",
        """CREATE TABLE IF NOT EXISTS raw_records (
        batch_id uuid REFERENCES pipeline_runs, source text, line_no int, source_id text,
        payload jsonb NOT NULL, imported_at timestamptz DEFAULT now(), PRIMARY KEY(batch_id,source,line_no))""",
        """CREATE TABLE IF NOT EXISTS rejected_records (
        batch_id uuid REFERENCES pipeline_runs, source text, line_no int, source_id text, reason text,
        detected_at timestamptz DEFAULT now(), PRIMARY KEY(batch_id,source,line_no))""",
        """CREATE TABLE IF NOT EXISTS imports (
        batch_id uuid REFERENCES pipeline_runs, source text, filename text, extracted int, loaded int,
        rejected int, PRIMARY KEY(batch_id,source))""",
        "CREATE TABLE IF NOT EXISTS dim_date (day date PRIMARY KEY, year int, month int, weekday int)",
    ]
    for name, spec in SOURCES.items():
        for stage in (True, False):
            table = "stg_" + name if stage else spec.target
            columns = [
                f"{col} {kind}" + ("" if col in spec.optional else " NOT NULL")
                for col, kind in spec.fields.items()
            ]
            columns.append(f"PRIMARY KEY ({','.join(spec.keys)})")
            if stage:
                columns.append("fingerprint text NOT NULL")
            else:
                for col, parent in spec.parents.items():
                    columns.append(
                        f"FOREIGN KEY ({col}) REFERENCES {SOURCES[parent].target}({col})"
                    )
                if name == "orders":
                    columns.append(
                        "purchase_day date NOT NULL REFERENCES dim_date(day)"
                    )
            ddl.append(f"CREATE TABLE IF NOT EXISTS {table} ({','.join(columns)})")
    ddl += [
        "CREATE INDEX IF NOT EXISTS orders_day ON fact_orders(purchase_day)",
        "CREATE INDEX IF NOT EXISTS reviews_order ON fact_reviews(order_id)",
        "CREATE INDEX IF NOT EXISTS customers_unique ON dim_customers(customer_unique_id)",
    ]
    for sql in ddl:
        conn.execute(text(sql))
    migrate(conn)
