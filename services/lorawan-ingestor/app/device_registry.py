import asyncio
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


logger = logging.getLogger(__name__)


@dataclass
class ActiveDevice:
    application_id: str
    application_name: str
    device_name: str
    dev_eui: str
    last_seen: str
    uplink_count: int


class DeviceRegistry:
    def __init__(self, snapshot_path: str | None = None):
        self.snapshot_path = Path(snapshot_path) if snapshot_path else None
        self.devices: dict[str, ActiveDevice] = {}
        self._lock = asyncio.Lock()

    async def register_uplink(
        self,
        application_id: str,
        application_name: str,
        device_name: str,
        dev_eui: str,
        seen_at: datetime,
    ) -> None:
        async with self._lock:
            device = self.devices.get(dev_eui)
            seen_at_iso = seen_at.astimezone(timezone.utc).isoformat()

            if device is None:
                device = ActiveDevice(
                    application_id=application_id,
                    application_name=application_name,
                    device_name=device_name,
                    dev_eui=dev_eui,
                    last_seen=seen_at_iso,
                    uplink_count=1,
                )
                self.devices[dev_eui] = device
                logger.info(
                    "Registered new active device %s (%s) in application %s",
                    device_name,
                    dev_eui,
                    application_name,
                )
            else:
                device.last_seen = seen_at_iso
                device.uplink_count += 1

            await self._write_snapshot()

            logger.info(
                "Active devices summary: %s",
                ", ".join(
                    f"{item.application_name}/{item.device_name} ({item.dev_eui}) uplinks={item.uplink_count}"
                    for item in self.list_devices()
                ) or "none",
            )

    def list_devices(self) -> list[ActiveDevice]:
        return sorted(self.devices.values(), key=lambda item: item.dev_eui)

    def summary_text(self) -> str:
        devices = self.list_devices()
        if not devices:
            return "none"

        return ", ".join(
            f"{item.application_name}/{item.device_name} ({item.dev_eui}) uplinks={item.uplink_count}"
            for item in devices
        )

    async def _write_snapshot(self) -> None:
        if not self.snapshot_path:
            return

        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"devices": [asdict(device) for device in self.list_devices()]}
        self.snapshot_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
