from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.ai_prediction import AIAnalysisJob
from app.models.asset import EdgeDevice, Machine, Sensor
from app.models.maintenance import Alert
from app.models.telemetry import SensorReading
from app.schemas.telemetry import TelemetryIngestRequest
from app.services.ai_pipeline import (
    create_alert_if_not_cooled_down,
    spawn_background_ai_job,
)
from app.services.ws_manager import ws_manager


async def process_telemetry_batch(
    db: AsyncSession,
    edge_device: EdgeDevice,
    payload: TelemetryIngestRequest,
) -> tuple[list[SensorReading], Alert | None, bool, datetime | None]:
    """Fast decoupled ingestion: store readings, run instant threshold guardrails, and broadcast live WS."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    default_ts = payload.timestamp or now

    machine = await db.get(Machine, edge_device.machine_id)
    if not machine:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated machine not found",
        )

    sensors_result = await db.execute(
        select(Sensor).where(Sensor.machine_id == machine.id)
    )
    sensors = list(sensors_result.scalars().all())
    by_id = {s.id: s for s in sensors}
    by_type = {s.sensor_type.lower(): s for s in sensors}

    stored_readings: list[SensorReading] = []
    breached_severity: str | None = None
    worst_sensor: Sensor | None = None
    worst_value: float | None = None

    for item in payload.readings:
        sensor: Sensor | None = None
        if item.sensor_id is not None:
            sensor = by_id.get(item.sensor_id)
        elif item.sensor_type is not None:
            sensor = by_type.get(item.sensor_type.lower())
        elif item.metric_name is not None:
            sensor = by_type.get(item.metric_name.lower())

        if not sensor:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Sensor not registered on machine {machine.id}: "
                    f"sensor_id={item.sensor_id}, sensor_type={item.sensor_type}"
                ),
            )

        reading = SensorReading(
            machine_id=machine.id,
            sensor_id=sensor.id,
            edge_device_id=edge_device.id,
            metric_name=item.metric_name or sensor.sensor_type,
            value=item.value,
            unit=item.unit or sensor.unit,
            recorded_at=item.recorded_at or default_ts,
        )
        db.add(reading)
        stored_readings.append(reading)

        # Tier 1: Fast local threshold guardrail
        if sensor.critical_threshold is not None and item.value >= sensor.critical_threshold:
            breached_severity = "critical"
            worst_sensor = sensor
            worst_value = item.value
        elif (
            sensor.warning_threshold is not None
            and item.value >= sensor.warning_threshold
            and breached_severity != "critical"
        ):
            breached_severity = "warning"
            worst_sensor = sensor
            worst_value = item.value

    edge_device.status = "online"
    edge_device.last_heartbeat_at = now
    machine.last_seen_at = now

    created_alert: Alert | None = None
    ai_fast_track_triggered = False

    if breached_severity == "critical" and worst_sensor is not None:
        machine.status = "critical"
        created_alert = await create_alert_if_not_cooled_down(
            db=db,
            machine_id=machine.id,
            severity="critical",
            source="threshold",
            title=f"Critical {worst_sensor.sensor_type.capitalize()} Breach on {machine.name}",
            message=(
                f"{worst_sensor.name} reached {worst_value} {worst_sensor.unit}, "
                f"exceeding critical threshold ({worst_sensor.critical_threshold} {worst_sensor.unit})."
            ),
            triggered_sensor=worst_sensor.sensor_type,
            triggered_value=worst_value,
            ai_confidence=None,
        )

        # Optional fast-track async AI window analysis on critical breach
        if machine.ai_enabled and machine.ai_fast_track_on_critical:
            ft_cutoff = now - timedelta(seconds=settings.ai_fast_track_cooldown_seconds)
            recent_job = (
                await db.execute(
                    select(AIAnalysisJob).where(
                        AIAnalysisJob.machine_id == machine.id,
                        AIAnalysisJob.created_at >= ft_cutoff,
                    )
                )
            ).scalar_one_or_none()
            if recent_job is None:
                ai_fast_track_triggered = True

    elif breached_severity == "warning" and worst_sensor is not None:
        if machine.status == "healthy":
            machine.status = "warning"
        created_alert = await create_alert_if_not_cooled_down(
            db=db,
            machine_id=machine.id,
            severity="warning",
            source="threshold",
            title=f"{worst_sensor.sensor_type.capitalize()} Warning on {machine.name}",
            message=(
                f"{worst_sensor.name} reached {worst_value} {worst_sensor.unit}, "
                f"exceeding warning threshold ({worst_sensor.warning_threshold} {worst_sensor.unit})."
            ),
            triggered_sensor=worst_sensor.sensor_type,
            triggered_value=worst_value,
            ai_confidence=None,
        )

    await db.commit()
    if created_alert:
        await db.refresh(created_alert)

    if ai_fast_track_triggered:
        spawn_background_ai_job(
            machine_id=machine.id,
            trigger="threshold_fast_track",
            window_minutes=machine.ai_interval_minutes,
        )

    # Broadcast raw live telemetry immediately over WebSocket
    await ws_manager.broadcast_machine_update(
        machine.id,
        {
            "event": "telemetry_update",
            "machine_id": machine.id,
            "machine_status": machine.status,
            "health_score": machine.health_score,
            "failure_risk": machine.failure_risk,
            "rul_hours": machine.rul_hours,
            "readings": [
                {
                    "sensor_id": r.sensor_id,
                    "metric_name": r.metric_name,
                    "value": r.value,
                    "unit": r.unit,
                    "recorded_at": r.recorded_at.isoformat(),
                }
                for r in stored_readings
            ],
        },
    )

    if created_alert:
        await ws_manager.broadcast_alert(
            {
                "event": "alert_created",
                "alert": {
                    "id": created_alert.id,
                    "machine_id": created_alert.machine_id,
                    "title": created_alert.title,
                    "severity": created_alert.severity,
                    "source": created_alert.source,
                    "status": created_alert.status,
                    "ai_confidence": created_alert.ai_confidence,
                    "created_at": created_alert.created_at.isoformat(),
                },
            }
        )

    return stored_readings, created_alert, ai_fast_track_triggered, machine.next_ai_run_at
