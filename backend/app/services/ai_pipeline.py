import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.ai_prediction import AIAnalysisJob, AIPrediction
from app.models.asset import Machine, Sensor
from app.models.maintenance import Alert
from app.models.telemetry import SensorReading
from app.schemas.telemetry import AIPredictionPayload
from app.services.ai_client import ai_client, build_machine_window_payload
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)

# Track spawned background tasks so they are not garbage-collected prematurely
_active_ai_tasks: set[asyncio.Task] = set()


def _machine_status_from_risk(risk_level: str, anomaly_detected: bool) -> str:
    if risk_level == "critical":
        return "critical"
    if risk_level == "high" or anomaly_detected:
        return "warning"
    return "healthy"


async def create_alert_if_not_cooled_down(
    db: AsyncSession,
    machine_id: int,
    severity: str,
    source: str,
    title: str,
    message: str,
    prediction_id: int | None = None,
    triggered_sensor: str | None = None,
    triggered_value: float | None = None,
    ai_confidence: float | None = None,
) -> Alert | None:
    """Create an alert only if no open/acknowledged alert with same machine+severity+source exists in cooldown."""
    settings = get_settings()
    cooldown_cutoff = datetime.now(timezone.utc) - timedelta(
        seconds=settings.alert_cooldown_seconds
    )
    existing_stmt = select(Alert).where(
        Alert.machine_id == machine_id,
        Alert.severity == severity,
        Alert.source == source,
        Alert.status.in_(["open", "acknowledged"]),
        Alert.created_at >= cooldown_cutoff,
    )
    existing_alert = (await db.execute(existing_stmt)).scalar_one_or_none()
    if existing_alert is not None:
        return None

    alert = Alert(
        machine_id=machine_id,
        prediction_id=prediction_id,
        title=title,
        message=message,
        severity=severity,
        source=source,
        status="open",
        triggered_sensor=triggered_sensor,
        triggered_value=triggered_value,
        ai_confidence=ai_confidence,
    )
    db.add(alert)
    await db.flush()
    return alert


async def apply_prediction_and_alerts(
    db: AsyncSession,
    machine: Machine,
    prediction_payload: AIPredictionPayload,
    source: str,
) -> tuple[AIPrediction, Alert | None]:
    """Persist an AI prediction, update machine status/KPIs, and emit deduplicated AI alerts."""
    prediction = AIPrediction(
        machine_id=machine.id,
        source=source,
        anomaly_detected=prediction_payload.anomaly_detected,
        anomaly_score=prediction_payload.anomaly_score,
        health_score=prediction_payload.health_score,
        failure_risk=prediction_payload.failure_risk,
        risk_level=prediction_payload.risk_level,
        rul_hours=prediction_payload.rul_hours,
        summary=prediction_payload.summary,
        recommended_action=prediction_payload.recommended_action,
        raw_payload=prediction_payload.raw_payload,
    )
    db.add(prediction)
    await db.flush()

    machine.health_score = prediction_payload.health_score
    machine.failure_risk = prediction_payload.failure_risk
    machine.rul_hours = prediction_payload.rul_hours
    machine.status = _machine_status_from_risk(
        prediction_payload.risk_level, prediction_payload.anomaly_detected
    )

    created_alert: Alert | None = None
    should_alert = prediction_payload.anomaly_detected or prediction_payload.risk_level in (
        "high",
        "critical",
    )

    if should_alert:
        severity = (
            "critical" if prediction_payload.risk_level == "critical" else "warning"
        )
        sensor_label = (
            prediction_payload.triggered_sensor.capitalize()
            if prediction_payload.triggered_sensor
            else "Telemetry"
        )
        title = (
            f"AI Critical {sensor_label} Anomaly on {machine.name}"
            if severity == "critical"
            else f"AI {sensor_label} Warning on {machine.name}"
        )
        created_alert = await create_alert_if_not_cooled_down(
            db=db,
            machine_id=machine.id,
            severity=severity,
            source="ai",
            title=title,
            message=prediction_payload.summary,
            prediction_id=prediction.id,
            triggered_sensor=prediction_payload.triggered_sensor,
            triggered_value=prediction_payload.triggered_value,
            ai_confidence=round(prediction_payload.anomaly_score * 100.0, 1),
        )

    return prediction, created_alert


