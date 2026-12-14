# FactoryPulse ↔ External AI Service Integration Contract

The FactoryPulse backend owns the schedule (`Machine.ai_interval_minutes`, default `1440` = 1 day) and manages all telemetry storage and alerts. Your AI service only needs to implement **`POST /predict`** — and can respond **synchronously (`200 OK`)** for fast models or **asynchronously (`202 Accepted` + Webhook Callback)** for slow GPU-heavy models.

---

## 0. Responsibilities: What I Have vs. What I Need From You

### What I Have (Backend Already Provides)
- **Scheduler & Triggers**: Automatic per-machine periodic scheduling (`ai_interval_minutes`), manual **Analyze Now** trigger, and critical-breach fast-track.
- **Data Packaging**: Collects all sensor readings in the window, computes summary stats (`count`, `min`, `max`, `mean`, `std`, `latest`), and downsamples up to `200` time-series points per sensor.
- **Webhook Receiver (`POST /api/v1/ai/predictions`)**: Authenticated callback endpoint that updates machine health/RUL, marks `AIAnalysisJob` completed, creates deduplicated alerts, and pushes live WebSocket events to Mobile.
- **Graceful Fallback**: If your service is offline or times out during development, the backend falls back to mock evaluation so nothing breaks.

### What I Need From You (AI Team Checklist)
- [ ] **Expose `POST /predict`** accepting the JSON payload in Section 1 and verifying header `X-AI-Service-Key`.
- [ ] **Choose your response mode** (Section 2):
  - **Fast models (`< 3s`)**: Return `200 OK` with the prediction JSON directly.
  - **Slow / GPU models**: Return `202 Accepted` immediately, process in the background, and `POST` the prediction back to `callback_url` with `machine_id` and `job_id`.
- [ ] **Follow the exact output schema** (`anomaly_detected`, `anomaly_score` `0–1`, `health_score` `0–100`, `failure_risk` `0–100`, `risk_level`, `rul_hours`, `summary`, `recommended_action`).
- [ ] **Share with me when ready**: Your service base URL (`AI_SERVICE_URL`), expected inference latency (so I tune `AI_TIMEOUT_SECONDS`), and preferred shared secret (`AI_SERVICE_KEY`).

---

## 1. Outbound Request from Backend (`POST {AI_SERVICE_URL}/predict`)

When a machine's scheduled window is due, an engineer taps **Analyze Now**, or a critical threshold breach fast-tracks analysis, FactoryPulse sends:

- **Method**: `POST`
- **URL**: `{AI_SERVICE_URL}/predict` (default `http://localhost:8001/predict`)
- **Headers**:
  - `Content-Type: application/json`
  - `X-AI-Service-Key: <AI_SERVICE_KEY>` (default dev key: `fp-ai-dev-key`)
- **Timeout**: `AI_TIMEOUT_SECONDS` (default `5.0s`).

### Request Body (`job_id` + `callback_url` + Windowed Stats + Downsampled Points)
- `job_id`: Unique ID of the `AIAnalysisJob` in FactoryPulse.
- `callback_url`: Full URL (`{BACKEND_PUBLIC_URL}/api/v1/ai/predictions`) to call back when using `202 Accepted` async mode.
- `trigger`: `"scheduled" | "manual" | "threshold_fast_track"`
- `sensors[].points`: Up to `200` evenly sampled readings (`AI_MAX_WINDOW_POINTS`), preserving first and last point.

```json
{
  "job_id": 12,
  "callback_url": "http://localhost:8000/api/v1/ai/predictions",
  "machine_id": 1,
  "machine_name": "CNC-Mill-04",
  "machine_type": "5-Axis CNC Mill",
  "trigger": "scheduled",
  "window_start": "2026-12-13T14:00:00+00:00",
  "window_end": "2026-12-14T14:00:00+00:00",
  "total_readings": 1440,
  "sensors": [
    {
      "sensor_id": 1,
      "sensor_type": "vibration",
      "name": "Spindle Vibration",
      "unit": "mm/s",
      "warning_threshold": 6.5,
      "critical_threshold": 7.5,
      "stats": {
        "count": 720,
        "min": 2.8,
        "max": 8.4,
        "mean": 4.92,
        "std": 1.64,
        "latest": 8.4
      },
      "points": [
        { "value": 2.9, "recorded_at": "2026-12-13T14:02:00+00:00" },
        { "value": 8.4, "recorded_at": "2026-12-14T13:59:50+00:00" }
      ]
    }
  ]
}
```

---

## 2. Two Supported Response Modes on `POST /predict`

