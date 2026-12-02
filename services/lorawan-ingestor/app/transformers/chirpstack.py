import json
import math
from collections.abc import Iterable
from datetime import datetime, timezone
from numbers import Number

from influxdb_client import Point


def build_points_from_uplink(payload: dict, include_raw: bool = True) -> list[Point]:
    topic_info = payload.get("_topic_info") or {}
    device_info = payload.get("deviceInfo") or {}
    application_info = payload.get("applicationInfo") or {}
    object_payload = payload.get("object") or {}
    numeric_fields = _flatten_numeric_fields(object_payload)
    metadata_fields = _metadata_fields(payload)
    timestamp = parse_event_time(payload.get("time"))

    sensor_point = (
        Point("sensor_uplink")
        .tag("application_id", str(topic_info.get("application_id") or application_info.get("applicationId", "")))
        .tag("application_name", str(application_info.get("applicationName", "")))
        .tag("device_name", str(device_info.get("deviceName", "")))
        .tag("dev_eui", str(topic_info.get("dev_eui") or device_info.get("devEui", "")))
        .tag("device_profile_name", str(device_info.get("deviceProfileName", "")))
        .tag("tenant_name", str(device_info.get("tenantName", "")))
        .tag("region_config_id", str(payload.get("regionConfigId", "")))
        .time(timestamp)
    )

    sensor_fields = {**metadata_fields, **numeric_fields}
    modulation = _modulation_parameters(payload)
    code_rate = modulation.get("codeRate")
    if isinstance(code_rate, str):
        sensor_point.tag("code_rate", code_rate)
    for key, value in sensor_fields.items():
        sensor_point.field(key, value)

    points = [sensor_point]

    rx_info = payload.get("rxInfo") or []
    for gateway in rx_info:
        gateway_time = _parse_ns_timestamp(gateway.get("nsTime")) or timestamp
        gateway_point = (
            Point("gateway_rx")
            .tag("application_id", str(topic_info.get("application_id") or application_info.get("applicationId", "")))
            .tag("application_name", str(application_info.get("applicationName", "")))
            .tag("device_name", str(device_info.get("deviceName", "")))
            .tag("dev_eui", str(topic_info.get("dev_eui") or device_info.get("devEui", "")))
            .tag("gateway_id", str(gateway.get("gatewayId", "")))
            .tag("region_config_id", str(payload.get("regionConfigId", "")))
            .time(gateway_time)
        )

        gateway_fields = _numeric_gateway_fields(gateway)
        for key, value in gateway_fields.items():
            gateway_point.field(key, value)

        points.append(gateway_point)

    raw_point = _build_raw_point(payload, topic_info, application_info, device_info, timestamp)
    if include_raw and raw_point is not None:
        points.append(raw_point)

    return points


def device_summary_from_payload(payload: dict) -> dict[str, str]:
    topic_info = payload.get("_topic_info") or {}
    device_info = payload.get("deviceInfo") or {}
    application_info = payload.get("applicationInfo") or {}

    return {
        "application_id": str(topic_info.get("application_id") or application_info.get("applicationId", "")),
        "application_name": str(application_info.get("applicationName", "")),
        "device_name": str(device_info.get("deviceName", "")),
        "dev_eui": str(topic_info.get("dev_eui") or device_info.get("devEui", "")),
    }


def _metadata_fields(payload: dict) -> dict[str, float | int | str]:
    fields: dict[str, float | int | str] = {}

    dr = payload.get("dr")
    f_cnt = payload.get("fCnt")
    f_port = payload.get("fPort")
    adr = payload.get("adr")
    confirmed = payload.get("confirmed")
    dev_addr = payload.get("devAddr")

    if isinstance(dr, Number):
        fields["dr"] = int(dr)
    if isinstance(f_cnt, Number):
        fields["f_cnt"] = int(f_cnt)
    if isinstance(f_port, Number):
        fields["f_port"] = int(f_port)
    if isinstance(adr, bool):
        fields["adr"] = int(adr)
    if isinstance(confirmed, bool):
        fields["confirmed"] = int(confirmed)
    if isinstance(dev_addr, str):
        fields["dev_addr"] = dev_addr

    tx_info = payload.get("txInfo")
    if not isinstance(tx_info, dict):
        tx_info = {}
    frequency = tx_info.get("frequency")
    if isinstance(frequency, Number):
        fields["frequency"] = int(frequency)

    modulation = _modulation_parameters(payload)
    for source, target in (("bandwidth", "bandwidth"), ("spreadingFactor", "spreading_factor")):
        value = modulation.get(source)
        if isinstance(value, bool):
            continue
        if isinstance(value, int) or (isinstance(value, float) and math.isfinite(value)):
            fields[target] = int(value)

    return fields


