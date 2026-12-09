"""Transactional, ordered upgrades for both new and existing warehouses."""

from sqlalchemy import text

MIGRATIONS = (
    (
        1,
        """CREATE TABLE warehouse_refreshes (
        batch_id uuid PRIMARY KEY REFERENCES pipeline_runs(id),
        refreshed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        orders integer NOT NULL, revenue numeric(18,2) NOT NULL
    )""",
    ),
)


def migrate(conn):
    conn.execute(text("SELECT pg_advisory_xact_lock(82916421)"))
    conn.execute(
        text("""CREATE TABLE IF NOT EXISTS schema_migrations (
        version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
    )
    applied = set(conn.execute(text("SELECT version FROM schema_migrations")).scalars())
    for version, statement in MIGRATIONS:
        if version not in applied:
            conn.execute(text(statement))
            conn.execute(
                text("INSERT INTO schema_migrations(version) VALUES (:v)"),
                {"v": version},
            )
