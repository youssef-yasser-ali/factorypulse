from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "FactoryPulse API"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True

    # Database
    database_url: str = "sqlite+aiosqlite:///./factorypulse.db"
    auto_create_tables: bool = True

    # Auth & Security
    jwt_secret_key: str = "dev-secret-change-in-production-use-32-plus-bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # External AI Service Integration Layer
    ai_mode: Literal["mock", "http"] = "mock"
    ai_service_url: str = "http://localhost:8001"
    ai_service_key: str = "fp-ai-dev-key"
    ai_timeout_seconds: float = 5.0
    backend_public_url: str = "http://localhost:8000"

    # AI Windowed Scheduler & Fast-Track Settings
    ai_scheduler_enabled: bool = True
    ai_scheduler_poll_seconds: int = 30
    ai_max_window_points: int = 200
    default_ai_interval_minutes: int = 1440
    ai_fast_track_cooldown_seconds: int = 60

    # MQTT Ingestion
    mqtt_enabled: bool = False
    mqtt_broker_host: str = "localhost"
    mqtt_broker_port: int = 1883
    mqtt_topic_filter: str = "factory/+/machine/+/telemetry"

    # Alert Cooldown (seconds)
    alert_cooldown_seconds: int = 300


@lru_cache
def get_settings() -> Settings:
    return Settings()
