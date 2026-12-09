"""Observed weather for Indian airport hubs from NOAA's Aviation Weather Center."""

import json
import math
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

HUBS = {
    "VIDP": "Delhi",
    "VABB": "Mumbai",
    "VOBL": "Bengaluru",
    "VOMM": "Chennai",
    "VECC": "Kolkata",
    "VOHS": "Hyderabad",
}
IST = timezone(timedelta(hours=5, minutes=30))
FRESH_FOR = timedelta(minutes=90)
SOURCE = "https://aviationweather.gov/data/api/"


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def parse_reports(payload, now):
    if not isinstance(payload, list):
        raise ValueError("Unexpected METAR response")
    rows = {}
    for record in payload:
        if not isinstance(record, dict) or record.get("icaoId") not in HUBS:
            continue
        try:
            observed = datetime.fromtimestamp(float(record["obsTime"]), timezone.utc)
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
        if observed > now or now - observed > timedelta(hours=6):
            continue
        station = record["icaoId"]
        rows[station, observed] = dict(
            city=HUBS[station],
            station=station,
            observed=observed,
            temp=number(record.get("temp")),
            wind=number(record.get("wspd")),
            raw=record.get("rawOb") or "",
        )
    return sorted(rows.values(), key=lambda row: row["observed"])


def fetch_reports():
    url = (
        "https://aviationweather.gov/api/data/metar?format=json&hours=6&ids="
        + ",".join(HUBS)
    )
    request = Request(
        url,
        headers={
            "User-Agent": "DataPulse/1.0 (https://github.com/mmprateek1/DataPulse)"
        },
    )
    with urlopen(request, timeout=8) as response:
        payload = [] if response.status == 204 else json.load(response)
    checked = datetime.now(timezone.utc)
    return checked, parse_reports(payload, checked)


def latest_by_city(rows):
    return {row["city"]: row for row in rows}


def recent(row, now):
    return timedelta(0) <= now - row["observed"] <= FRESH_FOR
