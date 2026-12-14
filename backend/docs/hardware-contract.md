# FactoryPulse ↔ Hardware / Embedded IoT Contract (ESP32, Arduino, Raspberry Pi)

This document defines how physical edge hardware connects, authenticates, and streams sensor telemetry to the FactoryPulse backend over **HTTP** or **MQTT**.

---

## 0. Responsibilities: What I Have vs. What I Need From You

### What I Have (Backend Already Provides)
- **Dual Telemetry Ingestion**:
  - HTTP endpoint `POST /api/v1/telemetry/ingest` (authenticated via `X-Device-API-Key`).
  - MQTT subscriber (`factory/{factory_id}/machine/{machine_id}/telemetry`) via Mosquitto broker on port `1883`.
- **Device Key Management**: Secure `fp_dev_...` API key provisioning and key rotation per device.
- **Time-Series Storage & Instant Safety Alerts**: Stores every reading, marks device `online`, broadcasts live data to Mobile over WebSockets, and fires immediate alerts if `warning_threshold` or `critical_threshold` is breached.
- **Built-In IoT Simulator**: `simulator/edge_simulator.py` so everyone can test before physical boards arrive.

### What I Need From You (Hardware Team Checklist)
- [ ] **Confirm your physical sensor inventory** per machine (`sensor_type` from Section 2, unit, and `warning`/`critical` thresholds) so they are registered in the backend before streaming.
- [ ] **Pick transport protocol**: HTTP POST (simplest over Wi-Fi) or MQTT (lightweight pub/sub on port `1883`).
- [ ] **Send batched JSON every 2–10 seconds** matching Section 3 (HTTP) or Section 4 (MQTT), keeping `X-Device-API-Key` / `api_key` configurable (not hardcoded permanently if rotating keys).
- [ ] **Use `sensor_id` when multiple identical sensors exist** on one machine (e.g., two temperature probes); otherwise `sensor_type` is sufficient.
- [ ] **Share with me**: Which board(s) you're flashing (`ESP32` / `Arduino` / `Raspberry Pi`), your chosen protocol (HTTP vs MQTT), exact sensor list + thresholds, and server IP/port connectivity requirements.

---

## 1. Prerequisites (Provisioning in App First)

Before an edge device can send telemetry, an engineer must register in the backend (via Mobile App or Swagger `/docs`):
1. The **Machine** (`machine_id`)
2. Its **Sensors** (`POST /api/v1/machines/{machine_id}/sensors`)
3. The **Edge Device** (`POST /api/v1/edge-devices`), which generates:
   - `api_key`: e.g. `fp_dev_demo_cnc04_esp32_key_001` (shown once; stored as SHA-256 hash)
   - `mqtt_topic`: e.g. `factory/1/machine/1/telemetry`
   - `http_ingest_url`: `/api/v1/telemetry/ingest`

---

## 2. Supported Sensors & Matching Rules

Allowed `sensor_type` values on the backend:
- `"vibration"` (e.g. `mm/s`)
- `"temperature"` (e.g. `°C`)
- `"current"` (e.g. `A`)
- `"rpm"` (e.g. `RPM`)
- `"pressure"` (e.g. `bar`)
- `"acoustic"` (e.g. `dB`)

For each item inside `readings[]`, the backend resolves the target sensor on the device's assigned `machine_id` in this order:
1. `sensor_id` (recommended if a machine has multiple sensors of the same type, e.g. 2 temperature probes)
2. `sensor_type` (e.g. `"vibration"`)
3. `metric_name` (fallback match against `sensor_type`)

> **Important**: If a reading references a `sensor_id` or `sensor_type` that is **not** registered on that machine, the backend rejects the batch with `400 Bad Request`.

---

## 3. Option A — HTTP Ingestion (Recommended for Simple Wi-Fi Setup)

- **Method**: `POST`
- **URL**: `http://<SERVER_HOST>:8000/api/v1/telemetry/ingest`
- **Headers**:
  - `Content-Type: application/json`
  - `X-Device-API-Key: <YOUR_DEVICE_API_KEY>`

