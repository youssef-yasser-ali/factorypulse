import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.asset import Machine
from app.models.telemetry import SensorReading
from app.services.ai_pipeline import run_machine_ai_analysis

logger = logging.getLogger(__name__)


async def run_due_scheduled_jobs(db: AsyncSession) -> list[int]:
    """Find all machines whose next_ai_run_at <= now and run windowed AI analysis if data exists."""
    now = datetime.now(timezone.utc)
    due_machines = list(
        (
            await db.execute(
                select(Machine).where(
                    Machine.ai_enabled.is_(True),
                    Machine.next_ai_run_at.is_not(None),
                    Machine.next_ai_run_at <= now,
                )
            )
        )
        .scalars()
        .all()
    )

    analyzed_machine_ids: list[int] = []
    for machine in due_machines:
        window_start = machine.last_ai_run_at or (
            now - timedelta(minutes=machine.ai_interval_minutes)
        )
        readings_count = (
            await db.execute(
                select(func.count(SensorReading.id)).where(
                    SensorReading.machine_id == machine.id,
                    SensorReading.recorded_at >= window_start,
                )
            )
        ).scalar_one()

        if readings_count > 0:
            await run_machine_ai_analysis(
                db=db,
                machine_id=machine.id,
                trigger="scheduled",
                window_minutes=machine.ai_interval_minutes,
            )
            analyzed_machine_ids.append(machine.id)
        else:
            # No new readings in window; advance schedule so we don't spin on idle machines
            machine.next_ai_run_at = now + timedelta(minutes=machine.ai_interval_minutes)
            await db.commit()

    return analyzed_machine_ids


async def run_ai_scheduler() -> None:
    """Periodic background loop polling for due per-machine AI analyses."""
    settings = get_settings()
    poll_seconds = max(5, settings.ai_scheduler_poll_seconds)

    while True:
        try:
            async with AsyncSessionLocal() as db:
                analyzed = await run_due_scheduled_jobs(db)
                if analyzed:
                    logger.info("Scheduled AI analysis completed for machines=%s", analyzed)
        except asyncio.CancelledError:
            logger.info("AI scheduler stopped")
            raise
        except Exception as exc:
            logger.warning("AI scheduler cycle error: %s", exc)

        await asyncio.sleep(poll_seconds)
