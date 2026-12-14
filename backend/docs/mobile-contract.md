# FactoryPulse ↔ Mobile App Developer API Contract

This contract defines every REST endpoint, WebSocket stream, auth header, and JSON payload required by the FactoryPulse Mobile App (mapped 1:1 to the 7 Figma screens).

- **Local Base URL**: `http://localhost:8000`
- **API Prefix**: `/api/v1`
- **Interactive Swagger Docs**: `http://localhost:8000/docs`
- **Demo Engineer Login** (after `python -m scripts.seed`):
  - **Email**: `engineer@factorypulse.io`
  - **Password**: `FactoryPulse123!`

---

## 0. Responsibilities: What I Have vs. What I Need From You

### What I Have (Backend Already Provides)
- **Complete REST API (30 routes)** with interactive Swagger docs (`/docs`) and pre-seeded demo data (`Detroit Plant #1`, `CNC-Mill-04`, alerts, work orders).
- **JWT Auth**: Register, login, and profile endpoints with single unified `engineer` role.
- **Two-Tier AI & Alerts**: Per-machine AI schedule config (`ai_interval_minutes`), **Analyze Now** endpoint (`200` sync or `202` async), job polling, and alert escalation to Work Orders.
- **Real-Time WebSockets**: `/ws/machines/{machine_id}` (live sensor ticks + AI updates) and `/ws/alerts` (instant alert notifications).
- **UI/UX Reference**: Minimalist Dark Mode Figma Design System & 7 screens ready for implementation.

### What I Need From You (Mobile Team Checklist)
- [ ] **Implement Auth & Token Storage**: Store `access_token` securely and send `Authorization: Bearer <token>` on all protected requests (handle `401` by redirecting to Sign In).
- [ ] **Build the 7 Screens** following the endpoint mapping in Section 2 (`Sign In`, `Overview`, `Machines`, `Machine Detail`, `Alerts`, `Work Orders`, `Connect Device`).
- [ ] **Handle WebSockets + Auto-Reconnect**: Subscribe to `WS /ws/machines/{id}` on Machine Detail and `WS /ws/alerts` globally while authenticated.
- [ ] **Support Both `200` and `202` on "Analyze Now"**: Show immediate result on `200 OK`, or show an `"Analyzing..."` indicator on `202 Accepted` until `ai_prediction_update` arrives via WebSocket (or poll `GET /api/v1/ai/jobs/{job_id}`).
- [ ] **Show `api_key` Once + Distinguish Alert Sources**: On device creation (`POST /api/v1/edge-devices`), prompt the engineer to copy `api_key` immediately (it cannot be retrieved later—only rotated), and display `source="threshold"` vs `source="ai"` clearly on Alerts.
- [ ] **Share with me**: Any missing fields, pagination needs, or CORS/base-URL requirements for your mobile build.

---

## 1. Authentication & Global Rules

All endpoints under `/api/v1` (except `/auth/register`, `/auth/login`, `/telemetry/ingest`, and `/ai/predictions`) require:
```http
Authorization: Bearer <access_token>
```

### Common HTTP Error Codes
| Status | Meaning |
|---|---|
| `400` | Bad business state (e.g. resolving/acknowledging an already resolved alert) |
| `401` | Missing, expired, or invalid JWT |
| `404` | Resource ID not found |
| `409` | Conflict (duplicate email or duplicate machine `serial_number`) |
| `422` | Pydantic validation failure (`detail` array lists invalid fields) |

---

## 2. Screen-by-Screen API Mapping

### Screen 01 · Sign In
- **Register**: `POST /api/v1/auth/register`
  ```json
  { "email": "eng@factorypulse.io", "full_name": "Alex Rivera", "password": "Password123!" }
  ```
- **Login**: `POST /api/v1/auth/login`
  ```json
  { "email": "engineer@factorypulse.io", "password": "FactoryPulse123!" }
  ```
  **Response (`200 OK`)**:
  ```json
  {
    "access_token": "eyJhbGciOi...",
    "token_type": "bearer",
    "user": {
      "id": 1,
      "email": "engineer@factorypulse.io",
      "full_name": "Alex Rivera",
      "role": "engineer",
      "is_active": true,
      "created_at": "2026-12-14T14:00:00Z"
    }
  }
  ```
