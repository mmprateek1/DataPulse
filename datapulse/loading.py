import hashlib
import json
from itertools import islice

from psycopg.types.json import Jsonb
from sqlalchemy import text

from .catalog import SOURCES
from .extraction import extract
from .validation import transform


def copy_rows(conn, table, columns, rows):
    if rows:
        with conn.connection.driver_connection.cursor() as cur:
            with cur.copy(f"COPY {table} ({','.join(columns)}) FROM STDIN") as stream:
                for row in rows:
                    stream.write_row(row)


def load_source(conn, folder, batch, name):
    spec = SOURCES[name]
    cols = list(spec.fields)
    keys = ",".join(spec.keys)
    stage = f"stg_{name}"
    conn.execute(text(f"CREATE TEMP TABLE incoming (LIKE {stage}) ON COMMIT DROP"))
    parents = {
        col: set(
            conn.execute(text(f"SELECT {col} FROM {SOURCES[parent].target}")).scalars()
        )
        for col, parent in spec.parents.items()
    }
    seen = set()
    counts = dict(extracted=0, loaded=0, rejected=0, duplicates=0, missing=0)
    records = extract(folder, spec)
    while chunk := list(islice(records, 4000)):
        raw_rows, clean, rejected = [], [], []
        for raw in chunk:
            counts["extracted"] += 1
            line = counts["extracted"]
            row, reasons = transform(raw, spec)
            key = tuple(row[c] for c in spec.keys)
            source_id = "/".join(str(x or "") for x in key)
            raw_rows.append((batch, name, line, source_id, Jsonb(raw)))
            counts["missing"] += sum(not (raw.get(c) or "").strip() for c in cols)
            if all(key) and key in seen:
                reasons.append("Duplicate source key")
                counts["duplicates"] += 1
            for col, valid in parents.items():
                if row[col] is not None and row[col] not in valid:
                    reasons.append(f"Unknown {col}")
            if reasons:
                rejected.append(
                    (batch, name, line, source_id, " | ".join(dict.fromkeys(reasons)))
                )
                continue
            seen.add(key)
            values = [row[c] for c in cols]
            digest = hashlib.sha256(
                json.dumps(values, default=str, ensure_ascii=False).encode()
            ).hexdigest()
            clean.append((*values, digest))
        copy_rows(
            conn,
            "raw_records",
            ["batch_id", "source", "line_no", "source_id", "payload"],
            raw_rows,
        )
        copy_rows(
            conn,
            "rejected_records",
            ["batch_id", "source", "line_no", "source_id", "reason"],
            rejected,
        )
        copy_rows(conn, "incoming", cols + ["fingerprint"], clean)
        counts["rejected"] += len(rejected)

    conn.execute(
        text(f"""DELETE FROM incoming i USING {stage} s
        WHERE {" AND ".join(f"i.{c}=s.{c}" for c in spec.keys)} AND i.fingerprint=s.fingerprint""")
    )
    if name == "orders":
        conn.execute(
            text("""INSERT INTO dim_date SELECT DISTINCT d, extract(year from d)::int,
            extract(month from d)::int, extract(isodow from d)::int FROM
            (SELECT order_purchase_timestamp::date d FROM incoming) days ON CONFLICT DO NOTHING""")
        )
    for table in (stage, spec.target):
        dest = cols.copy()
        expressions = cols.copy()
        if table == stage:
            dest.append("fingerprint")
            expressions.append("fingerprint")
        elif name == "orders":
            dest.append("purchase_day")
            expressions.append("order_purchase_timestamp::date")
        updates = ",".join(f"{c}=excluded.{c}" for c in dest if c not in spec.keys)
        result = conn.execute(
            text(f"""INSERT INTO {table} ({",".join(dest)})
            SELECT {",".join(expressions)} FROM incoming ON CONFLICT ({keys}) DO UPDATE SET {updates}""")
        )
        counts["loaded"] = result.rowcount
    conn.execute(text("DROP TABLE incoming"))
    conn.execute(
        text(
            """INSERT INTO imports VALUES (:batch,:name,:file,:extracted,:loaded,:rejected)"""
        ),
        dict(batch=batch, name=name, file=spec.file, **counts),
    )
    return counts
