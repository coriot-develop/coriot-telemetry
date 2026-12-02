import json
from datetime import datetime, timezone

import pytest

from app.device_registry import DeviceRegistry


@pytest.mark.asyncio
async def test_device_registry_tracks_active_devices(tmp_path):
    snapshot_path = tmp_path / "devices-activos.json"
    registry = DeviceRegistry(str(snapshot_path))

    await registry.register_uplink(
        application_id="app-1",
        application_name="field-sensors",
        device_name="temperature-sensor",
        dev_eui="0102030405060708",
        seen_at=datetime(2026, 3, 23, 12, 34, 56, tzinfo=timezone.utc),
    )
    await registry.register_uplink(
        application_id="app-1",
        application_name="field-sensors",
        device_name="temperature-sensor",
        dev_eui="0102030405060708",
        seen_at=datetime(2026, 3, 23, 12, 35, 56, tzinfo=timezone.utc),
    )

    devices = registry.list_devices()
    assert len(devices) == 1
    assert devices[0].uplink_count == 2
    assert devices[0].dev_eui == "0102030405060708"

    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert snapshot["devices"][0]["device_name"] == "temperature-sensor"
    assert snapshot["devices"][0]["uplink_count"] == 2
