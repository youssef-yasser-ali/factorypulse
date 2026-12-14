from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset import Factory, Machine, ProductionLine
from app.models.maintenance import Alert, WorkOrder
from app.models.user import User
from app.schemas.maintenance import DashboardOverviewResponse

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview", response_model=DashboardOverviewResponse)
async def get_dashboard_overview(
    factory_id: int | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    factories = list((await db.execute(select(Factory).order_by(Factory.id))).scalars().all())

    machine_stmt = select(Machine)
    if factory_id is not None:
        machine_stmt = machine_stmt.join(ProductionLine).where(
            ProductionLine.factory_id == factory_id
        )

    machines = list((await db.execute(machine_stmt)).scalars().all())
    machine_ids = [m.id for m in machines]

    total_machines = len(machines)
    active_machines = sum(1 for m in machines if m.status != "offline")
    avg_health = (
        round(sum(m.health_score for m in machines) / total_machines, 1)
        if total_machines > 0
        else 100.0
    )

    if machine_ids:
        crit_stmt = select(func.count(Alert.id)).where(
            Alert.machine_id.in_(machine_ids),
            Alert.severity == "critical",
            Alert.status.in_(["open", "acknowledged"]),
        )
        critical_alerts_count = (await db.execute(crit_stmt)).scalar_one()

        wo_stmt = select(func.count(WorkOrder.id)).where(
            WorkOrder.machine_id.in_(machine_ids),
            WorkOrder.status.in_(["open", "in_progress"]),
        )
        open_work_orders_count = (await db.execute(wo_stmt)).scalar_one()

        alerts_stmt = (
            select(Alert)
            .where(Alert.machine_id.in_(machine_ids))
            .order_by(Alert.created_at.desc())
            .limit(5)
        )
        recent_alerts = list((await db.execute(alerts_stmt)).scalars().all())
    else:
        critical_alerts_count = 0
        open_work_orders_count = 0
        recent_alerts = []

    # Sort watchlist: lowest health score / highest failure risk first
    watchlist_machines = sorted(
        machines, key=lambda m: (m.health_score, -m.failure_risk)
    )[:5]

    return DashboardOverviewResponse(
        factories=factories,
        total_machines=total_machines,
        active_machines=active_machines,
        avg_health_score=avg_health,
        critical_alerts_count=critical_alerts_count,
        open_work_orders_count=open_work_orders_count,
        watchlist_machines=watchlist_machines,
        recent_alerts=recent_alerts,
    )