- **Current Profile**: `GET /api/v1/auth/me`

---

### Screen 02 · Overview
- **Dashboard Summary**: `GET /api/v1/dashboard/overview?factory_id=1` (`factory_id` optional)
  **Response (`200 OK`)**:
  ```json
  {
    "factories": [{ "id": 1, "name": "Detroit Plant #1", "location": "Detroit, MI", "timezone": "America/Detroit", "created_at": "..." }],
    "total_machines": 3,
    "active_machines": 3,
    "avg_health_score": 69.7,
    "critical_alerts_count": 1,
    "open_work_orders_count": 2,
    "watchlist_machines": [ /* up to 5 MachineSummaryResponse sorted by lowest health */ ],
    "recent_alerts": [ /* up to 5 latest AlertResponse */ ]
  }
  ```

---

### Screen 03 · Machines Directory
- **List Machines**: `GET /api/v1/machines`
  - Optional Query Params: `factory_id`, `production_line_id`, `status` (`healthy|warning|critical|offline`), `search` (matches name, serial, machine_type)
- **Create Machine**: `POST /api/v1/machines`
  ```json
  {
    "production_line_id": 2,
    "name": "CNC-Mill-04",
    "machine_type": "5-Axis CNC Mill",
    "serial_number": "SN-CNC-004",
    "ai_enabled": true,
    "ai_interval_minutes": 1440,
    "ai_fast_track_on_critical": true
  }
  ```
  - `ai_interval_minutes`: `1` to `43200` (default `1440` = 1 day).
- **Update Machine / AI Schedule**: `PATCH /api/v1/machines/{machine_id}`
  ```json
  { "ai_enabled": true, "ai_interval_minutes": 360, "ai_fast_track_on_critical": true }
  ```
  *(Automatically recalculates `next_ai_run_at`, or sets it to `null` if `ai_enabled=false`.)*

---

### Screen 04 · Machine Detail (Live Telemetry & AI Analysis)
- **Machine Detail**: `GET /api/v1/machines/{machine_id}`
  - Returns machine fields (including `ai_interval_minutes`, `last_ai_run_at`, `next_ai_run_at`), `sensors[]`, `edge_devices[]`, `latest_readings[]`, `latest_prediction`, and `open_alerts_count`.
- **Historical Telemetry Charts**: `GET /api/v1/machines/{machine_id}/telemetry?range=1h|24h|7d&sensor_type=vibration&limit=500`
  - Returns `{ machine_id, range, latest_by_sensor, readings[] }`.
