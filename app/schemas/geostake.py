from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GeoStakeVector(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    timestamp: datetime
    ax: float
    ay: float
    az: float
    event: float | int | str | None = Field(default=None, alias="EVNT")


class GeoStakeAngleSample(GeoStakeVector):
    angle: float


class GeoStakeAngleHistoryResponse(BaseModel):
    deviceName: str
    baseline: GeoStakeVector | None
    series: list[GeoStakeAngleSample]
    message: str | None = None
