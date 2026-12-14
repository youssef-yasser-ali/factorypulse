from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# --- Factories ---
class FactoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    location: str = Field(min_length=1, max_length=255)
    timezone: str = Field(default="UTC", max_length=64)


class FactoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    location: str | None = Field(default=None, min_length=1, max_length=255)
    timezone: str | None = Field(default=None, max_length=64)


class FactoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    location: str
    timezone: str
    created_at: datetime


# --- Production Lines ---
class ProductionLineCreate(BaseModel):
    factory_id: int
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None


class ProductionLineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None


class ProductionLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    factory_id: int
    name: str
    description: str | None
    created_at: datetime


# --- Sensors ---
SensorType = Literal["vibration", "temperature", "current", "rpm", "pressure", "acoustic"]


class SensorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    sensor_type: SensorType
    unit: str = Field(min_length=1, max_length=32)
    min_threshold: float | None = None
    max_threshold: float | None = None
    warning_threshold: float | None = None
    critical_threshold: float | None = None


class SensorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    min_threshold: float | None = None
    max_threshold: float | None = None
    warning_threshold: float | None = None
    critical_threshold: float | None = None


class SensorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    name: str
    sensor_type: str
    unit: str
    min_threshold: float | None
    max_threshold: float | None
    warning_threshold: float | None
    critical_threshold: float | None
    created_at: datetime


# --- Edge Devices ---
DeviceType = Literal["esp32", "arduino", "raspberry_pi"]


class EdgeDeviceCreate(BaseModel):
    machine_id: int
    name: str = Field(min_length=1, max_length=120)
    device_type: DeviceType
    mqtt_topic: str | None = Field(default=None, max_length=255)


class EdgeDeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    name: str
    device_type: str
    mqtt_topic: str
    api_key_prefix: str
    status: str
    last_heartbeat_at: datetime | None
    created_at: datetime


class EdgeDeviceProvisionResponse(EdgeDeviceResponse):
    """Returned on creation or key rotation with the plaintext API key shown ONCE."""

    api_key: str
    http_ingest_url: str


# --- Machines ---
MachineStatus = Literal["healthy", "warning", "critical", "offline"]


class MachineCreate(BaseModel):
    production_line_id: int
    name: str = Field(min_length=1, max_length=120)
    machine_type: str = Field(min_length=1, max_length=80)
    serial_number: str = Field(min_length=1, max_length=80)
    status: MachineStatus = "healthy"
    ai_enabled: bool = True
    ai_interval_minutes: int = Field(default=1440, ge=1, le=43200)
    ai_fast_track_on_critical: bool = True


class MachineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    machine_type: str | None = Field(default=None, min_length=1, max_length=80)
    status: MachineStatus | None = None
    ai_enabled: bool | None = None
    ai_interval_minutes: int | None = Field(default=None, ge=1, le=43200)
    ai_fast_track_on_critical: bool | None = None


class MachineSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    production_line_id: int
    name: str
    machine_type: str
    serial_number: str
    status: str
    health_score: float
    failure_risk: float
    rul_hours: float | None
    ai_enabled: bool
    ai_interval_minutes: int
    ai_fast_track_on_critical: bool
    last_ai_run_at: datetime | None
    next_ai_run_at: datetime | None
    last_seen_at: datetime | None
    created_at: datetime
