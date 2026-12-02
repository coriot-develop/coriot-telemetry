from fastapi import APIRouter, Depends, HTTPException, Query
from influxdb_client import InfluxDBClient

from app.crud.geostake import get_geostake_uplinks
from app.db.influxdb import get_db_influxdb
from app.schemas.geostake import (
    GeoStakeAngleHistoryResponse,
    GeoStakeAngleSample,
    GeoStakeVector,
)
from app.services.angle import build_angle_history


router = APIRouter(prefix="/stakes", tags=["Geostake"])


@router.get(
    "/{device_name}/angle-history",
    response_model=GeoStakeAngleHistoryResponse,
    summary="Geostake angle history",
    description=(
        "Calculates the angular variation of AXMG, AYMG and AZMG "
        "against the first valid baseline for a GeoStake device and "
        "returns the EVNT event value for each sample."
    ),
)
async def get_angle_history(
    device_name: str,
    start: str = Query("-7d", description="Flux start range"),
    stop: str = Query("now()", description="Flux stop range"),
    limit: int = Query(1000, ge=1, le=10000),
    db: InfluxDBClient = Depends(get_db_influxdb),
):
    uplinks = await get_geostake_uplinks(
        db,
        device_name=device_name,
        start=start,
        stop=stop,
        limit=limit,
    )
    history = build_angle_history(uplinks)

    if history.baseline is None:
        if not uplinks:
            raise HTTPException(status_code=404, detail="GeoStake device or historical data not found")
        return GeoStakeAngleHistoryResponse(
            deviceName=device_name,
            baseline=None,
            series=[],
            message="No hay suficientes datos válidos con AXMG, AYMG y AZMG no nulos para calcular ángulos.",
        )

    return GeoStakeAngleHistoryResponse(
        deviceName=device_name,
        baseline=GeoStakeVector(
            timestamp=history.baseline.timestamp,
            ax=history.baseline.ax,
            ay=history.baseline.ay,
            az=history.baseline.az,
            event=history.baseline.event,
        ),
        series=[
            GeoStakeAngleSample(
                timestamp=sample.timestamp,
                angle=angle,
                ax=sample.ax,
                ay=sample.ay,
                az=sample.az,
                event=sample.event,
            )
            for sample, angle in history.series[:limit]
        ],
    )
