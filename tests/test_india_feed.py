from datetime import datetime, timedelta, timezone
import pytest
from datapulse.india_feed import parse_reports, latest_by_city, recent


def test_station_times_and_freshness():
    now = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)

    def report(minutes, code="VIDP", wind=5):
        return {
            "obsTime": (now - timedelta(minutes=minutes)).timestamp(),
            "icaoId": code,
            "wspd": wind,
            "temp": 0,
        }

    rows = parse_reports(
        [
            report(100),
            report(3),
            report(3, wind=0),
            report(500),
            report(-10),
            report(2, "OTHER"),
            report(99, "VABB", "NaN"),
            {"icaoId": "VECC"},
        ],
        now,
    )
    assert len(rows) == 3
    hubs = latest_by_city(rows)
    assert hubs["Delhi"]["wind"] == 0 and hubs["Delhi"]["temp"] == 0
    assert recent(hubs["Delhi"], now)
    assert hubs["Mumbai"]["wind"] is None and not recent(hubs["Mumbai"], now)
    assert parse_reports([], now) == []
    with pytest.raises(ValueError):
        parse_reports({"error": "unavailable"}, now)
