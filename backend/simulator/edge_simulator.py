import argparse
import asyncio
import json
import random
from datetime import datetime, timezone

import httpx


def _generate_readings(step: int, fault: str) -> list[dict]:
    vibration = 2.8 + random.uniform(-0.25, 0.25)
    temperature = 62.0 + random.uniform(-0.8, 0.8)
    current = 13.8 + random.uniform(-0.4, 0.4)
    rpm = 1440.0 + random.uniform(-8.0, 8.0)

    ramp = min(1.0, step / 6.0)
    if fault == "bearing_wear":
        vibration += 5.8 * ramp
        temperature += 21.0 * ramp
        current += 5.4 * ramp
    elif fault == "overheat":
        temperature += 26.0 * ramp
        vibration += 1.8 * ramp
    elif fault == "current_spike":
        current += 10.5 * ramp
        vibration += 2.2 * ramp

    return [
        {"sensor_type": "vibration", "value": round(vibration, 2), "unit": "mm/s"},
        {"sensor_type": "temperature", "value": round(temperature, 2), "unit": "°C"},
        {"sensor_type": "current", "value": round(current, 2), "unit": "A"},
        {"sensor_type": "rpm", "value": round(rpm, 1), "unit": "RPM"},
    ]


async def run_http(url: str, api_key: str, interval: float, fault: str, count: int) -> None:
    endpoint = f"{url.rstrip('/')}/api/v1/telemetry/ingest"
    step = 0
    async with httpx.AsyncClient(timeout=10.0) as client:
        while count == 0 or step < count:
            step += 1
            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "readings": _generate_readings(step, fault),
            }
            resp = await client.post(
                endpoint,
                json=payload,
                headers={"X-Device-API-Key": api_key},
            )
            print(f"[HTTP #{step}] status={resp.status_code} body={resp.text}")
            await asyncio.sleep(interval)


async def run_mqtt(
    host: str, port: int, topic: str, api_key: str, interval: float, fault: str, count: int
) -> None:
    import aiomqtt

    step = 0
    async with aiomqtt.Client(hostname=host, port=port) as client:
        while count == 0 or step < count:
            step += 1
            payload = {
                "api_key": api_key,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "readings": _generate_readings(step, fault),
            }
            await client.publish(topic, json.dumps(payload))
            print(f"[MQTT #{step}] published to {topic}: {payload['readings']}")
            await asyncio.sleep(interval)


def main() -> None:
    parser = argparse.ArgumentParser(description="FactoryPulse IoT Edge Device Simulator")
    parser.add_argument("--mode", choices=["http", "mqtt"], default="http")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--api-key", default="fp_dev_demo_cnc04_esp32_key_001")
    parser.add_argument("--mqtt-host", default="localhost")
    parser.add_argument("--mqtt-port", type=int, default=1883)
    parser.add_argument("--topic", default="factory/1/machine/1/telemetry")
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument(
        "--fault",
        choices=["none", "bearing_wear", "overheat", "current_spike"],
        default="none",
    )
    parser.add_argument("--count", type=int, default=0, help="0 = run continuously")
    args = parser.parse_args()

    if args.mode == "http":
        asyncio.run(run_http(args.url, args.api_key, args.interval, args.fault, args.count))
    else:
        asyncio.run(
            run_mqtt(
                args.mqtt_host,
                args.mqtt_port,
                args.topic,
                args.api_key,
                args.interval,
                args.fault,
                args.count,
            )
        )


if __name__ == "__main__":
    main()
