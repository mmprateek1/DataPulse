"""Generate a reproducible, entirely fictional dataset using actual CSV headers."""

import csv
from datetime import date, timedelta
from pathlib import Path

from .catalog import SOURCES


def generate(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rows = {name: [] for name in SOURCES}
    for i in range(18):
        day = date(2024, 1, 1) + timedelta(days=i * 8)
        customer, order = f"demo-c{i}", f"demo-o{i}"
        rows["customers"].append(
            [
                customer,
                f"demo-person{i % 14}",
                "00000",
                "Demo city",
                ["SP", "RJ"][i % 2],
            ]
        )
        rows["orders"].append(
            [
                order,
                customer,
                "delivered",
                day,
                day,
                day,
                day + timedelta(days=3 + i % 4),
                day + timedelta(days=5),
            ]
        )
        rows["order_items"].append(
            [order, f"demo-p{i % 3}", "demo-s", 1, 50 + i * 2, 5, day]
        )
        rows["payments"].append(
            [order, "credit_card" if i % 3 else "voucher", 1, 1, 55 + i * 2]
        )
        rows["reviews"].append(
            [
                f"demo-r{i}",
                order,
                3 + i % 3,
                day + timedelta(days=7),
                day + timedelta(days=8),
            ]
        )
    rows["sellers"].append(["demo-s", "00000", "Demo city", "SP"])
    for i, category in enumerate(["books", "home", "sports"]):
        rows["products"].append([f"demo-p{i}", category, 10, 30, 1, 100, 10, 10, 10])
    for name, spec in SOURCES.items():
        with (folder / spec.file).open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(spec.fields)
            writer.writerows(rows[name])


if __name__ == "__main__":
    generate("data/demo")
