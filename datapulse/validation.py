from datetime import datetime
from decimal import Decimal, InvalidOperation

from .catalog import STATUSES


def transform(raw, spec):
    row, reasons = {}, []
    if None in raw or any(value is None for value in raw.values()):
        reasons.append("Malformed CSV row")
    for col, kind in spec.fields.items():
        value = (raw.get(col) or "").strip()
        row[col] = None
        if not value:
            if col not in spec.optional:
                reasons.append(f"Missing {col}")
            continue
        try:
            if kind == "timestamp":
                value = datetime.fromisoformat(value)
                if value.tzinfo is not None:
                    raise ValueError
            elif kind != "text":
                value = Decimal(value)
                if not value.is_finite() or value < 0:
                    raise ValueError
                if kind == "integer":
                    if value != value.to_integral_value() or value > 2147483647:
                        raise ValueError
                    value = int(value)
                elif value >= 10**14 or value != value.quantize(Decimal("0.01")):
                    raise ValueError
            elif col.endswith("_state"):
                value = value.upper()
            row[col] = value
        except (ValueError, InvalidOperation, OverflowError):
            reasons.append(f"Invalid {col}")
    if "order_status" in row and row["order_status"] not in STATUSES:
        reasons.append("Invalid order_status")
    if "review_score" in row and row["review_score"] not in range(1, 6):
        reasons.append("Invalid review_score")
    for col in ("order_item_id", "payment_sequential"):
        if col in row and not row[col]:
            reasons.append(f"Invalid {col}")
    if row.get("order_delivered_customer_date") and row.get("order_purchase_timestamp"):
        if row["order_delivered_customer_date"] < row["order_purchase_timestamp"]:
            reasons.append("Delivery precedes purchase")
    return row, reasons