async def run_machine_ai_analysis(
    db: AsyncSession,
    machine_id: int,
    trigger: str = "manual",
    window_minutes: int | None = None,
    existing_job_id: int | None = None,
) -> tuple[AIAnalysisJob, AIPrediction | None, Alert | None]:
    """Execute a windowed AI analysis job for a single machine."""
    settings = get_settings()
    now = datetime.now(timezone.utc)

    machine = await db.get(Machine, machine_id)
    if not machine:
        raise ValueError(f"Machine {machine_id} not found")

    effective_minutes = window_minutes or machine.ai_interval_minutes or settings.default_ai_interval_minutes
    window_end = now
    window_start = now - timedelta(minutes=effective_minutes)

    job: AIAnalysisJob | None = None
    if existing_job_id is not None:
        job = await db.get(AIAnalysisJob, existing_job_id)

    if job is None:
        job = AIAnalysisJob(
            machine_id=machine.id,
            trigger=trigger,
            status="running",
            window_start=window_start,
            window_end=window_end,
            started_at=now,
        )
        db.add(job)
    else:
        job.status = "running"
        job.started_at = now

    await db.flush()

    try:
        sensors = list(
            (await db.execute(select(Sensor).where(Sensor.machine_id == machine.id))).scalars().all()
        )
        readings = list(
            (
                await db.execute(
                    select(SensorReading)
                    .where(
                        SensorReading.machine_id == machine.id,
                        SensorReading.recorded_at >= job.window_start,
                        SensorReading.recorded_at <= job.window_end,
                    )
                    .order_by(SensorReading.recorded_at.asc(), SensorReading.id.asc())
                )
            )
            .scalars()
            .all()
        )

        callback_url = f"{settings.backend_public_url.rstrip('/')}/api/v1/ai/predictions"
        window_payload = build_machine_window_payload(
            machine=machine,
            sensors=sensors,
            readings=readings,
            window_start=job.window_start,
            window_end=job.window_end,
            trigger=trigger,
            max_points=settings.ai_max_window_points,
            job_id=job.id,
            callback_url=callback_url,
        )
        prediction_payload, source = await ai_client.evaluate_window(window_payload)

        # External AI returned 202 Accepted and will call back /api/v1/ai/predictions with job_id
        if prediction_payload is None:
            job.status = "running"
            job.readings_count = len(readings)
            await db.commit()
            await db.refresh(job)
            return job, None, None

        prediction, created_alert = await apply_prediction_and_alerts(
            db=db,
            machine=machine,
            prediction_payload=prediction_payload,
            source=source,
        )

        completed_at = datetime.now(timezone.utc)
        machine.last_ai_run_at = completed_at
        if machine.ai_enabled:
            machine.next_ai_run_at = completed_at + timedelta(
                minutes=machine.ai_interval_minutes
            )

        job.status = "completed"
        job.readings_count = len(readings)
        job.prediction_id = prediction.id
        job.completed_at = completed_at

        await db.commit()
        await db.refresh(job)
        await db.refresh(prediction)
        if created_alert:
            await db.refresh(created_alert)

        await ws_manager.broadcast_machine_update(
            machine.id,
            {
                "event": "ai_prediction_update",
                "machine_id": machine.id,
                "machine_status": machine.status,
                "health_score": machine.health_score,
                "failure_risk": machine.failure_risk,
                "rul_hours": machine.rul_hours,
                "last_ai_run_at": machine.last_ai_run_at.isoformat() if machine.last_ai_run_at else None,
                "next_ai_run_at": machine.next_ai_run_at.isoformat() if machine.next_ai_run_at else None,
                "job_id": job.id,
                "trigger": job.trigger,
                "prediction": {
                    "id": prediction.id,
                    "anomaly_detected": prediction.anomaly_detected,
                    "anomaly_score": prediction.anomaly_score,
                    "risk_level": prediction.risk_level,
                    "summary": prediction.summary,
                },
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

        return job, prediction, created_alert

    except Exception as exc:
        logger.exception("AI analysis job failed for machine=%s", machine_id)
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(job)
        return job, None, None


async def _background_job_runner(
    machine_id: int,
    trigger: str,
    window_minutes: int | None,
    existing_job_id: int | None,
) -> None:
    async with AsyncSessionLocal() as db:
        await run_machine_ai_analysis(
            db=db,
            machine_id=machine_id,
            trigger=trigger,
            window_minutes=window_minutes,
            existing_job_id=existing_job_id,
        )


def spawn_background_ai_job(
    machine_id: int,
    trigger: str,
    window_minutes: int | None = None,
    existing_job_id: int | None = None,
) -> asyncio.Task:
    """Launch an async AI analysis job in the background and track its lifecycle."""
    task = asyncio.create_task(
        _background_job_runner(
            machine_id=machine_id,
            trigger=trigger,
            window_minutes=window_minutes,
            existing_job_id=existing_job_id,
        )
    )
    _active_ai_tasks.add(task)
    task.add_done_callback(_active_ai_tasks.discard)
    return task


async def wait_for_pending_ai_jobs() -> None:
    """Await any in-flight background AI tasks (useful on shutdown or test cleanup)."""
    if _active_ai_tasks:
        await asyncio.gather(*list(_active_ai_tasks), return_exceptions=True)
