from datetime import datetime, timezone

import pytest

from app.services.angle import build_angle_history, calculate_angle_degrees


def _record(timestamp: str, ax, ay, az, event=None):
    return {
        "time": timestamp,
        "fields": {"AXMG": ax, "AYMG": ay, "AZMG": az, "EVNT": event},
    }


@pytest.fixture
def historical_uplinks():
    return [
        _record("2026-09-01T00:00:00+00:00", None, 0, 1),
        _record("2026-09-01T00:01:00+00:00", 0, 0, 0),
        _record("2026-09-01T00:02:00+00:00", 1, 0, 0, 2),
        _record("2026-09-01T00:03:00+00:00", 0, 1, 0, 3),
    ]


def test_angle_history_uses_first_valid_nonzero_sample_as_baseline(historical_uplinks):
    history = build_angle_history(historical_uplinks)

    assert history.baseline is not None
    assert history.baseline.timestamp == datetime(2026, 9, 1, 0, 2, tzinfo=timezone.utc)
    assert history.baseline.event == 2
    assert [angle for _, angle in history.series] == pytest.approx([0.0, 90.0])
    assert [sample.event for sample, _ in history.series] == [2, 3]


def test_calculate_angle_returns_none_for_zero_magnitude():
    records = [
        _record("2026-09-01T00:00:00+00:00", 0, 0, 0),
        _record("2026-09-01T00:01:00+00:00", 1, 0, 0),
    ]

    history = build_angle_history(records)

    assert history.baseline is None
    assert history.series == []
