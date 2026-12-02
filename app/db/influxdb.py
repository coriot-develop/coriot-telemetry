import os

from dotenv import load_dotenv
from influxdb_client import InfluxDBClient


load_dotenv()

INFLUXDB_URL = os.getenv("INFLUXDB_URL")
INFLUXDB_TOKEN = os.getenv("INFLUXDB_TOKEN")
INFLUXDB_ORG = os.getenv("INFLUXDB_ORG")
INFLUXDB_BUCKET = os.getenv("INFLUXDB_BUCKET")

if not INFLUXDB_URL:
    raise ValueError("Missing environment variable: INFLUXDB_URL")

if not INFLUXDB_TOKEN:
    raise ValueError("Missing environment variable: INFLUXDB_TOKEN")

if not INFLUXDB_ORG:
    raise ValueError("Missing environment variable: INFLUXDB_ORG")

if not INFLUXDB_BUCKET:
    raise ValueError("Missing environment variable: INFLUXDB_BUCKET")


def get_influxdb_client():
    return InfluxDBClient(
        url=INFLUXDB_URL,
        token=INFLUXDB_TOKEN,
        org=INFLUXDB_ORG,
    )


async def get_db_influxdb():
    client = get_influxdb_client()
    try:
        yield client
    finally:
        client.close()
