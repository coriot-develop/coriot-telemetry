import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    mqtt_host: str
    mqtt_port: int
    mqtt_username: str | None
    mqtt_password: str | None
    mqtt_topic: str
    mqtt_client_id: str
    influxdb_url: str
    influxdb_token: str
    influxdb_org: str
    influxdb_bucket: str
    log_level: str
    write_uplink_raw: bool
    active_devices_snapshot_path: str | None


def get_settings() -> Settings:
    mqtt_host = os.getenv("MQTT_HOST", "172.20.10.202")
    mqtt_port = int(os.getenv("MQTT_PORT", "1883"))
    mqtt_username = os.getenv("MQTT_USERNAME") or None
    mqtt_password = os.getenv("MQTT_PASSWORD") or None
    mqtt_topic = os.getenv("MQTT_TOPIC", "application/+/device/+/event/up")
    mqtt_client_id = os.getenv("MQTT_CLIENT_ID", "lorawan-ingestor")
    influxdb_url = os.getenv("INFLUXDB_URL")
    influxdb_token = os.getenv("INFLUXDB_TOKEN")
    influxdb_org = os.getenv("INFLUXDB_ORG")
    influxdb_bucket = os.getenv("INFLUXDB_BUCKET")
    log_level = os.getenv("LOG_LEVEL", "INFO")
    write_uplink_raw = os.getenv("WRITE_UPLINK_RAW", "true").lower() == "true"
    active_devices_snapshot_path = os.getenv(
        "ACTIVE_DEVICES_SNAPSHOT_PATH",
        "/runtime/devices-activos.json",
    )

    if not influxdb_url:
        raise ValueError("Missing environment variable: INFLUXDB_URL")
    if not influxdb_token:
        raise ValueError("Missing environment variable: INFLUXDB_TOKEN")
    if not influxdb_org:
        raise ValueError("Missing environment variable: INFLUXDB_ORG")
    if not influxdb_bucket:
        raise ValueError("Missing environment variable: INFLUXDB_BUCKET")

    return Settings(
        mqtt_host=mqtt_host,
        mqtt_port=mqtt_port,
        mqtt_username=mqtt_username,
        mqtt_password=mqtt_password,
        mqtt_topic=mqtt_topic,
        mqtt_client_id=mqtt_client_id,
        influxdb_url=influxdb_url,
        influxdb_token=influxdb_token,
        influxdb_org=influxdb_org,
        influxdb_bucket=influxdb_bucket,
        log_level=log_level,
        write_uplink_raw=write_uplink_raw,
        active_devices_snapshot_path=active_devices_snapshot_path,
    )
