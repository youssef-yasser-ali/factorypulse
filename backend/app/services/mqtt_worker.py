import asyncio
import json
import logging

import aiomqtt
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_api_key
from app.models.asset import EdgeDevice
from app.schemas.telemetry import TelemetryIngestRequest
from app.services.ingestion import process_telemetry_batch

logger = logging.getLogger(__name__)


async def run_mqtt_listener() -> None:
    """Subscribe to MQTT telemetry topics and route messages through the ingestion service."""
    settings = get_settings()
    reconnect_interval = 5

    while True:
        try:
            logger.info(
                "Connecting to MQTT broker %s:%s topic=%s",
                settings.mqtt_broker_host,
                settings.mqtt_broker_port,
                settings.mqtt_topic_filter,
            )
            async with aiomqtt.Client(
                hostname=settings.mqtt_broker_host,
                port=settings.mqtt_broker_port,
            ) as client:
                await client.subscribe(settings.mqtt_topic_filter)
                async for message in client.messages:
                    await _handle_mqtt_message(
                        topic=str(message.topic),
                        raw_payload=message.payload,
                    )
        except asyncio.CancelledError:
            logger.info("MQTT listener stopped")
            raise
        except Exception as exc:
            logger.warning(
                "MQTT listener error (%s). Reconnecting in %ss...",
                exc,
                reconnect_interval,
            )
            await asyncio.sleep(reconnect_interval)


async def _handle_mqtt_message(topic: str, raw_payload: bytes | bytearray | str) -> None:
    try:
        text = raw_payload.decode("utf-8") if isinstance(raw_payload, (bytes, bytearray)) else str(raw_payload)
        data = json.loads(text)
    except Exception as exc:
        logger.warning("Invalid JSON on MQTT topic %s: %s", topic, exc)
        return

    api_key = data.get("api_key")
    async with AsyncSessionLocal() as db:
        device: EdgeDevice | None = None
        if api_key:
            key_hash = hash_api_key(str(api_key).strip())
            res = await db.execute(
                select(EdgeDevice).where(EdgeDevice.api_key_hash == key_hash)
            )
            device = res.scalar_one_or_none()
        else:
            res = await db.execute(
                select(EdgeDevice).where(EdgeDevice.mqtt_topic == topic)
            )
            device = res.scalar_one_or_none()

        if not device:
            logger.warning("Unauthorized or unknown MQTT device on topic=%s", topic)
            return

        try:
            ingest_req = TelemetryIngestRequest.model_validate(data)
            await process_telemetry_batch(db, device, ingest_req)
        except Exception as exc:
            logger.warning("Failed processing MQTT telemetry on topic=%s: %s", topic, exc)
