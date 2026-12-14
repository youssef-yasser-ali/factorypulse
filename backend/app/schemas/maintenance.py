from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.asset import (
    EdgeDeviceResponse,
    FactoryResponse,
    MachineSummaryResponse,
    SensorResponse,
)
from app.schemas.telemetry import AIPredictionResponse, SensorReadingResponse


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    prediction_id: int | None
    title: str
    message: str
    severity: str
    source: str
    status: str
    triggered_sensor: str | None
    triggered_value: float | None
    ai_confidence: float | None
    acknowledged_by: int | None
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime


class EscalateAlertRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = None
    priority: Literal["low", "medium", "high", "critical"] | None = None
    due_date: datetime | None = None


class WorkOrderCreate(BaseModel):
    machine_id: int
    alert_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    due_date: datetime | None = None


class WorkOrderUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    priority: Literal["low", "medium", "high", "critical"] | None = None
    status: Literal["open", "in_progress", "completed"] | None = None
    resolution_notes: str | None = None
    due_date: datetime | None = None


class WorkOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    machine_id: int
    alert_id: int | None
    title: str
    description: str | None
    priority: str
    status: str
    assigned_to: int | None
    resolution_notes: str | None
    due_date: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MachineDetailResponse(MachineSummaryResponse):
    sensors: list[SensorResponse]
    edge_devices: list[EdgeDeviceResponse]
    latest_readings: list[SensorReadingResponse]
    latest_prediction: AIPredictionResponse | None
    open_alerts_count: int


class DashboardOverviewResponse(BaseModel):
    factories: list[FactoryResponse]
    total_machines: int
    active_machines: int
    avg_health_score: float
    critical_alerts_count: int
    open_work_orders_count: int
    watchlist_machines: list[MachineSummaryResponse]
    recent_alerts: list[AlertResponse]
