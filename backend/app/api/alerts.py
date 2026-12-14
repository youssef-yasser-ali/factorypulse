from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.maintenance import Alert, WorkOrder
from app.models.user import User
from app.schemas.maintenance import (
    AlertResponse,
    EscalateAlertRequest,
    WorkOrderResponse,
)

router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.get("", response_model=list[AlertResponse])
async def list_alerts(
    severity: str | None = Query(default=None),
    source: str | None = Query(default=None),
    alert_status: str | None = Query(default=None, alias="status"),
    machine_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Alert).order_by(Alert.created_at.desc(), Alert.id.desc()).limit(limit)
    if severity is not None:
        stmt = stmt.where(Alert.severity == severity)
    if source is not None:
        stmt = stmt.where(Alert.source == source)
    if alert_status is not None:
        stmt = stmt.where(Alert.status == alert_status)
    if machine_id is not None:
        stmt = stmt.where(Alert.machine_id == machine_id)
    return list((await db.execute(stmt)).scalars().all())


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(
    alert_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.post("/{alert_id}/acknowledge", response_model=AlertResponse)
async def acknowledge_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.status == "resolved":
        raise HTTPException(status_code=400, detail="Alert is already resolved")

    alert.status = "acknowledged"
    alert.acknowledged_by = current_user.id
    alert.acknowledged_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(alert)
    return alert


@router.post("/{alert_id}/resolve", response_model=AlertResponse)
async def resolve_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")

    now = datetime.now(timezone.utc)
    alert.status = "resolved"
    if not alert.acknowledged_by:
        alert.acknowledged_by = current_user.id
        alert.acknowledged_at = now
    alert.resolved_at = now
    await db.commit()
    await db.refresh(alert)
    return alert


@router.post(
    "/{alert_id}/escalate",
    response_model=WorkOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
async def escalate_alert_to_work_order(
    alert_id: int,
    payload: EscalateAlertRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")

    now = datetime.now(timezone.utc)
    if alert.status == "open":
        alert.status = "acknowledged"
        alert.acknowledged_by = current_user.id
        alert.acknowledged_at = now

    max_id = (await db.execute(select(func.coalesce(func.max(WorkOrder.id), 0)))).scalar_one()
    code = f"WO-{1001 + max_id}"

    default_priority = "critical" if alert.severity == "critical" else "high"
    wo = WorkOrder(
        code=code,
        machine_id=alert.machine_id,
        alert_id=alert.id,
        title=(payload.title if payload and payload.title else f"Investigate: {alert.title}"),
        description=(payload.description if payload and payload.description else alert.message),
        priority=(payload.priority if payload and payload.priority else default_priority),
        status="open",
        assigned_to=current_user.id,
        due_date=payload.due_date if payload else None,
    )
    db.add(wo)
    await db.commit()
    await db.refresh(wo)
    return wo
