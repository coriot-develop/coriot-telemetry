import asyncio
import logging

from app.config import get_settings
from app.device_registry import DeviceRegistry
from app.influx_writer import InfluxWriter
from app.mqtt_consumer import MqttConsumer
from app.transformers.chirpstack import (
    build_points_from_uplink,
    device_summary_from_payload,
    parse_event_time,
)


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


async def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    writer = InfluxWriter(settings)
    consumer = MqttConsumer(settings)
    registry = DeviceRegistry(settings.active_devices_snapshot_path)
    logger = logging.getLogger(__name__)

    async def periodic_summary_logger() -> None:
        while True:
            await asyncio.sleep(60)
            logger.info("Active devices periodic summary: %s", registry.summary_text())

    async def handle_message(payload: dict) -> None:
        summary = device_summary_from_payload(payload)
        event_time = parse_event_time(payload.get("time"))

        logger.info(
            "Uplink received | application_name=%s | device_name=%s | dev_eui=%s | f_cnt=%s | time=%s",
            summary["application_name"],
            summary["device_name"],
            summary["dev_eui"],
            payload.get("fCnt"),
            event_time.isoformat(),
        )

        await registry.register_uplink(
            application_id=summary["application_id"],
            application_name=summary["application_name"],
            device_name=summary["device_name"],
            dev_eui=summary["dev_eui"],
            seen_at=event_time,
        )

        points = build_points_from_uplink(payload, include_raw=settings.write_uplink_raw)
        if not points:
            logger.info("Message did not produce any InfluxDB points")
            return
        try:
            await writer.write_points(points)
        except Exception:
            logger.exception(
                "Failed to persist uplink for device %s (%s)",
                summary["device_name"],
                summary["dev_eui"],
            )

    try:
        summary_task = asyncio.create_task(periodic_summary_logger())
        try:
            await consumer.consume(handle_message)
        finally:
            summary_task.cancel()
    finally:
        await writer.close()


if __name__ == "__main__":
    asyncio.run(run())
