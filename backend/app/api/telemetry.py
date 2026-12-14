from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_authenticated_device, get_current_user
from app.models.asset import EdgeDevice, Machine, Sensor
from app.models.telemetry import SensorReading
from app.models.user import User
from app.schemas.telemetry import (
    SensorReadingResponse,
    TelemetryIngestRequest,
    TelemetryIngestResponse,
    TelemetrySeriesResponse,
)
from app.services.ingestion import process_telemetry_batch

router = APIRouter(tags=["Telemetry"])

RANGE_DELTAS = {
    "1h": timedelta(hours=1),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
}


@router.post(
    "/telemetry/ingest",
    response_model=TelemetryIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_telemetry(
    payload: TelemetryIngestRequest,
    edge_device: EdgeDevice = Depends(get_authenticated_device),
    db: AsyncSession = Depends(get_db),
):
    readings, threshold_alert, fast_track, next_ai_run_at = await process_telemetry_batch(
        db, edge_device, payload
    )
    return TelemetryIngestResponse(
        machine_id=edge_device.machine_id,
        ingested_count=len(readings),
        threshold_alert_id=threshold_alert.id if threshold_alert else None,
        ai_fast_track_triggered=fast_track,
        next_ai_run_at=next_ai_run_at,
    )


@router.get("/machines/{machine_id}/telemetry", response_model=TelemetrySeriesResponse)
async def get_machine_telemetry(
    machine_id: int,
    range_window: Literal["1h", "24h", "7d"] = Query(default="24h", alias="range"),
    sensor_id: int | None = Query(default=None),
    sensor_type: str | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Machine, machine_id):
        raise HTTPException(status_code=404, detail="Machine not found")

    cutoff = datetime.now(timezone.utc) - RANGE_DELTAS[range_window]
    stmt = (
        select(SensorReading)
        .where(
            SensorReading.machine_id == machine_id,
            SensorReading.recorded_at >= cutoff,
        )
        .order_by(SensorReading.recorded_at.asc(), SensorReading.id.asc())
        .limit(limit)
    )
    if sensor_id is not None:
        stmt = stmt.where(SensorReading.sensor_id == sensor_id)
    if sensor_type is not None:
        sensor_ids_res = await db.execute(
            select(Sensor.id).where(
                Sensor.machine_id == machine_id,
                Sensor.sensor_type == sensor_type,
            )
        )
        matching_ids = list(sensor_ids_res.scalars().all())
        if not matching_ids:
            return TelemetrySeriesResponse(
                machine_id=machine_id,
                range=range_window,
                latest_by_sensor={},
                readings=[],
            )
        stmt = stmt.where(SensorReading.sensor_id.in_(matching_ids))

    readings = list((await db.execute(stmt)).scalars().all())

    latest_by_sensor: dict[str, SensorReadingResponse] = {}
    for r in readings:
        latest_by_sensor[r.metric_name] = SensorReadingResponse.model_validate(r)

    return TelemetrySeriesResponse(
        machine_id=machine_id,
        range=range_window,
        latest_by_sensor=latest_by_sensor,
        readings=[SensorReadingResponse.model_validate(r) for r in readings],
    )
