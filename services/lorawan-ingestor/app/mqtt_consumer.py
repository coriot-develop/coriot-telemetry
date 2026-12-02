import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from asyncio_mqtt import Client, MqttError

from app.config import Settings
from app.topic_parser import parse_uplink_topic


logger = logging.getLogger(__name__)


MessageHandler = Callable[[dict], Awaitable[None]]


class MqttConsumer:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def consume(self, handler: MessageHandler) -> None:
        while True:
            try:
                logger.info(
                    "Connecting to MQTT broker %s:%s",
                    self.settings.mqtt_host,
                    self.settings.mqtt_port,
                )
                async with Client(
                    hostname=self.settings.mqtt_host,
                    port=self.settings.mqtt_port,
                    username=self.settings.mqtt_username,
                    password=self.settings.mqtt_password,
                    client_id=self.settings.mqtt_client_id,
                ) as client:
                    async with client.messages() as messages:
                        await client.subscribe(self.settings.mqtt_topic)
                        logger.info("Subscribed to MQTT topic %s", self.settings.mqtt_topic)
                        async for message in messages:
                            await self._handle_message(message.topic, message.payload, handler)
            except MqttError as exc:
                logger.exception("MQTT connection error: %s", exc)
                await asyncio.sleep(5)
            except Exception as exc:
                logger.exception("Unexpected consumer error: %s", exc)
                await asyncio.sleep(5)

    async def _handle_message(
        self,
        topic: str,
        payload: bytes,
        handler: MessageHandler,
    ) -> None:
        try:
            topic_str = str(topic)
            data = json.loads(payload.decode("utf-8"))
            topic_info = parse_uplink_topic(topic_str)
            if topic_info is None:
                return
            data["_topic"] = topic_str
            data["_topic_info"] = topic_info
            logger.info("Received MQTT message on topic %s", topic_str)
            await handler(data)
        except json.JSONDecodeError:
            logger.error("Invalid JSON payload received from topic %s", topic)
        except Exception as exc:
            logger.exception("Failed processing MQTT message from %s: %s", topic, exc)
