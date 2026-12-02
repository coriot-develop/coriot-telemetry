import sys
from pathlib import Path

import pytest


SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.config import Settings


@pytest.fixture
def sample_uplink_payload():
    return {
        "time": "2026-03-23T12:34:56Z",
        "deduplicationId": "dedup-123",
        "regionConfigId": "eu868",
        "devAddr": "00abc123",
        "adr": True,
        "dr": 5,
        "fCnt": 42,
        "fPort": 10,
        "confirmed": False,
        "deviceInfo": {
            "devEui": "0102030405060708",
            "deviceName": "temperature-sensor",
            "tenantName": "demo-tenant",
            "deviceProfileName": "thermo-profile",
        },
        "applicationInfo": {
            "applicationId": "app-1",
            "applicationName": "field-sensors",
        },
        "txInfo": {
            "frequency": 868100000,
        },
        "object": {
            "temperature": 23.5,
            "humidity": 61,
            "battery": {
                "voltage": 3.71,
                "low": False,
            },
            "channels": [
                10,
                11,
            ],
        },
        "rxInfo": [
            {
                "gatewayId": "gw-1",
                "gatewayName": "north-gateway",
                "rssi": -57,
                "snr": 7.2,
                "channel": 2,
                "rfChain": 1,
                "uplinkId": 9876,
                "crcStatus": "CRC_OK",
                "nsTime": "2026-03-23T12:34:56.123456+00:00",
                "location": {
                    "latitude": 4.711,
                    "longitude": -74.0721,
                    "altitude": 2630,
                },
            },
            {
                "gatewayId": "gw-2",
                "gatewayName": "south-gateway",
                "rssi": -63,
                "snr": 5.8,
                "channel": 1,
                "rfChain": 0,
                "uplinkId": 9877,
                "crcStatus": "CRC_BAD",
                "location": {
                    "latitude": 4.61,
                    "longitude": -74.08,
                    "altitude": 2605,
                },
            },
        ],
    }


@pytest.fixture
def sample_settings():
    return Settings(
        mqtt_host="emqx",
        mqtt_port=1883,
        mqtt_username=None,
        mqtt_password=None,
        mqtt_topic="application/+/device/+/event/up",
        mqtt_client_id="lorawan-ingestor",
        influxdb_url="http://influxdb:8086",
        influxdb_token="token",
        influxdb_org="org",
        influxdb_bucket="bucket",
        log_level="INFO",
        write_uplink_raw=True,
        active_devices_snapshot_path=None,
    )