def _modulation_parameters(payload: dict) -> dict:
    tx_info = payload.get("txInfo")
    if not isinstance(tx_info, dict):
        return {}
    modulation = tx_info.get("modulation")
    if not isinstance(modulation, dict):
        return {}
    # Accept the direct format and ChirpStack's nested LoRa parameters.
    lora = modulation.get("lora")
    if isinstance(lora, dict):
        return {**lora, **modulation}
    return modulation


def _numeric_gateway_fields(gateway: dict) -> dict[str, float | int]:
    fields: dict[str, float | int] = {}
    integer_fields = {"rssi", "channel", "rfChain", "uplinkId"}
    float_fields = {"snr"}

    for key in ("rssi", "snr", "channel", "rfChain", "uplinkId"):
        value = gateway.get(key)
        if isinstance(value, bool):
            fields[_normalize_gateway_field_name(key)] = int(value)
        elif isinstance(value, Number):
            field_name = _normalize_gateway_field_name(key)
            if key in integer_fields:
                fields[field_name] = int(value)
            elif key in float_fields:
                fields[field_name] = float(value)

    crc_status = gateway.get("crcStatus")
    if isinstance(crc_status, str):
        fields["crc_status"] = _crc_status_to_number(crc_status)

    location = gateway.get("location") or {}
    latitude = location.get("latitude")
    longitude = location.get("longitude")
    altitude = location.get("altitude")

    if isinstance(latitude, Number):
        fields["latitude"] = float(latitude)
    if isinstance(longitude, Number):
        fields["longitude"] = float(longitude)
    if isinstance(altitude, Number):
        fields["altitude"] = int(altitude)

    return fields


def _flatten_numeric_fields(
    payload: dict,
    prefix: str = "",
) -> dict[str, float | int]:
    fields: dict[str, float | int] = {}

    for key, value in payload.items():
        field_name = f"{prefix}_{key}" if prefix else key

        if isinstance(value, bool):
            continue
        elif isinstance(value, Number):
            fields[field_name] = value
        elif isinstance(value, dict):
            fields.update(_flatten_numeric_fields(value, field_name))
        elif isinstance(value, list):
            fields.update(_flatten_numeric_list(value, field_name))

    return fields


def _flatten_numeric_list(values: Iterable, prefix: str) -> dict[str, float | int]:
    fields: dict[str, float | int] = {}

    for index, value in enumerate(values):
        field_name = f"{prefix}_{index}"
        if isinstance(value, bool):
            continue
        elif isinstance(value, Number):
            fields[field_name] = value
        elif isinstance(value, dict):
            fields.update(_flatten_numeric_fields(value, field_name))

    return fields


def parse_event_time(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)

    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)


def _parse_ns_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None

    try:
        normalized = value.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _build_raw_point(
    payload: dict,
    topic_info: dict,
    application_info: dict,
    device_info: dict,
    timestamp: datetime,
) -> Point | None:
    raw_payload = dict(payload)
    raw_payload.pop("_topic_info", None)

    try:
        serialized_payload = json.dumps(raw_payload, default=str, sort_keys=True)
    except TypeError:
        return None

    return (
        Point("uplink_raw")
        .tag("application_id", str(topic_info.get("application_id") or application_info.get("applicationId", "")))
        .tag("application_name", str(application_info.get("applicationName", "")))
        .tag("device_name", str(device_info.get("deviceName", "")))
        .tag("dev_eui", str(topic_info.get("dev_eui") or device_info.get("devEui", "")))
        .field("payload_json", serialized_payload)
        .time(timestamp)
    )


def _normalize_gateway_field_name(value: str) -> str:
    normalized = []
    for char in value:
        if char.isupper():
            normalized.append("_")
            normalized.append(char.lower())
        else:
            normalized.append(char)
    return "".join(normalized).lstrip("_")


def _crc_status_to_number(value: str) -> int:
    mapping = {
        "CRC_OK": 1,
        "CRC_BAD": 2,
        "NO_CRC": 3,
    }
    return mapping.get(value, 0)
