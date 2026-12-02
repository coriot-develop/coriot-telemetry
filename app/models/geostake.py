from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class AngleSample:
    timestamp: datetime
    ax: float
    ay: float
    az: float
    event: float | int | str | None = None


@dataclass(frozen=True)
class AngleHistory:
    baseline: AngleSample | None
    series: list[tuple[AngleSample, float]]
