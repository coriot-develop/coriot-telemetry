from unittest.mock import AsyncMock

import pytest

from app.mqtt_consumer import MqttConsumer


@pytest.mark.asyncio
async def test_handle_message_parses_valid_json(sample_settings):
    consumer = MqttConsumer(sample_settings)
    handler = AsyncMock()

    payload = b'{"deviceInfo":{"devEui":"0102030405060708"},"object":{"temperature":22.1}}'

    await consumer._handle_message(
        "application/app-1/device/0102030405060708/event/up",
        payload,
        handler,
    )

    handler.assert_awaited_once()
    parsed_payload = handler.await_args.args[0]
    assert parsed_payload["deviceInfo"]["devEui"] == "0102030405060708"
    assert parsed_payload["object"]["temperature"] == 22.1
    assert parsed_payload["_topic"] == "application/app-1/device/0102030405060708/event/up"
    assert parsed_payload["_topic_info"] == {
        "application_id": "app-1",
        "dev_eui": "0102030405060708",
    }


@pytest.mark.asyncio
async def test_handle_message_skips_invalid_json(sample_settings):
    consumer = MqttConsumer(sample_settings)
    handler = AsyncMock()

    await consumer._handle_message("application/test", b"{invalid", handler)

    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_message_skips_unexpected_topic(sample_settings):
    consumer = MqttConsumer(sample_settings)
    handler = AsyncMock()

    await consumer._handle_message(
        "application/app-1/device/0102030405060708/event/join",
        b'{"ok": true}',
        handler,
    )

    handler.assert_not_awaited()