### Mode A — Fast Sync Response (`200 OK`)
If inference finishes quickly (e.g., `< 3s`), return `200 OK` with the prediction JSON directly:
```json
{
  "anomaly_detected": true,
  "anomaly_score": 0.94,
  "health_score": 42.0,
  "failure_risk": 87.0,
  "risk_level": "critical",
  "rul_hours": 14.5,
  "summary": "Spindle bearing vibration spike coupled with thermal rise across 24h window.",
  "recommended_action": "Inspect spindle bearing and lubricate within 12 hours.",
  "triggered_sensor": "vibration",
  "triggered_value": 8.4,
  "raw_payload": { "model_version": "iforest-rul-v1.2" }
}
```

### Mode B — Slow / GPU Async Callback (`202 Accepted` → Webhook)
If your model needs longer (e.g., 30s–5m for deep learning / RUL):
1. Immediately return **`202 Accepted`** (e.g., `{"status": "accepted", "job_id": 12}`) from `POST /predict`. FactoryPulse keeps `AIAnalysisJob` in `status="running"` (no timeout, no mock fallback).
2. Run inference in your background worker.
3. When done, `POST` the result to **`callback_url`** (`POST /api/v1/ai/predictions`) including **`machine_id`** and **`job_id`**:

```bash
curl -X POST http://localhost:8000/api/v1/ai/predictions \
  -H "Content-Type: application/json" \
  -H "X-AI-Service-Key: fp-ai-dev-key" \
  -d '{
    "machine_id": 1,
    "job_id": 12,
    "source": "external_lstm_v1",
    "anomaly_detected": true,
    "anomaly_score": 0.91,
    "health_score": 45.0,
    "failure_risk": 84.0,
    "risk_level": "critical",
    "rul_hours": 16.0,
    "summary": "LSTM RUL model detected progressive bearing degradation.",
    "recommended_action": "Schedule bearing replacement within 16 hours.",
    "triggered_sensor": "vibration",
    "triggered_value": 8.2
  }'
```

When received, FactoryPulse marks `AIAnalysisJob(12)` as `"completed"`, saves `AIPrediction`, updates the machine's health/RUL/schedule, creates any deduplicated `Alert(source="ai")`, and pushes live WebSocket updates to the Mobile App.

### Prediction Field Constraints
| Field | Type | Range / Enum | Required |
|---|---|---|---|
| `anomaly_detected` | `boolean` | `true \| false` | Yes |
| `anomaly_score` | `float` | `0.0` – `1.0` | Yes |
| `health_score` | `float` | `0.0` – `100.0` | Yes |
| `failure_risk` | `float` | `0.0` – `100.0` | Yes |
| `risk_level` | `string` | `"low" \| "medium" \| "high" \| "critical"` | Yes |
| `rul_hours` | `float \| null` | `>= 0.0` or `null` | No |
| `summary` | `string` | Human-readable diagnosis | Yes |
| `recommended_action` | `string \| null` | Actionable maintenance step | No |
| `triggered_sensor` | `string \| null` | e.g. `"vibration"` | No |
| `triggered_value` | `float \| null` | Triggering sensor reading | No |
| `raw_payload` | `object` | Arbitrary model metadata | No |

---

## 3. FastAPI Starter for the AI Team (Supports Mode A & Mode B)

```python
import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Response

app = FastAPI(title="FactoryPulse AI Service")
AI_KEY = "fp-ai-dev-key"

async def run_heavy_model_and_callback(payload: dict):
    result = {
        "machine_id": payload["machine_id"],
        "job_id": payload["job_id"],
        "source": "external_lstm_v1",
        "anomaly_detected": False,
        "anomaly_score": 0.12,
        "health_score": 94.0,
        "failure_risk": 6.0,
        "risk_level": "low",
        "rul_hours": None,
        "summary": f"Async analysis of {payload['total_readings']} readings finished.",
        "recommended_action": None,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.post(
            payload["callback_url"],
            json=result,
            headers={"X-AI-Service-Key": AI_KEY},
        )

@app.post("/predict")
async def predict(
    payload: dict,
    background_tasks: BackgroundTasks,
    response: Response,
    x_ai_service_key: str = Header(...),
):
    if x_ai_service_key != AI_KEY:
        raise HTTPException(status_code=401, detail="Invalid key")

    # Example Mode B (202 Async Callback):
    background_tasks.add_task(run_heavy_model_and_callback, payload)
    response.status_code = 202
    return {"status": "accepted", "job_id": payload.get("job_id")}
```
