from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TelemetryReadingInput(BaseModel):
    sensor_id: int | None = None
    sensor_type: str | None = None
    metric_name: str | None = None
    value: float
    unit: str | None = None
    recorded_at: datetime | None = None


class TelemetryIngestRequest(BaseModel):
    timestamp: datetime | None = None
    readings: list[TelemetryReadingInput] = Field(min_length=1)


class SensorReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    sensor_id: int
    edge_device_id: int | None
    metric_name: str
    value: float
    unit: str
    recorded_at: datetime


class AIPredictionPayload(BaseModel):
    """Canonical schema shared between FactoryPulse backend and the external AI service."""

    anomaly_detected: bool
    anomaly_score: float = Field(ge=0.0, le=1.0)
    health_score: float = Field(ge=0.0, le=100.0)
    failure_risk: float = Field(ge=0.0, le=100.0)
    risk_level: Literal["low", "medium", "high", "critical"]
    rul_hours: float | None = Field(default=None, ge=0.0)
    summary: str
    recommended_action: str | None = None
    triggered_sensor: str | None = None
    triggered_value: float | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class InboundAIPredictionWebhook(AIPredictionPayload):
    """Inbound webhook payload pushed by the external AI team."""

    machine_id: int
    job_id: int | None = None
    source: str = "webhook"


class AIPredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    source: str
    anomaly_detected: bool
    anomaly_score: float
    health_score: float
    failure_risk: float
    risk_level: str
    rul_hours: float | None
    summary: str
    recommended_action: str | None
    raw_payload: dict[str, Any]
    created_at: datetime


class TelemetryIngestResponse(BaseModel):
    status: str = "accepted"
    machine_id: int
    ingested_count: int
    threshold_alert_id: int | None = None
    ai_fast_track_triggered: bool = False
    next_ai_run_at: datetime | None = None


class AnalyzeNowRequest(BaseModel):
    window_minutes: int | None = Field(default=None, ge=1, le=43200)
    async_mode: bool = False


class AIAnalysisJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    trigger: str
    status: str
    window_start: datetime
    window_end: datetime
    readings_count: int
    prediction_id: int | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class AnalyzeNowResponse(BaseModel):
    job: AIAnalysisJobResponse
    prediction: AIPredictionResponse | None = None
    alert_created_id: int | None = None


class TelemetrySeriesResponse(BaseModel):
    machine_id: int
    range: str
    latest_by_sensor: dict[str, SensorReadingResponse]
    readings: list[SensorReadingResponse]
