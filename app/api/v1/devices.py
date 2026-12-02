import json
import re
from pathlib import Path
from typing import Literal
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from influxdb_client import InfluxDBClient
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from app.db.influxdb import INFLUXDB_BUCKET, get_db_influxdb
from app.services.device_reports import (
    DeviceReportError,
    DeviceReportNoDataError,
    build_excel_report,
    build_report_filename,
    fetch_monthly_device_report_rows,
)


router = APIRouter()

ACTIVE_DEVICES_SNAPSHOT_PATH = Path("/runtime/devices-activos.json")
RELATIVE_FLUX_DURATION_PATTERN = re.compile(r"^-\d+(ns|us|ms|s|m|h|d|w|mo|y)$")


@router.get("/devices-activos")
async def get_active_devices():
    if not ACTIVE_DEVICES_SNAPSHOT_PATH.exists():
        return {"devices": []}

    try:
        return json.loads(ACTIVE_DEVICES_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"devices": []}


@router.get("/devices/report")
async def download_device_monthly_report(
    device_name: str = Query(..., min_length=1, description="Device name"),
    year: int = Query(..., ge=2000, le=2100, description="Report year"),
    month: int = Query(..., ge=1, le=12, description="Report month"),
    resolution: Literal["daily"] | None = Query(
        default=None,
        description="Optional aggregation resolution. Use 'daily' for daily averages.",
    ),
    db: InfluxDBClient = Depends(get_db_influxdb),
):
    try:
        rows = await fetch_monthly_device_report_rows(
            db,
            device_name=device_name,
            year=year,
            month=month,
            resolution=resolution,
        )
    except DeviceReportNoDataError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DeviceReportError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    output = build_excel_report(rows)
    filename = build_report_filename(device_name, year, month)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/devices/by-dev-eui/{dev_eui}/uplinks")
async def get_device_uplink_history_by_dev_eui(
    dev_eui: str,
    start: str = Query("-24h", description="Flux start range, for example -24h, -7d or an RFC3339 timestamp"),
    stop: str = Query("now()", description="Flux stop range, for example now() or an RFC3339 timestamp"),
    limit: int = Query(100, ge=1, le=1000),
    db: InfluxDBClient = Depends(get_db_influxdb),
):
    uplinks = await _query_device_uplinks(
        db=db,
        filter_field="dev_eui",
        filter_value=dev_eui.lower(),
        fallback_device_name="",
        start=start,
        stop=stop,
        limit=limit,
    )
    normalized_uplinks = [_normalize_sensor_uplink(uplink) for uplink in uplinks]
    return {"dev_eui": dev_eui.lower(), "count": len(normalized_uplinks), "uplinks": normalized_uplinks}


@router.get("/devices/by-dev-eui/{dev_eui}/uplinks/latest")
async def get_device_latest_uplink_by_dev_eui(
    dev_eui: str,
    start: str = Query("-30d", description="Flux start range, for example -24h, -7d or an RFC3339 timestamp"),
    stop: str = Query("now()", description="Flux stop range, for example now() or an RFC3339 timestamp"),
    db: InfluxDBClient = Depends(get_db_influxdb),
):
    uplinks = await _query_device_uplinks(
        db=db,
        filter_field="dev_eui",
        filter_value=dev_eui.lower(),
        fallback_device_name="",
        start=start,
        stop=stop,
        limit=1,
    )
    if not uplinks:
        raise HTTPException(status_code=404, detail="No uplinks found for device")

    return _normalize_sensor_uplink(uplinks[0])


@router.get("/devices/{device_name}/uplinks")
async def get_device_uplink_history(
    device_name: str,
    start: str = Query("-24h", description="Flux start range, for example -24h, -7d or an RFC3339 timestamp"),
    stop: str = Query("now()", description="Flux stop range, for example now() or an RFC3339 timestamp"),
    limit: int = Query(100, ge=1, le=1000),
    db: InfluxDBClient = Depends(get_db_influxdb),
):
    uplinks = await _query_device_uplinks(
        db=db,
        filter_field="device_name",
        filter_value=device_name,
        fallback_device_name=device_name,
        start=start,
        stop=stop,
        limit=limit,
    )
    return {"device_name": device_name, "count": len(uplinks), "uplinks": uplinks}

@router.get("/devices/{device_name}/uplinks/export")
async def export_device_uplinks_csv(
    device_name: str,
    start: str = Query(..., description="Flux start range. Example: 2026-04-23T05:00:00Z"),
    stop: str = Query(..., description="Flux stop range. Example: 2026-04-26T05:00:00Z"),
    db: InfluxDBClient = Depends(get_db_influxdb),
):
    uplinks = await _query_device_uplinks_export(
        db=db,
        filter_field="device_name",
        filter_value=device_name,
        fallback_device_name=device_name,
        start=start,
        stop=stop,
    )

    if not uplinks:
        raise HTTPException(status_code=404, detail="No uplinks found for selected date range")

    field_names = sorted({
        field_name
        for uplink in uplinks
        for field_name in uplink["fields"].keys()
    })

    def generate_csv():
        output = io.StringIO()
        writer = csv.writer(output)

        header = [
            "time",
            "application_id",
            "application_name",
            "device_name",
            "dev_eui",
        ] + field_names

        writer.writerow(header)

        yield output.getvalue()
        output.seek(0)
        output.truncate(0)

        for uplink in uplinks:
            row = [
                uplink.get("time"),
                uplink.get("application_id"),
                uplink.get("application_name"),
                uplink.get("device_name"),
                uplink.get("dev_eui"),
            ]

            for field_name in field_names:
                row.append(uplink["fields"].get(field_name))

            writer.writerow(row)

            yield output.getvalue()
            output.seek(0)
            output.truncate(0)

    filename = f"{device_name}_{start}_{stop}.csv"
    filename = filename.replace(":", "-").replace("/", "-")

    return StreamingResponse(
        generate_csv(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        },
    )
    
