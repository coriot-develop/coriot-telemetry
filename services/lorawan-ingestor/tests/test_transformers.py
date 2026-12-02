import json
from copy import deepcopy
from datetime import datetime

import pytest
from influxdb_client import Point

from app.transformers.chirpstack import build_points_from_uplink, device_summary_from_payload


def test_build_points_from_uplink_creates_sensor_and_gateway_points(sample_uplink_payload):
    sample_uplink_payload["_topic"] = "application/app-1/device/0102030405060708/event/up"
    sample_uplink_payload["_topic_info"] = {
        "application_id": "app-1",
        "dev_eui": "0102030405060708",
    }

    points = build_points_from_uplink(sample_uplink_payload)

    assert len(points) == 4

    sensor_line = points[0].to_line_protocol()
    assert sensor_line.startswith("sensor_uplink,")
    assert "application_id=app-1" in sensor_line
    assert "application_name=field-sensors" in sensor_line
    assert "dev_eui=0102030405060708" in sensor_line
    assert "device_name=temperature-sensor" in sensor_line
    assert "device_profile_name=thermo-profile" in sensor_line
    assert "tenant_name=demo-tenant" in sensor_line
    assert "region_config_id=eu868" in sensor_line
    assert "temperature=23.5" in sensor_line
    assert "humidity=61i" in sensor_line
    assert "battery_voltage=3.71" in sensor_line
    assert "channels_0=10i" in sensor_line
    assert "channels_1=11i" in sensor_line
    assert "dr=5i" in sensor_line
    assert "f_cnt=42i" in sensor_line
    assert "f_port=10i" in sensor_line
    assert "adr=1i" in sensor_line
    assert "confirmed=0i" in sensor_line
    assert "dev_addr=\"00abc123\"" in sensor_line
    assert "frequency=868100000i" in sensor_line


def test_build_points_from_uplink_creates_multiple_gateway_rx_points(sample_uplink_payload):
    sample_uplink_payload["_topic_info"] = {
        "application_id": "app-1",
        "dev_eui": "0102030405060708",
    }
    points = build_points_from_uplink(sample_uplink_payload)

    gateway_lines = [point.to_line_protocol() for point in points[1:3]]

    assert len(gateway_lines) == 2
    assert gateway_lines[0].startswith("gateway_rx,")
    assert "application_id=app-1" in gateway_lines[0]
    assert "application_name=field-sensors" in gateway_lines[0]
    assert "gateway_id=gw-1" in gateway_lines[0]
    assert "region_config_id=eu868" in gateway_lines[0]
    assert "rssi=-57i" in gateway_lines[0]
    assert "snr=7.2" in gateway_lines[0]
    assert "channel=2i" in gateway_lines[0]
    assert "rf_chain=1i" in gateway_lines[0]
    assert "uplink_id=9876i" in gateway_lines[0]
    assert "crc_status=1i" in gateway_lines[0]
    assert "latitude=4.711" in gateway_lines[0]
    assert "longitude=-74.0721" in gateway_lines[0]
    assert "altitude=2630i" in gateway_lines[0]

    assert "gateway_id=gw-2" in gateway_lines[1]
    assert "rssi=-63i" in gateway_lines[1]
    assert "snr=5.8" in gateway_lines[1]
    assert "rf_chain=0i" in gateway_lines[1]
    assert "uplink_id=9877i" in gateway_lines[1]
    assert "crc_status=2i" in gateway_lines[1]


def test_build_points_from_uplink_normalizes_gateway_numeric_types(sample_uplink_payload):
    sample_uplink_payload["_topic_info"] = {
        "application_id": "app-1",
        "dev_eui": "0102030405060708",
    }
    sample_uplink_payload["rxInfo"][0]["rssi"] = -57.9
    sample_uplink_payload["rxInfo"][0]["snr"] = 7
    sample_uplink_payload["rxInfo"][0]["channel"] = 2.0
    sample_uplink_payload["rxInfo"][0]["rfChain"] = 1.0
    sample_uplink_payload["rxInfo"][0]["uplinkId"] = 9876.0
    sample_uplink_payload["rxInfo"][0]["location"]["altitude"] = 2630.9

    points = build_points_from_uplink(sample_uplink_payload)
    gateway_line = points[1].to_line_protocol()

    assert "rssi=-57i" in gateway_line
    assert "snr=7" in gateway_line
    assert "channel=2i" in gateway_line
    assert "rf_chain=1i" in gateway_line
    assert "uplink_id=9876i" in gateway_line
    assert "altitude=2630i" in gateway_line


def test_build_points_from_uplink_creates_raw_measurement(sample_uplink_payload):
    sample_uplink_payload["_topic_info"] = {
        "application_id": "app-1",
        "dev_eui": "0102030405060708",
    }

    points = build_points_from_uplink(sample_uplink_payload, include_raw=True)

    raw_line = points[-1].to_line_protocol()
    assert raw_line.startswith("uplink_raw,")
    assert "payload_json=" in raw_line


