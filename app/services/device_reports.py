import calendar
import json
import re
from datetime import datetime, timezone
from io import BytesIO
from typing import Literal
from typing import Any

from influxdb_client import InfluxDBClient
from openpyxl import Workbook
from starlette.concurrency import run_in_threadpool

from app.db.influxdb import INFLUXDB_BUCKET


INTERNAL_REPORT_COLUMNS = {
    "result",
    "table",
    "_start",
    "_stop",
    "_measurement",
}
REPORT_EXCLUDED_FIELD_NAMES = {
    "dr",
    "f_cnt",
    "f_port",
    "adr",
    "confirmed",
    "dev_addr",
    "frequency",
}
SAFE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9_.-]+")
ReportResolution = Literal["daily"] | None


class DeviceReportError(Exception):
    """Base exception for device report generation."""


class DeviceReportNoDataError(DeviceReportError):
    """Raised when there is no data for the requested period."""


def build_month_range(year: int, month: int) -> tuple[datetime, datetime]:
    last_day = calendar.monthrange(year, month)[1]
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year, month, last_day, 23, 59, 59, 999999, tzinfo=timezone.utc)
    return start, end


async def fetch_monthly_device_report_rows(
    db: InfluxDBClient,
    *,
    device_name: str,
    year: int,
    month: int,
    resolution: ReportResolution = None,
) -> list[dict[str, Any]]:
    start, end = build_month_range(year, month)
    query = _build_monthly_report_query(
        device_name=device_name,
        start=start,
        stop=end,
        resolution=resolution,
    )

    try:
        tables = await run_in_threadpool(db.query_api().query, query=query)
    except Exception as exc:
        raise DeviceReportError("Failed to query InfluxDB") from exc

    rows = _rows_from_flux_tables(tables)
    if not rows:
        raise DeviceReportNoDataError("No data found for the requested device and month")

    return rows


def build_excel_report(rows: list[dict[str, Any]]) -> BytesIO:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Datos"

    field_names = sorted(
        {
            key
            for row in rows
            for key in row
            if key != "fecha"
        }
    )
    headers = ["fecha", *field_names]
    worksheet.append(headers)

    for row in rows:
        worksheet.append([row.get(header) for header in headers])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def build_report_filename(device_name: str, year: int, month: int) -> str:
    safe_device_name = SAFE_FILENAME_PATTERN.sub("_", device_name).strip("._") or "device"
    return f"reporte_{safe_device_name}_{year}_{month:02d}.xlsx"


def _build_monthly_report_query(
    *,
    device_name: str,
    start: datetime,
    stop: datetime,
    resolution: ReportResolution,
) -> str:
    excluded_fields = ", ".join(json.dumps(field_name) for field_name in sorted(REPORT_EXCLUDED_FIELD_NAMES))
    start_iso = start.isoformat().replace("+00:00", "Z")
    stop_iso = stop.isoformat().replace("+00:00", "Z")
    aggregation = ""

    if resolution == "daily":
        aggregation = '  |> aggregateWindow(every: 1d, fn: mean, createEmpty: false)\n'

    return f"""
from(bucket: "{INFLUXDB_BUCKET}")
  |> range(start: time(v: {json.dumps(start_iso)}), stop: time(v: {json.dumps(stop_iso)}))
  |> filter(fn: (r) => r["_measurement"] == "sensor_uplink")
  |> filter(fn: (r) => r["device_name"] == {json.dumps(device_name)})
  |> filter(fn: (r) => contains(value: r["_field"], set: [{excluded_fields}]) == false)
{aggregation}  |> keep(columns: ["_time", "_field", "_value"])
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> sort(columns: ["_time"], desc: false)
"""


def _rows_from_flux_tables(tables: list[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for table in tables:
        for record in table.records:
            row = _row_from_record(record.values)
            if len(row) > 1:
                rows.append(row)

    rows.sort(key=lambda item: item["fecha"])
    return rows


def _row_from_record(values: dict[str, Any]) -> dict[str, Any]:
    timestamp = values.get("_time")
    if isinstance(timestamp, datetime):
        fecha = timestamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    else:
        fecha = str(timestamp)

    row: dict[str, Any] = {"fecha": fecha}
    for key, value in values.items():
        if key in INTERNAL_REPORT_COLUMNS or key == "_time":
            continue
        row[key] = value
    return row
