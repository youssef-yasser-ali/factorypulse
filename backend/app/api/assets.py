from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import generate_device_api_key
from app.models.ai_prediction import AIPrediction
from app.models.asset import EdgeDevice, Factory, Machine, ProductionLine, Sensor
from app.models.maintenance import Alert
from app.models.telemetry import SensorReading
from app.models.user import User
from app.schemas.asset import (
    EdgeDeviceCreate,
    EdgeDeviceProvisionResponse,
    EdgeDeviceResponse,
    FactoryCreate,
    FactoryResponse,
    FactoryUpdate,
    MachineCreate,
    MachineSummaryResponse,
    MachineUpdate,
    ProductionLineCreate,
    ProductionLineResponse,
    ProductionLineUpdate,
    SensorCreate,
    SensorResponse,
    SensorUpdate,
)
from app.schemas.maintenance import MachineDetailResponse

router = APIRouter(tags=["Assets & IoT"])


# --- Factories ---
@router.get("/factories", response_model=list[FactoryResponse])
async def list_factories(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Factory).order_by(Factory.id))
    return list(res.scalars().all())


@router.post("/factories", response_model=FactoryResponse, status_code=status.HTTP_201_CREATED)
async def create_factory(
    payload: FactoryCreate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    factory = Factory(**payload.model_dump())
    db.add(factory)
    await db.commit()
    await db.refresh(factory)
    return factory


@router.get("/factories/{factory_id}", response_model=FactoryResponse)
async def get_factory(
    factory_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    factory = await db.get(Factory, factory_id)
    if not factory:
        raise HTTPException(status_code=404, detail="Factory not found")
    return factory


@router.patch("/factories/{factory_id}", response_model=FactoryResponse)
async def update_factory(
    factory_id: int,
    payload: FactoryUpdate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    factory = await db.get(Factory, factory_id)
    if not factory:
        raise HTTPException(status_code=404, detail="Factory not found")
    for key, val in payload.model_dump(exclude_unset=True).items():
        setattr(factory, key, val)
    await db.commit()
    await db.refresh(factory)
    return factory


@router.delete("/factories/{factory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_factory(
    factory_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    factory = await db.get(Factory, factory_id)
    if not factory:
        raise HTTPException(status_code=404, detail="Factory not found")
    await db.delete(factory)
    await db.commit()


# --- Production Lines ---
@router.get("/production-lines", response_model=list[ProductionLineResponse])
async def list_production_lines(
    factory_id: int | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ProductionLine).order_by(ProductionLine.id)
    if factory_id is not None:
        stmt = stmt.where(ProductionLine.factory_id == factory_id)
    return list((await db.execute(stmt)).scalars().all())


@router.post(
    "/production-lines",
    response_model=ProductionLineResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_production_line(
    payload: ProductionLineCreate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Factory, payload.factory_id):
        raise HTTPException(status_code=404, detail="Factory not found")
    line = ProductionLine(**payload.model_dump())
    db.add(line)
    await db.commit()
    await db.refresh(line)
    return line


@router.patch("/production-lines/{line_id}", response_model=ProductionLineResponse)
async def update_production_line(
    line_id: int,
    payload: ProductionLineUpdate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    line = await db.get(ProductionLine, line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Production line not found")
    for key, val in payload.model_dump(exclude_unset=True).items():
        setattr(line, key, val)
    await db.commit()
    await db.refresh(line)
    return line


@router.delete("/production-lines/{line_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_production_line(
    line_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    line = await db.get(ProductionLine, line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Production line not found")
    await db.delete(line)
    await db.commit()


# --- Machines ---
@router.get("/machines", response_model=list[MachineSummaryResponse])
async def list_machines(
    factory_id: int | None = Query(default=None),
    production_line_id: int | None = Query(default=None),
    machine_status: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Machine).order_by(Machine.id)
    if factory_id is not None:
        stmt = stmt.join(ProductionLine).where(ProductionLine.factory_id == factory_id)
    if production_line_id is not None:
        stmt = stmt.where(Machine.production_line_id == production_line_id)
    if machine_status is not None:
        stmt = stmt.where(Machine.status == machine_status)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Machine.name.ilike(term),
                Machine.serial_number.ilike(term),
                Machine.machine_type.ilike(term),
            )
        )
    return list((await db.execute(stmt)).scalars().all())


@router.post("/machines", response_model=MachineSummaryResponse, status_code=status.HTTP_201_CREATED)
async def create_machine(
    payload: MachineCreate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(ProductionLine, payload.production_line_id):
        raise HTTPException(status_code=404, detail="Production line not found")
    existing = (
        await db.execute(
            select(Machine).where(Machine.serial_number == payload.serial_number)
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Serial number already exists")

    machine = Machine(**payload.model_dump())
    if machine.ai_enabled:
        machine.next_ai_run_at = datetime.now(timezone.utc) + timedelta(
            minutes=machine.ai_interval_minutes
        )
    db.add(machine)
    await db.commit()
    await db.refresh(machine)
    return machine


@router.get("/machines/{machine_id}", response_model=MachineDetailResponse)
async def get_machine_detail(
    machine_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    machine = await db.get(Machine, machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found")

    sensors = list(
        (
            await db.execute(
                select(Sensor).where(Sensor.machine_id == machine_id).order_by(Sensor.id)
            )
        )
        .scalars()
        .all()
    )
    edge_devices = list(
        (
            await db.execute(
                select(EdgeDevice)
                .where(EdgeDevice.machine_id == machine_id)
                .order_by(EdgeDevice.id)
            )
        )
        .scalars()
        .all()
    )

    latest_readings: list[SensorReading] = []
    for sensor in sensors:
        reading = (
            await db.execute(
                select(SensorReading)
                .where(SensorReading.sensor_id == sensor.id)
                .order_by(SensorReading.recorded_at.desc(), SensorReading.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if reading:
            latest_readings.append(reading)

    latest_prediction = (
        await db.execute(
            select(AIPrediction)
            .where(AIPrediction.machine_id == machine_id)
            .order_by(AIPrediction.created_at.desc(), AIPrediction.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    open_alerts_count = (
        await db.execute(
            select(func.count(Alert.id)).where(
                Alert.machine_id == machine_id,
                Alert.status.in_(["open", "acknowledged"]),
            )
        )
    ).scalar_one()

    return MachineDetailResponse(
        id=machine.id,
        production_line_id=machine.production_line_id,
        name=machine.name,
        machine_type=machine.machine_type,
        serial_number=machine.serial_number,
        status=machine.status,
        health_score=machine.health_score,
        failure_risk=machine.failure_risk,
        rul_hours=machine.rul_hours,
        ai_enabled=machine.ai_enabled,
        ai_interval_minutes=machine.ai_interval_minutes,
        ai_fast_track_on_critical=machine.ai_fast_track_on_critical,
        last_ai_run_at=machine.last_ai_run_at,
        next_ai_run_at=machine.next_ai_run_at,
        last_seen_at=machine.last_seen_at,
        created_at=machine.created_at,
        sensors=sensors,
        edge_devices=edge_devices,
        latest_readings=latest_readings,
        latest_prediction=latest_prediction,
        open_alerts_count=open_alerts_count,
    )


@router.patch("/machines/{machine_id}", response_model=MachineSummaryResponse)
async def update_machine(
    machine_id: int,
    payload: MachineUpdate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    machine = await db.get(Machine, machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found")
    updates = payload.model_dump(exclude_unset=True)
    for key, val in updates.items():
        setattr(machine, key, val)

    if "ai_enabled" in updates or "ai_interval_minutes" in updates:
        if not machine.ai_enabled:
            machine.next_ai_run_at = None
        else:
            base_time = machine.last_ai_run_at or datetime.now(timezone.utc)
            machine.next_ai_run_at = base_time + timedelta(
                minutes=machine.ai_interval_minutes
            )

    await db.commit()
    await db.refresh(machine)
    return machine


@router.delete("/machines/{machine_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_machine(
    machine_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    machine = await db.get(Machine, machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found")
    await db.delete(machine)
    await db.commit()


# --- Sensors ---
@router.get("/machines/{machine_id}/sensors", response_model=list[SensorResponse])
async def list_machine_sensors(
    machine_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Machine, machine_id):
        raise HTTPException(status_code=404, detail="Machine not found")
    stmt = select(Sensor).where(Sensor.machine_id == machine_id).order_by(Sensor.id)
    return list((await db.execute(stmt)).scalars().all())


@router.post(
    "/machines/{machine_id}/sensors",
    response_model=SensorResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_sensor(
    machine_id: int,
    payload: SensorCreate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Machine, machine_id):
        raise HTTPException(status_code=404, detail="Machine not found")
    sensor = Sensor(machine_id=machine_id, **payload.model_dump())
    db.add(sensor)
    await db.commit()
    await db.refresh(sensor)
    return sensor


@router.patch("/sensors/{sensor_id}", response_model=SensorResponse)
async def update_sensor(
    sensor_id: int,
    payload: SensorUpdate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sensor = await db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")
    for key, val in payload.model_dump(exclude_unset=True).items():
        setattr(sensor, key, val)
    await db.commit()
    await db.refresh(sensor)
    return sensor


@router.delete("/sensors/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sensor(
    sensor_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sensor = await db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")
    await db.delete(sensor)
    await db.commit()


# --- Edge Devices ---
@router.get("/edge-devices", response_model=list[EdgeDeviceResponse])
async def list_edge_devices(
    machine_id: int | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(EdgeDevice).order_by(EdgeDevice.id)
    if machine_id is not None:
        stmt = stmt.where(EdgeDevice.machine_id == machine_id)
    return list((await db.execute(stmt)).scalars().all())


@router.post(
    "/edge-devices",
    response_model=EdgeDeviceProvisionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_edge_device(
    payload: EdgeDeviceCreate,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    machine = await db.get(Machine, payload.machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found")
    line = await db.get(ProductionLine, machine.production_line_id)
    factory_id = line.factory_id if line else 1

    raw_key, prefix, key_hash = generate_device_api_key()
    topic = payload.mqtt_topic or f"factory/{factory_id}/machine/{machine.id}/telemetry"

    device = EdgeDevice(
        machine_id=machine.id,
        name=payload.name,
        device_type=payload.device_type,
        mqtt_topic=topic,
        api_key_prefix=prefix,
        api_key_hash=key_hash,
        status="offline",
    )
    db.add(device)
    await db.commit()
    await db.refresh(device)

    return EdgeDeviceProvisionResponse(
        id=device.id,
        machine_id=device.machine_id,
        name=device.name,
        device_type=device.device_type,
        mqtt_topic=device.mqtt_topic,
        api_key_prefix=device.api_key_prefix,
        status=device.status,
        last_heartbeat_at=device.last_heartbeat_at,
        created_at=device.created_at,
        api_key=raw_key,
        http_ingest_url="/api/v1/telemetry/ingest",
    )


@router.post("/edge-devices/{device_id}/rotate-key", response_model=EdgeDeviceProvisionResponse)
async def rotate_edge_device_key(
    device_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    device = await db.get(EdgeDevice, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Edge device not found")

    raw_key, prefix, key_hash = generate_device_api_key()
    device.api_key_prefix = prefix
    device.api_key_hash = key_hash
    await db.commit()
    await db.refresh(device)

    return EdgeDeviceProvisionResponse(
        id=device.id,
        machine_id=device.machine_id,
        name=device.name,
        device_type=device.device_type,
        mqtt_topic=device.mqtt_topic,
        api_key_prefix=device.api_key_prefix,
        status=device.status,
        last_heartbeat_at=device.last_heartbeat_at,
        created_at=device.created_at,
        api_key=raw_key,
        http_ingest_url="/api/v1/telemetry/ingest",
    )


@router.delete("/edge-devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_edge_device(
    device_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    device = await db.get(EdgeDevice, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Edge device not found")
    await db.delete(device)
    await db.commit()