def test_device_summary_from_payload_prefers_topic_info(sample_uplink_payload):
    sample_uplink_payload["_topic_info"] = {
        "application_id": "topic-app",
        "dev_eui": "ABCDEF0123456789",
    }

    summary = device_summary_from_payload(sample_uplink_payload)

    assert summary == {
        "application_id": "topic-app",
        "application_name": "field-sensors",
        "device_name": "temperature-sensor",
        "dev_eui": "ABCDEF0123456789",
    }


@pytest.mark.parametrize("nested", [False, True])
def test_modulation_fields_and_tag_preserve_other_measurements(sample_uplink_payload, nested):
    baseline = build_points_from_uplink(sample_uplink_payload)
    modulation = {"bandwidth": 125000, "spreadingFactor": 7, "codeRate": "CR_4_5"}
    sample_uplink_payload["txInfo"]["modulation"] = {"lora": modulation} if nested else modulation
    original = deepcopy(sample_uplink_payload)

    points = build_points_from_uplink(sample_uplink_payload)
    tags, fields, timestamp = points[0].to_line_protocol().split(" ")
    assert "code_rate=CR_4_5" in tags.split(",")
    assert "code_rate=" not in fields
    assert "bandwidth=125000i" in fields.split(",")
    assert "spreading_factor=7i" in fields.split(",")
    assert "bandwidth=" not in tags
    assert "spreading_factor=" not in tags
    assert "frequency=868100000i" in fields.split(",")
    assert "dr=5i" in fields.split(",")
    assert timestamp == baseline[0].to_line_protocol().rsplit(" ", 1)[1]
    assert [p.to_line_protocol() for p in points[1:3]] == [
        p.to_line_protocol() for p in baseline[1:3]
    ]
    expected_raw = (
        Point("uplink_raw")
        .tag("application_id", "app-1")
        .tag("application_name", "field-sensors")
        .tag("device_name", "temperature-sensor")
        .tag("dev_eui", "0102030405060708")
        .field("payload_json", json.dumps(original, sort_keys=True))
        .time(datetime.fromisoformat(original["time"].replace("Z", "+00:00")))
    )
    assert points[-1].to_line_protocol() == expected_raw.to_line_protocol()
    assert sample_uplink_payload == original
    assert len(build_points_from_uplink(sample_uplink_payload, include_raw=False)) == 3


@pytest.mark.parametrize("tx_info", [
    None, {}, "invalid", [], 42, True,
    {"modulation": None}, {"modulation": {}}, {"modulation": "invalid"},
    {"modulation": []}, {"modulation": 42}, {"modulation": True},
    {"modulation": {"lora": None}}, {"modulation": {"lora": "invalid"}},
])
def test_missing_or_invalid_modulation_is_omitted(sample_uplink_payload, tx_info):
    sample_uplink_payload["txInfo"] = tx_info
    line = build_points_from_uplink(sample_uplink_payload)[0].to_line_protocol()
    for name in ("bandwidth", "spreading_factor", "code_rate"):
        assert f"{name}=" not in line
    assert "dr=5i" in line


def test_absent_tx_info_is_safe(sample_uplink_payload):
    del sample_uplink_payload["txInfo"]
    line = build_points_from_uplink(sample_uplink_payload)[0].to_line_protocol()
    assert "frequency=" not in line
    assert "bandwidth=" not in line
    assert "spreading_factor=" not in line
    assert "code_rate=" not in line
    assert "dr=5i" in line


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("invalid", [None, "125000", True, False, [], {}, float("nan"), float("inf")])
def test_invalid_numeric_modulation_fields_are_omitted(sample_uplink_payload, nested, invalid):
    modulation = {"bandwidth": invalid, "spreadingFactor": invalid, "codeRate": "CR_4_5"}
    sample_uplink_payload["txInfo"]["modulation"] = {"lora": modulation} if nested else modulation
    line = build_points_from_uplink(sample_uplink_payload)[0].to_line_protocol()
    assert "bandwidth=" not in line
    assert "spreading_factor=" not in line
    assert "code_rate=CR_4_5" in line
    assert "frequency=868100000i" in line


@pytest.mark.parametrize("code_rate", [None, 45, True, [], {}])
def test_incomplete_modulation_and_invalid_code_rate(sample_uplink_payload, code_rate):
    sample_uplink_payload["txInfo"]["modulation"] = {"bandwidth": 125000.0, "codeRate": code_rate}
    line = build_points_from_uplink(sample_uplink_payload)[0].to_line_protocol()
    assert "bandwidth=125000i" in line
    assert "spreading_factor=" not in line
    assert "code_rate=" not in line
    assert "frequency=868100000i" in line


def test_direct_modulation_parameters_take_precedence(sample_uplink_payload):
    sample_uplink_payload["txInfo"]["modulation"] = {
        "bandwidth": 250000,
        "spreadingFactor": 8,
        "codeRate": "CR_4_6",
        "lora": {"bandwidth": 125000, "spreadingFactor": 7, "codeRate": "CR_4_5"},
    }
    line = build_points_from_uplink(sample_uplink_payload)[0].to_line_protocol()
    assert "bandwidth=250000i" in line
    assert "spreading_factor=8i" in line
    assert "code_rate=CR_4_6" in line