@router.get("/devices/{device_name}/uplinks/latest")
async def get_device_latest_uplink(
    device_name: str,
    start: str = Query("-30d", description="Flux start range, for example -24h, -7d or an RFC3339 timestamp"),
    stop: str = Query("now()", description="Flux stop range, for example now() or an RFC3339 timestamp"),
    db: InfluxDBClient = Depends(get_db_influxdb),
):
    uplinks = await _query_device_uplinks(
        db=db,
        filter_field="device_name",
        filter_value=device_name,
        fallback_device_name=device_name,
        start=start,
        stop=stop,
        limit=1,
    )
    if not uplinks:
        raise HTTPException(status_code=404, detail="No uplinks found for device")

    return uplinks[0]


async def _query_device_uplinks(
    db: InfluxDBClient,
    filter_field: str,
    filter_value: str,
    fallback_device_name: str,
    start: str,
    stop: str,
    limit: int,
) -> list[dict]:
    start_expression = _flux_time_expression(start)
    stop_expression = _flux_time_expression(stop)
    query = f'''
from(bucket: "{INFLUXDB_BUCKET}")
  |> range(start: {start_expression}, stop: {stop_expression})
  |> filter(fn: (r) => r["_measurement"] == "sensor_uplink")
  |> filter(fn: (r) => r[{json.dumps(filter_field)}] == {json.dumps(filter_value)})
'''

    query_api = db.query_api()
    tables = await run_in_threadpool(query_api.query, query=query)
    uplinks_by_key = {}

    for table in tables:
        for record in table.records:
            _merge_uplink_record(uplinks_by_key, record, fallback_device_name)

    uplinks = [
        uplink for uplink in uplinks_by_key.values() if uplink["fields"] and any(value is not None for value in uplink["fields"].values())
    ]
    uplinks.sort(key=lambda item: item["time"], reverse=True)
    return uplinks[:limit]


def _merge_uplink_record(uplinks_by_key: dict, record, device_name: str) -> None:
    timestamp = record.get_time().isoformat()
    key = (
        timestamp,
        record.values.get("application_id", ""),
        record.values.get("application_name", ""),
        record.values.get("device_name", device_name),
        record.values.get("dev_eui", ""),
    )
    uplink = uplinks_by_key.setdefault(
        key,
        {
            "time": timestamp,
            "application_id": record.values.get("application_id", ""),
            "application_name": record.values.get("application_name", ""),
            "device_name": record.values.get("device_name", device_name),
            "dev_eui": record.values.get("dev_eui", ""),
            "fields": {},
        },
    )

    field_name = record.values.get("_field")
    if field_name not in _excluded_field_names():
        uplink["fields"][field_name] = record.values.get("_value")


def _normalize_sensor_uplink(uplink: dict) -> dict:
    fields = dict(uplink.get("fields", {}))
    for index in range(6):
        source_key = f"SENS_{index}_TEMP"
        target_key = f"temp{index + 1}"
        if source_key in fields:
            fields[target_key] = fields[source_key]

    return {**uplink, "fields": fields}


def _flux_time_expression(value: str) -> str:
    if value == "now()":
        return value
    if RELATIVE_FLUX_DURATION_PATTERN.match(value):
        return value
    return f"time(v: {json.dumps(value)})"


def _record_fields(values: dict) -> dict:
    excluded_keys = {
        "result",
        "table",
        "_start",
        "_stop",
        "_time",
        "_measurement",
        "application_id",
        "application_name",
        "device_name",
        "dev_eui",
        "device_profile_name",
        "region_config_id",
        "tenant_name",
    }
    return {key: value for key, value in values.items() if key not in excluded_keys}


def _excluded_field_names() -> set[str]:
    return {
        "dr",
        "f_cnt",
        "f_port",
        "adr",
        "confirmed",
        "dev_addr",
        "frequency",
    }

async def _query_device_uplinks_export(
    db: InfluxDBClient,
    filter_field: str,
    filter_value: str,
    fallback_device_name: str,
    start: str,
    stop: str,
) -> list[dict]:
    start_expression = _flux_time_expression(start)
    stop_expression = _flux_time_expression(stop)

    query = f'''
from(bucket: "{INFLUXDB_BUCKET}")
  |> range(start: {start_expression}, stop: {stop_expression})
  |> filter(fn: (r) => r["_measurement"] == "sensor_uplink")
  |> filter(fn: (r) => r[{json.dumps(filter_field)}] == {json.dumps(filter_value)})
'''

    query_api = db.query_api()
    tables = await run_in_threadpool(query_api.query, query=query)

    uplinks_by_key = {}

    for table in tables:
        for record in table.records:
            _merge_uplink_record(
                uplinks_by_key,
                record,
                fallback_device_name
            )

    uplinks = [
        uplink
        for uplink in uplinks_by_key.values()
        if uplink["fields"]
        and any(value is not None for value in uplink["fields"].values())
    ]

    # Para exportación es mejor orden cronológico normal
    uplinks.sort(key=lambda item: item["time"])

    return uplinks
