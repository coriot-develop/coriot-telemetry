import logging

import aiohttp
from influxdb_client import Point

from app.config import Settings


logger = logging.getLogger(__name__)


class InfluxWriter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.write_url = (
            f"{settings.influxdb_url}/api/v2/write"
            f"?org={settings.influxdb_org}&bucket={settings.influxdb_bucket}&precision=ns"
        )
        self.session = aiohttp.ClientSession(
            headers={
                "Authorization": f"Token {settings.influxdb_token}",
                "Content-Type": "text/plain; charset=utf-8",
            }
        )

    async def write_points(self, points: list[Point]) -> None:
        if not points:
            return

        payload = "\n".join(point.to_line_protocol() for point in points)

        try:
            async with self.session.post(self.write_url, data=payload) as response:
                response_text = await response.text()
                if response.status >= 400:
                    raise RuntimeError(
                        f"InfluxDB write failed with status {response.status}: {response_text}"
                    )
            logger.info("Persisted %s point(s) to InfluxDB", len(points))
        except Exception as exc:
            logger.exception("Failed writing %s point(s) to InfluxDB: %s", len(points), exc)
            raise

    async def close(self) -> None:
        await self.session.close()
