from unittest.mock import AsyncMock, MagicMock

import pytest

from app.influx_writer import InfluxWriter
from app.transformers.chirpstack import build_points_from_uplink


class FakeResponse:
    def __init__(self, status: int, text_value: str = ""):
        self.status = status
        self._text_value = text_value

    async def text(self):
        return self._text_value


class FakePostContext:
    def __init__(self, response: FakeResponse):
        self.response = response

    async def __aenter__(self):
        return self.response

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.mark.asyncio
async def test_write_points_calls_influx_http_api(sample_uplink_payload, sample_settings):
    sample_uplink_payload["_topic_info"] = {
        "application_id": "app-1",
        "dev_eui": "0102030405060708",
    }
    points = build_points_from_uplink(sample_uplink_payload)

    writer = InfluxWriter(sample_settings)
    writer.session = MagicMock()
    writer.session.post.return_value = FakePostContext(FakeResponse(204))
    writer.session.close = AsyncMock()

    await writer.write_points(points)
    await writer.close()

    writer.session.post.assert_called_once()
    call_kwargs = writer.session.post.call_args.kwargs
    assert "bucket=bucket" in writer.write_url
    assert "org=org" in writer.write_url
    assert "sensor_uplink" in call_kwargs["data"]
    assert "gateway_rx" in call_kwargs["data"]
    assert "uplink_raw" in call_kwargs["data"]
    writer.session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_write_points_skips_empty_payload(sample_settings):
    writer = InfluxWriter(sample_settings)
    writer.session = MagicMock()
    writer.session.post.return_value = FakePostContext(FakeResponse(204))
    writer.session.close = AsyncMock()

    await writer.write_points([])

    writer.session.post.assert_not_called()


@pytest.mark.asyncio
async def test_write_points_raises_on_http_error(sample_settings):
    writer = InfluxWriter(sample_settings)
    writer.session = MagicMock()
    writer.session.post.return_value = FakePostContext(FakeResponse(500, "boom"))
    writer.session.close = AsyncMock()

    with pytest.raises(RuntimeError):
        await writer.write_points([MagicMock(to_line_protocol=lambda: "m v=1i")])
