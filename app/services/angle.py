import math
from collections.abc import Iterable
from datetime import datetime
from numbers import Real

from app.models.geostake import AngleHistory, AngleSample


AX_FIELD = "AXMG"
AY_FIELD = "AYMG"
AZ_FIELD = "AZMG"


def calculate_angle_degrees(baseline: AngleSample, sample: AngleSample) -> float | None:
    """Calculate the angle between two 3D acceleration vectors in degrees."""
    baseline_magnitude = _magnitude(baseline)
    sample_magnitude = _magnitude(sample)
    if baseline_magnitude == 0 or sample_magnitude == 0:
        return None

    dot_product = (
        baseline.ax * sample.ax
        + baseline.ay * sample.ay
        + baseline.az * sample.az
    )
    cosine = dot_product / (baseline_magnitude * sample_magnitude)
    cosine = max(-1.0, min(1.0, cosine))
    return math.degrees(math.acos(cosine))


def build_angle_history(samples: Iterable[dict]) -> AngleHistory:
    """Build an angle series from historical uplink records."""
    valid_samples = sorted(
        (
            sample
            for record in samples
            if (sample := _sample_from_record(record)) is not None
        ),
        key=lambda sample: sample.timestamp,
    )

    baseline = next(
        (sample for sample in valid_samples if _magnitude(sample) > 0),
        None,
    )
    if baseline is None:
        return AngleHistory(baseline=None, series=[])

    series: list[tuple[AngleSample, float]] = []
    for sample in valid_samples:
        angle = calculate_angle_degrees(baseline, sample)
        if angle is not None:
            series.append((sample, 0.0 if sample is baseline else angle))

    return AngleHistory(baseline=baseline, series=series)


def _sample_from_record(record: dict) -> AngleSample | None:
    timestamp_value = record.get("time") or record.get("timestamp")
    fields = record.get("fields") or {}
    if not isinstance(timestamp_value, str):
        return None

    try:
        timestamp = datetime.fromisoformat(timestamp_value.replace("Z", "+00:00"))
        values = (fields[AX_FIELD], fields[AY_FIELD], fields[AZ_FIELD])
        if not all(isinstance(value, Real) and not isinstance(value, bool) for value in values):
            return None
        vector = tuple(float(value) for value in values)
        if not all(math.isfinite(value) for value in vector):
            return None
    except (KeyError, TypeError, ValueError):
        return None

    event = fields.get("EVNT")
    if isinstance(event, bool):
        event = None
    elif not isinstance(event, (Real, str)) and event is not None:
        event = None

    return AngleSample(
        timestamp=timestamp,
        ax=vector[0],
        ay=vector[1],
        az=vector[2],
        event=event,
    )


def _magnitude(sample: AngleSample) -> float:
    return math.sqrt(sample.ax**2 + sample.ay**2 + sample.az**2)
