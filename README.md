<p align="center">
  <img src="assets/banner.svg" alt="FactoryPulse — AI-Powered Smart Manufacturing & Predictive Maintenance" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/TimescaleDB-FDB515?style=flat-square&logo=timescale&logoColor=black" alt="TimescaleDB" />
  <img src="https://img.shields.io/badge/MQTT-660066?style=flat-square&logo=eclipse-mosquitto&logoColor=white" alt="MQTT" />
  <img src="https://img.shields.io/badge/WebSockets-0EA5E9?style=flat-square" alt="WebSockets" />
  <img src="https://img.shields.io/badge/Figma_Plugin-111114?style=flat-square&logo=figma&logoColor=white" alt="Figma Plugin" />
</p>

# FactoryPulse — AI-Powered Smart Manufacturing & Predictive Maintenance

End-to-end smart factory platform integrating IoT edge hardware (ESP32, Arduino, Raspberry Pi), real-time telemetry ingestion (HTTP & MQTT), WebSocket live updates, a decoupled Two-Tier AI predictive maintenance pipeline, maintenance work orders, and a minimalist mobile UI/UX system in Figma.

## Repository Structure

- [`backend/`](backend/) — FastAPI async backend (REST + WebSockets + MQTT + TimescaleDB/SQLite + Alembic + IoT simulator + pytest suite)
- [`figma-plugin/`](figma-plugin/) — Zero-build local Figma Desktop plugin generating the Dark Mode Design System and 7 mobile screens (`393×852`)
- [`assets/`](assets/) — Brand assets ([`logo.svg`](assets/logo.svg), [`banner.svg`](assets/banner.svg), and `1280×640` [`social-preview.png`](assets/social-preview.png) for GitHub Repo Settings → Social Preview)

## Team Integration Contracts

- **AI Team**: [`backend/docs/ai-contract.md`](backend/docs/ai-contract.md) — Outbound windowed `POST /predict` (`200 OK` sync or `202 Accepted` + async callback to `/api/v1/ai/predictions`)
- **Mobile Developer**: [`backend/docs/mobile-contract.md`](backend/docs/mobile-contract.md) — Screen-by-screen REST & WebSocket API specification
- **Hardware / IoT Team**: [`backend/docs/hardware-contract.md`](backend/docs/hardware-contract.md) — `X-Device-API-Key` auth, HTTP & MQTT telemetry payloads, and ESP32/Raspberry Pi starter code

## Quickstart (Backend)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.seed
pytest -v
uvicorn app.main:app --reload --port 8000
```

Interactive Swagger docs: `http://localhost:8000/docs`