- **"Analyze Now" Button**: `POST /api/v1/machines/{machine_id}/ai/analyze`
  ```json
  { "window_minutes": 1440, "async_mode": false }
  ```
  - Body is optional (defaults to the machine's `ai_interval_minutes` and `async_mode: false`).
  - Sync (`200 OK`): returns `{ "job": {...}, "prediction": {...}, "alert_created_id": 5 }`.
  - Async (`202 Accepted`): returned either when `async_mode: true` (`job.status = "pending"`) **or** when the external AI model chooses async callback processing (`job.status = "running"`). In both cases, `prediction` is `null`; poll `GET /api/v1/ai/jobs/{job_id}` or listen on `WS /ws/machines/{machine_id}` for `ai_prediction_update`.
- **AI Job & Prediction History**:
  - `GET /api/v1/machines/{machine_id}/ai/jobs?limit=25`
  - `GET /api/v1/machines/{machine_id}/predictions?limit=25`
- **Live Machine WebSocket**: `WS /ws/machines/{machine_id}`
  - Pushes two event types:
    - **`telemetry_update`** (on every ESP32 reading):
      ```json
      {
        "event": "telemetry_update",
        "machine_id": 1,
        "machine_status": "critical",
        "health_score": 42.0,
        "failure_risk": 87.0,
        "rul_hours": 14.5,
        "readings": [{ "sensor_id": 1, "metric_name": "vibration", "value": 8.4, "unit": "mm/s", "recorded_at": "..." }]
      }
      ```
    - **`ai_prediction_update`** (after scheduled, manual, fast-track, or webhook AI completion):
      ```json
      {
        "event": "ai_prediction_update",
        "machine_id": 1,
        "machine_status": "critical",
        "health_score": 42.0,
        "failure_risk": 87.0,
        "rul_hours": 14.5,
        "last_ai_run_at": "...",
        "next_ai_run_at": "...",
        "job_id": 4,
        "trigger": "manual",
        "prediction": { "id": 10, "anomaly_detected": true, "anomaly_score": 0.94, "risk_level": "critical", "summary": "..." }
      }
      ```

---

### Screen 05 · Alerts
- **List Alerts**: `GET /api/v1/alerts?severity=critical&source=ai&status=open&machine_id=1&limit=50`
  - `source`: `"threshold"` (instant safety alert) or `"ai"` (AI anomaly alert).
- **Alert Detail**: `GET /api/v1/alerts/{alert_id}`
- **Acknowledge**: `POST /api/v1/alerts/{alert_id}/acknowledge`
- **Resolve**: `POST /api/v1/alerts/{alert_id}/resolve`
- **One-Tap Escalate to Work Order**: `POST /api/v1/alerts/{alert_id}/escalate`
  - Optional body: `{ "title": "...", "description": "...", "priority": "critical", "due_date": "..." }`
  - Returns `201 Created` with the newly created `WorkOrderResponse`.
- **Global Alerts WebSocket**: `WS /ws/alerts`
  ```json
  {
    "event": "alert_created",
    "alert": { "id": 12, "machine_id": 1, "title": "...", "severity": "critical", "source": "threshold", "status": "open", "ai_confidence": null, "created_at": "..." }
  }
  ```

---

### Screen 06 · Work Orders
- **List Work Orders**: `GET /api/v1/work-orders?status=open&priority=critical&machine_id=1`
  - `status`: `"open" | "in_progress" | "completed"`
  - `priority`: `"low" | "medium" | "high" | "critical"`
- **Create Work Order**: `POST /api/v1/work-orders`
  ```json
  { "machine_id": 1, "alert_id": null, "title": "Replace Bearing", "description": "...", "priority": "high", "due_date": "2026-12-15T18:00:00Z" }
  ```
- **Get / Update Work Order**: `GET /api/v1/work-orders/{work_order_id}` and `PATCH /api/v1/work-orders/{work_order_id}`
  ```json
  { "status": "completed", "resolution_notes": "Replaced spindle bearing and re-greased." }
  ```

---

### Screen 07 · Connect Edge Device & Asset Onboarding
- **Factories**: `GET / POST /api/v1/factories`, `GET / PATCH / DELETE /api/v1/factories/{id}`
- **Production Lines**: `GET / POST /api/v1/production-lines`, `PATCH / DELETE /api/v1/production-lines/{id}`
- **Sensors**: `GET / POST /api/v1/machines/{machine_id}/sensors`, `PATCH / DELETE /api/v1/sensors/{sensor_id}`
- **Register Edge Device**: `POST /api/v1/edge-devices`
  ```json
  { "machine_id": 1, "name": "ESP32-CNC-04", "device_type": "esp32" }
  ```
  **Response (`201 Created`)** — display `api_key` **once** for the engineer to copy:
  ```json
  {
    "id": 1,
    "machine_id": 1,
    "name": "ESP32-CNC-04",
    "device_type": "esp32",
    "mqtt_topic": "factory/1/machine/1/telemetry",
    "api_key_prefix": "fp_dev_8f92c1b",
    "status": "offline",
    "last_heartbeat_at": null,
    "created_at": "...",
    "api_key": "fp_dev_8f92c1b04e92a41c...",
    "http_ingest_url": "/api/v1/telemetry/ingest"
  }
  ```
- **Rotate Lost/Compromised Key**: `POST /api/v1/edge-devices/{device_id}/rotate-key`
- **List / Delete Devices**: `GET /api/v1/edge-devices?machine_id=1`, `DELETE /api/v1/edge-devices/{device_id}`
