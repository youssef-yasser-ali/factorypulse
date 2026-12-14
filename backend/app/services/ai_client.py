import logging
import math
from datetime import datetime
from typing import Any

import httpx

from app.core.config import get_settings
from app.models.asset import Machine, Sensor
from app.models.telemetry import SensorReading
from app.schemas.telemetry import AIPredictionPayload

logger = logging.getLogger(__name__)

# Default thresholds used only when AI_MODE=mock and sensor thresholds are unset
DEFAULT_THRESHOLDS: dict[str, tuple[float, float]] = {
    "vibration": (6.5, 8.0),
    "temperature": (75.0, 85.0),
    "current": (18.0, 22.0),
    "pressure": (180.0, 210.0),
    "acoustic": (80.0, 92.0),
    "rpm": (2400.0, 2800.0),
}


def downsample_points(
    readings: list[SensorReading], max_points: int = 200
) -> list[dict[str, Any]]:
    """Return up to max_points evenly sampled readings, always preserving first and last."""
    if not readings:
        return []
    n = len(readings)
    if n <= max_points:
        selected = readings
    elif max_points <= 1:
        selected = [readings[-1]]
    else:
        indices = sorted(
            {
                0,
                n - 1,
                *(round(i * (n - 1) / (max_points - 1)) for i in range(max_points)),
            }
        )
        selected = [readings[idx] for idx in indices]

    return [
        {
            "value": round(r.value, 4),
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in selected
    ]


def build_machine_window_payload(
    machine: Machine,
    sensors: list[Sensor],
    readings: list[SensorReading],
    window_start: datetime,
    window_end: datetime,
    trigger: str,
    max_points: int = 200,
    job_id: int | None = None,
    callback_url: str | None = None,
) -> dict[str, Any]:
    """Package summary stats + downsampled time-series per sensor for the AI service."""
    by_sensor: dict[int, list[SensorReading]] = {s.id: [] for s in sensors}
    for r in readings:
        by_sensor.setdefault(r.sensor_id, []).append(r)

    sensor_entries: list[dict[str, Any]] = []
    for sensor in sensors:
        s_readings = sorted(by_sensor.get(sensor.id, []), key=lambda x: x.recorded_at)
        if not s_readings:
            continue
        vals = [r.value for r in s_readings]
        count = len(vals)
        mean_val = sum(vals) / count
        variance = sum((v - mean_val) ** 2 for v in vals) / count
        std_val = math.sqrt(variance)

        sensor_entries.append(
            {
                "sensor_id": sensor.id,
                "sensor_type": sensor.sensor_type,
                "name": sensor.name,
                "unit": sensor.unit,
                "warning_threshold": sensor.warning_threshold,
                "critical_threshold": sensor.critical_threshold,
                "stats": {
                    "count": count,
                    "min": round(min(vals), 4),
                    "max": round(max(vals), 4),
                    "mean": round(mean_val, 4),
                    "std": round(std_val, 4),
                    "latest": round(vals[-1], 4),
                },
                "points": downsample_points(s_readings, max_points=max_points),
            }
        )

    return {
        "job_id": job_id,
        "callback_url": callback_url,
        "machine_id": machine.id,
        "machine_name": machine.name,
        "machine_type": machine.machine_type,
        "trigger": trigger,
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "total_readings": len(readings),
        "sensors": sensor_entries,
    }


class AIInferenceClient:
    """Adapter communicating with the external AI team's predictive maintenance service.

    When AI_MODE='http', sends windowed summary stats + downsampled points to POST {AI_SERVICE_URL}/predict.
    Supports both 200 OK (sync result) and 202 Accepted (async callback via callback_url).
    When AI_MODE='mock', produces deterministic contract-compliant predictions for dev/demo.
    """

    async def evaluate_window(
        self, window_payload: dict[str, Any]
    ) -> tuple[AIPredictionPayload | None, str]:
        """Return (AIPredictionPayload | None, source_label). None means 202 Accepted async callback."""
        settings = get_settings()

        if settings.ai_mode == "http":
            try:
                payload = await self._call_external_service(window_payload)
                if payload is None:
                    return None, "external_http_async"
                return payload, "external_http"
            except Exception as exc:
                logger.warning(
                    "External AI service call failed (%s); falling back to mock window evaluation",
                    exc,
                )

        return self._mock_evaluate_window(window_payload), "mock"

    async def _call_external_service(
        self, window_payload: dict[str, Any]
    ) -> AIPredictionPayload | None:
        settings = get_settings()
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.post(
                f"{settings.ai_service_url.rstrip('/')}/predict",
                json=window_payload,
                headers={"X-AI-Service-Key": settings.ai_service_key},
            )
            if response.status_code == 202:
                return None
            response.raise_for_status()
            data = response.json()

        data.setdefault("raw_payload", data.copy())
        return AIPredictionPayload.model_validate(data)

    def _mock_evaluate_window(self, window_payload: dict[str, Any]) -> AIPredictionPayload:
        machine_name = window_payload.get("machine_name", "Machine")
        sensors = window_payload.get("sensors", [])
        total_readings = window_payload.get("total_readings", 0)
        trigger = window_payload.get("trigger", "scheduled")

        max_ratio = 0.0
        worst_sensor: dict[str, Any] | None = None
        worst_value: float | None = None
        severity_hit = "low"

        for sensor in sensors:
            stats = sensor.get("stats", {})
            peak_val = float(stats.get("max", stats.get("latest", 0.0)))
            latest_val = float(stats.get("latest", peak_val))
            sensor_type = sensor.get("sensor_type", "unknown")

            default_warn, default_crit = DEFAULT_THRESHOLDS.get(sensor_type, (80.0, 95.0))
            warn = sensor.get("warning_threshold")
            crit = sensor.get("critical_threshold")
            warn_val = float(warn) if warn is not None else default_warn
            crit_val = float(crit) if crit is not None else default_crit

            # Evaluate both peak and latest across the window
            eval_val = max(peak_val, latest_val)
            ratio = eval_val / crit_val if crit_val > 0 else 0.0

            if eval_val >= crit_val:
                severity_hit = "critical"
            elif eval_val >= warn_val and severity_hit != "critical":
                severity_hit = "high"
            elif eval_val >= warn_val * 0.85 and severity_hit == "low":
                severity_hit = "medium"

            if ratio >= max_ratio:
                max_ratio = ratio
                worst_sensor = sensor
                worst_value = latest_val

        if not sensors:
            return AIPredictionPayload(
                anomaly_detected=False,
                anomaly_score=0.0,
                health_score=100.0,
                failure_risk=0.0,
                risk_level="low",
                rul_hours=None,
                summary=f"No readings recorded in window for {machine_name}.",
                recommended_action=None,
                triggered_sensor=None,
                triggered_value=None,
                raw_payload={"mode": "mock", "trigger": trigger, "total_readings": 0},
            )

        s_type = worst_sensor["sensor_type"] if worst_sensor else "telemetry"
        s_unit = worst_sensor["unit"] if worst_sensor else ""

        if severity_hit == "critical":
            anomaly_score = round(min(0.99, 0.84 + (max_ratio - 1.0) * 0.35), 3)
            failure_risk = round(min(98.0, 80.0 + (max_ratio - 1.0) * 35.0), 1)
            health_score = round(max(12.0, 100.0 - failure_risk + 5.0), 1)
            rul_hours = round(max(4.0, 18.0 - (max_ratio - 1.0) * 20.0), 1)
            anomaly_detected = True
            risk_level = "critical"
            summary = (
                f"Window analysis ({total_readings} readings) detected critical {s_type} "
                f"on {machine_name} (latest {worst_value} {s_unit}). High failure risk."
            )
            action = "Schedule immediate inspection and create a high-priority work order."
        elif severity_hit == "high":
            anomaly_score = round(min(0.84, 0.62 + max_ratio * 0.15), 3)
            failure_risk = round(min(72.0, 42.0 + max_ratio * 20.0), 1)
            health_score = round(max(45.0, 100.0 - failure_risk * 0.7), 1)
            rul_hours = round(max(24.0, 72.0 - max_ratio * 30.0), 1)
            anomaly_detected = True
            risk_level = "high"
            summary = (
                f"Window analysis ({total_readings} readings) flagged elevated {s_type} "
                f"on {machine_name} ({worst_value} {s_unit}) above warning bound."
            )
            action = "Inspect machine within next scheduled maintenance window."
        elif severity_hit == "medium":
            anomaly_score = 0.28
            failure_risk = 18.0
            health_score = 86.0
            rul_hours = None
            anomaly_detected = False
            risk_level = "medium"
            summary = f"{machine_name} window ({total_readings} readings) slightly above baseline."
            action = "Continue monitoring telemetry trend."
        else:
            anomaly_score = 0.08
            failure_risk = 4.5
            health_score = 96.5
            rul_hours = None
            anomaly_detected = False
            risk_level = "low"
            summary = f"{machine_name} operated within nominal bounds across {total_readings} readings."
            action = None

        return AIPredictionPayload(
            anomaly_detected=anomaly_detected,
            anomaly_score=anomaly_score,
            health_score=health_score,
            failure_risk=failure_risk,
            risk_level=risk_level,
            rul_hours=rul_hours,
            summary=summary,
            recommended_action=action,
            triggered_sensor=worst_sensor["sensor_type"] if worst_sensor else None,
            triggered_value=worst_value,
            raw_payload={
                "mode": "mock",
                "trigger": trigger,
                "total_readings": total_readings,
                "max_ratio": round(max_ratio, 3),
                "evaluated_sensors": len(sensors),
            },
        )


ai_client = AIInferenceClient()
