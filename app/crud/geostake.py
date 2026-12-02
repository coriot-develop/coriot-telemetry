import json
import re

from influxdb_client import InfluxDBClient
from starlette.concurrency import run_in_threadpool

from app.db.influxdb import INFLUXDB_BUCKET


GEOSTAKE_APPLICATION_ID = "ec06b187-ac7b-4599-945d-c065c6b0857f"
RELATIVE_FLUX_DURATION_PATTERN = re.compile(r"^-\d+(ns|us|ms|s|m|h|d|w|mo|y)$")


async def get_geostake_uplinks(
    db: InfluxDBClient,
    *,
    device_name: str,
    start: str,
    stop: str,
    limit: int,
) -> list[dict]:
    query = f'''
from(bucket: "{INFLUXDB_BUCKET}")
  |> range(start: {_flux_time_expression(start)}, stop: {_flux_time_expression(stop)})
  |> filter(fn: (r) => r["_measurement"] == "sensor_uplink")
  |> filter(fn: (r) => r["application_id"] == {json.dumps(GEOSTAKE_APPLICATION_ID)})
  |> filter(fn: (r) => r["device_name"] == {json.dumps(device_name)})
'''

    tables = await run_in_threadpool(db.query_api().query, query=query)
    uplinks_by_key: dict[tuple, dict] = {}

    for table in tables:
        for record in table.records:
            timestamp = record.get_time().isoformat()
            values = record.values
            key = (
                timestamp,
                values.get("application_id", ""),
                values.get("application_name", ""),
                values.get("device_name", device_name),
                values.get("dev_eui", ""),
            )
            uplink = uplinks_by_key.setdefault(
                key,
                {
                    "time": timestamp,
                    "application_id": values.get("application_id", ""),
                    "application_name": values.get("application_name", ""),
                    "device_name": values.get("device_name", device_name),
                    "dev_eui": values.get("dev_eui", ""),
                    "fields": {},
                },
            )
            field_name = values.get("_field")
            if field_name:
                uplink["fields"][field_name] = values.get("_value")

    uplinks = [
        uplink
        for uplink in uplinks_by_key.values()
        if uplink["fields"]
    ]
    uplinks.sort(key=lambda item: item["time"])
    return uplinks


def _flux_time_expression(value: str) -> str:
    if value == "now()":
        return value
    if RELATIVE_FLUX_DURATION_PATTERN.match(value):
        return value
    return f"time(v: {json.dumps(value)})"
