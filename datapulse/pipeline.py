import argparse
import json
import logging
import uuid
from pathlib import Path

from sqlalchemy import text

from .catalog import SOURCES
from .database import engine, initialize, setting
from .extraction import inspect_files
from .loading import load_source

log = logging.getLogger("datapulse.etl")
HISTORICAL = "Olist historical"
DEMO = "Synthetic demonstration"


def run(db, folder, dataset=HISTORICAL):
    if setting("READ_ONLY", "false").lower() == "true":
        raise PermissionError("Warehouse is read-only.")
    if dataset not in (HISTORICAL, DEMO):
        raise ValueError("Unknown dataset label.")
    batch = uuid.uuid4()
    with db.begin() as conn:
        initialize(conn)
        conn.execute(
            text("""INSERT INTO pipeline_runs(id,pipeline,dataset,status)
            VALUES (:id,'Commerce warehouse',:dataset,'Running')"""),
            dict(id=batch, dataset=dataset),
        )
    totals = dict(extracted=0, loaded=0, rejected=0, missing=0, duplicates=0)
    try:
        with db.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(82916421)"))
            other = conn.execute(
                text("""SELECT count(*) FROM pipeline_runs
                WHERE status='Succeeded' AND dataset<>:dataset"""),
                {"dataset": dataset},
            ).scalar_one()
            if other:
                raise ValueError(
                    "Use a separate database for historical and synthetic datasets."
                )
            issues = [r for r in inspect_files(folder) if r["status"] != "Ready"]
            if issues:
                raise ValueError(
                    "; ".join(r["filename"] + ": " + r["status"] for r in issues)
                )
            for source in SOURCES:
                counts = load_source(conn, folder, batch, source)
                for key in totals:
                    totals[key] += counts[key]
                log.info(
                    json.dumps(
                        dict(
                            event="source_validated",
                            batch=str(batch),
                            source=source,
                            **counts,
                        )
                    )
                )
            conn.execute(
                text("""UPDATE pipeline_runs SET status='Succeeded', ended_at=clock_timestamp(),
                extracted=:extracted,loaded=:loaded,rejected=:rejected,duplicates=:duplicates,missing=:missing
                WHERE id=:id"""),
                dict(id=batch, **totals),
            )
    except Exception as exc:
        with db.begin() as conn:
            message = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            conn.execute(
                text("""UPDATE pipeline_runs SET status='Failed',ended_at=clock_timestamp(),
                error=:error WHERE id=:id"""),
                dict(error=message[:2000], id=batch),
            )
        log.error(
            json.dumps(
                dict(event="batch_failed", batch=str(batch), error=type(exc).__name__)
            )
        )
        raise
    return dict(id=str(batch), **totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Import seven commerce CSVs into PostgreSQL"
    )
    parser.add_argument(
        "--directory", type=Path, default=setting("DATA_DIR", "data/raw")
    )
    parser.add_argument(
        "--demo", action="store_true", help="Label this database as synthetic"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(json.dumps(run(engine(), args.directory, DEMO if args.demo else HISTORICAL)))
