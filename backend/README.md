# FactoryPulse Backend

AI-Powered Smart Manufacturing and Predictive Maintenance Platform backend built with **FastAPI**, **SQLAlchemy (Async)**, **TimescaleDB/PostgreSQL** (with local **SQLite** zero-setup mode), **MQTT (Mosquitto)**, **WebSockets**, and a clean **External AI Integration Layer**.

## Architecture Highlights
- **Single Unified Engineer Auth**: JWT email/password authentication (`/api/v1/auth/*`).
- **Asset & IoT Hierarchy**: Factories → Production Lines → Machines → Sensors → Edge Devices (ESP32, Arduino, Raspberry Pi) with SHA-256 hashed `X-Device-API-Key` provisioning and rotation.
- **Dual IoT Ingestion**:
  - HTTP: `POST /api/v1/telemetry/ingest` (`X-Device-API-Key`)
  - MQTT: `factory/+/machine/+/telemetry` via `aiomqtt`
- **Two-Tier AI & Predictive Maintenance (No Embedded ML)**:
  - **Tier 1 (Instant Guardrails)**: Fast non-blocking telemetry ingest raises immediate `source="threshold"` alerts on sensor warning/critical breaches and optionally fast-tracks an async AI window run.
  - **Tier 2 (Per-Machine Scheduled Windows + "Analyze Now")**: Each machine configures `ai_enabled` and `ai_interval_minutes` (default `1440` = 1 day) for periodic background analysis of windowed stats + downsampled points, plus `POST /api/v1/machines/{id}/ai/analyze` for on-demand analysis and `AIAnalysisJob` history tracking.
  - `AI_MODE=mock` (default) or `AI_MODE=http` (`POST {AI_SERVICE_URL}/predict`), plus inbound webhook `POST /api/v1/ai/predictions` (`X-AI-Service-Key`). See [`docs/ai-contract.md`](docs/ai-contract.md).
- **Real-Time Mobile Streaming**: WebSocket endpoints `/ws/machines/{machine_id}` and `/ws/alerts`.
- **Maintenance Workflows**: Deduplicated alerts with cooldown, acknowledge/resolve/escalate-to-work-order, and work order lifecycle tracking.

## Team Integration Contracts
- **AI Team**: [`docs/ai-contract.md`](docs/ai-contract.md) — Windowed `POST /predict` schema, inbound `/api/v1/ai/predictions` webhook, and job polling.
- **Mobile Developer**: [`docs/mobile-contract.md`](docs/mobile-contract.md) — Screen-by-screen REST & WebSocket API mapping.
- **Hardware / IoT Team**: [`docs/hardware-contract.md`](docs/hardware-contract.md) — HTTP/MQTT ingestion, `X-Device-API-Key` auth, and ESP32/RPi starter code.

---

## Local Quickstart (SQLite, Zero Docker Required)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Seed demo plant, CNC-Mill-04, sensors, ESP32 device, alerts & work orders
python -m scripts.seed

# 2. Start the FastAPI server
uvicorn app.main:app --reload --port 8000
```

Interactive Swagger docs: `http://localhost:8000/docs`

Demo Engineer Credentials:
- **Email**: `engineer@factorypulse.io`
- **Password**: `FactoryPulse123!`

---

## Running the IoT Edge Simulator

Simulate an ESP32 streaming live vibration, temperature, current, and RPM telemetry with injectable faults:

```bash
# Nominal telemetry
python -m simulator.edge_simulator --mode http --fault none --interval 2

# Simulate bearing wear anomaly (triggers AI alert + WebSocket push)
python -m simulator.edge_simulator --mode http --fault bearing_wear --interval 1 --count 8
```

---

## Production / Docker Compose (TimescaleDB + Mosquitto)

```bash
docker compose up --build
```

This runs:
- `timescale/timescaledb:latest-pg16` with `sensor_readings` converted to a TimescaleDB hypertable via Alembic (`alembic upgrade head`).
- `eclipse-mosquitto:2` MQTT broker on port `1883`.
- FastAPI backend on port `8000` with `MQTT_ENABLED=true`.

---

## Running Tests

```bash
pytest -v
```
