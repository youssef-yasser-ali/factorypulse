from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset import Machine
from app.models.maintenance import WorkOrder
from app.models.user import User
from app.schemas.maintenance import WorkOrderCreate, WorkOrderResponse, WorkOrderUpdate

router = APIRouter(prefix="/work-orders", tags=["Work Orders"])


@router.get("", response_model=list[WorkOrderResponse])
async def list_work_orders(
    wo_status: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    machine_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(WorkOrder).order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc()).limit(limit)
    if wo_status is not None:
        stmt = stmt.where(WorkOrder.status == wo_status)
    if priority is not None:
        stmt = stmt.where(WorkOrder.priority == priority)
    if machine_id is not None:
        stmt = stmt.where(WorkOrder.machine_id == machine_id)
    return list((await db.execute(stmt)).scalars().all())


@router.post("", response_model=WorkOrderResponse, status_code=status.HTTP_201_CREATED)
async def create_work_order(
    payload: WorkOrderCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Machine, payload.machine_id):
        raise HTTPException(status_code=404, detail="Machine not found")

    max_id = (await db.execute(select(func.coalesce(func.max(WorkOrder.id), 0)))).scalar_one()
    code = f"WO-{1001 + max_id}"

    wo = WorkOrder(
        code=code,
        machine_id=payload.machine_id,
        alert_id=payload.alert_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        status="open",
        assigned_to=current_user.id,
        due_date=payload.due_date,
    )
    db.add(wo)
    await db.commit()
    await db.refresh(wo)
    return wo


@router.get("/{work_order_id}", response_model=WorkOrderResponse)
async def get_work_order(
    work_order_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wo = await db.get(WorkOrder, work_order_id)
    if not wo:
        raise HTTPException(status_code=404, detail="Work order not found")
    return wo


@router.patch("/{work_order_id}", response_model=WorkOrderResponse)
async def update_work_order(
    work_order_id: int,
    payload: WorkOrderUpdate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wo = await db.get(WorkOrder, work_order_id)
    if not wo:
        raise HTTPException(status_code=404, detail="Work order not found")

    updates = payload.model_dump(exclude_unset=True)
    for key, val in updates.items():
        setattr(wo, key, val)

    if updates.get("status") == "completed" and wo.completed_at is None:
        wo.completed_at = datetime.now(timezone.utc)
    elif updates.get("status") in ("open", "in_progress"):
        wo.completed_at = None

    await db.commit()
    await db.refresh(wo)
    return wo
