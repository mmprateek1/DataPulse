import csv
from pathlib import Path

from .catalog import SOURCES


def inspect_files(folder):
    results = []
    for name, spec in SOURCES.items():
        path = Path(folder) / spec.file
        issue = ""
        if path.is_file():
            with path.open(encoding="utf-8-sig", newline="") as f:
                header = next(csv.reader(f), [])
            missing = sorted(set(spec.fields) - set(header))
            if missing:
                issue = "Missing columns: " + ", ".join(missing)
            elif len(header) != len(set(header)):
                issue = "Duplicate column name"
        else:
            issue = "File missing"
        results.append(dict(source=name, filename=spec.file, status=issue or "Ready"))
    return results


def extract(folder, spec):
    with (Path(folder) / spec.file).open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, strict=True)