### Request Payload
```json
{
  "timestamp": "2026-12-14T14:00:00Z",
  "readings": [
    { "sensor_type": "vibration",   "value": 3.42, "unit": "mm/s" },
    { "sensor_type": "temperature", "value": 64.8, "unit": "°C"   },
    { "sensor_type": "current",     "value": 14.5, "unit": "A"    },
    { "sensor_type": "rpm",         "value": 1440, "unit": "RPM"  }
  ]
}
```
- `timestamp` (and per-reading `recorded_at`): Optional ISO-8601 UTC string. If omitted (e.g., ESP32 without NTP), the backend uses server UTC time automatically.
- `unit`: Optional; defaults to the unit registered on the sensor.

### Response (`202 Accepted`)
```json
{
  "status": "accepted",
  "machine_id": 1,
  "ingested_count": 4,
  "threshold_alert_id": null,
  "ai_fast_track_triggered": false,
  "next_ai_run_at": "2026-12-15T14:00:00Z"
}
```

### Error Codes
- `401 Unauthorized`: Missing or invalid `X-Device-API-Key` (or key was rotated).
- `400 Bad Request`: Sensor not registered on this device's machine.
- `422 Unprocessable Entity`: Malformed JSON or empty `readings` array.

---

## 4. Option B — MQTT Ingestion (Low-Overhead Industrial Telemetry)

- **Broker**: `<SERVER_HOST>:1883` (Mosquitto)
- **Topic**: `factory/{factory_id}/machine/{machine_id}/telemetry` (exact `mqtt_topic` returned at device registration)
- **QoS**: `0` or `1`

### MQTT JSON Payload
Include `"api_key"` inside the JSON payload so the backend can authenticate the device:
```json
{
  "api_key": "fp_dev_demo_cnc04_esp32_key_001",
  "timestamp": "2026-12-14T14:00:00Z",
  "readings": [
    { "sensor_type": "vibration", "value": 3.42 },
    { "sensor_type": "temperature", "value": 64.8 }
  ]
}
```

---

## 5. Sampling, Heartbeat & Safety Thresholds

- **Recommended Interval**: Send a single batched JSON every **2 to 10 seconds** per machine (prefer batching all sensors in one `readings[]` array rather than separate HTTP calls per sensor).
- **Online Status**: Every valid packet marks `edge_device.status = "online"` and updates `last_heartbeat_at` and `machine.last_seen_at`.
- **Instant Threshold Protection**: If any reading reaches a sensor's `warning_threshold` or `critical_threshold`, the backend immediately emits a real-time alert to mobile engineers without waiting for the scheduled AI window.

---

## 6. Starter Firmware Snippets

### ESP32 (Arduino C++ — HTTP POST)
```cpp
#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_SSID  = "YOUR_WIFI";
const char* WIFI_PASS  = "YOUR_PASSWORD";
const char* INGEST_URL = "http://192.168.1.10:8000/api/v1/telemetry/ingest";
const char* DEVICE_KEY = "fp_dev_demo_cnc04_esp32_key_001";

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(500);
}

void loop() {
  float vibration = 3.25;   // Replace with accelerometer RMS read
  float tempC     = 64.5;   // Replace with DS18B20 / thermocouple read

  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(INGEST_URL);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-Device-API-Key", DEVICE_KEY);

    String payload = "{\"readings\":["
                     "{\"sensor_type\":\"vibration\",\"value\":" + String(vibration, 2) + "},"
                     "{\"sensor_type\":\"temperature\",\"value\":" + String(tempC, 2) + "}"
                     "]}";

    int code = http.POST(payload);
    Serial.printf("Ingest HTTP %d: %s\n", code, http.getString().c_str());
    http.end();
  }
  delay(2000);
}
```

### Raspberry Pi (Python `httpx`)
```python
import time
import httpx

URL = "http://192.168.1.10:8000/api/v1/telemetry/ingest"
HEADERS = {"X-Device-API-Key": "fp_dev_demo_press02_rpi_key_002"}

with httpx.Client(timeout=5.0) as client:
    while True:
        payload = {
            "readings": [
                {"sensor_type": "pressure", "value": 175.4},
                {"sensor_type": "temperature", "value": 68.1},
            ]
        }
        r = client.post(URL, json=payload, headers=HEADERS)
        print(r.status_code, r.json())
        time.sleep(2)
```

### Local Testing Without Physical Hardware
Run the built-in edge simulator:
```bash
python -m simulator.edge_simulator --mode http --fault bearing_wear --interval 2 --count 10
```
