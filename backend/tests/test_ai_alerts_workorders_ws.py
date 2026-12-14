from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient

from app.core.config import get_settings
from app.models.asset import Machine
from app.services.ai_pipeline import wait_for_pending_ai_jobs
from app.services.ai_scheduler import run_due_scheduled_jobs


@pytest.mark.asyncio
async def test_manual_analyze_now_and_scheduled_window_runner(
    client: AsyncClient, auth_headers: dict[str, str], db_session_maker
):
    # Setup Factory -> Line -> Machine (1d schedule, fast-track disabled so we test manual & scheduled cleanly)
    f_id = (
        await client.post(
            "/api/v1/factories",
            headers=auth_headers,
            json={"name": "Detroit Plant #1", "location": "Detroit, MI"},
        )
    ).json()["id"]
    l_id = (
        await client.post(
            "/api/v1/production-lines",
            headers=auth_headers,
            json={"factory_id": f_id, "name": "Line A"},
        )
    ).json()["id"]
    m_id = (
        await client.post(
            "/api/v1/machines",
            headers=auth_headers,
            json={
                "production_line_id": l_id,
                "name": "CNC-Mill-08",
                "machine_type": "5-Axis CNC",
                "serial_number": "SN-CNC-008",
                "ai_enabled": True,
                "ai_interval_minutes": 1440,
                "ai_fast_track_on_critical": False,
            },
        )
    ).json()["id"]

    await client.post(
        f"/api/v1/machines/{m_id}/sensors",
        headers=auth_headers,
        json={
            "name": "Spindle Vibration",
            "sensor_type": "vibration",
            "unit": "mm/s",
            "warning_threshold": 6.5,
            "critical_threshold": 7.5,
        },
    )
    dev_key = (
        await client.post(
            "/api/v1/edge-devices",
            headers=auth_headers,
            json={"machine_id": m_id, "name": "ESP32-08", "device_type": "esp32"},
        )
    ).json()["api_key"]

    # Ingest 3 readings over time (no AI run yet)
    for val in [3.0, 5.2, 8.3]:
        resp = await client.post(
            "/api/v1/telemetry/ingest",
            headers={"X-Device-API-Key": dev_key},
            json={"readings": [{"sensor_type": "vibration", "value": val}]},
        )
        assert resp.status_code == 202

    # Manual "Analyze Now" button (sync mode)
    analyze_resp = await client.post(
        f"/api/v1/machines/{m_id}/ai/analyze",
        headers=auth_headers,
        json={"window_minutes": 1440, "async_mode": False},
    )
    assert analyze_resp.status_code == 200
    a_data = analyze_resp.json()
    assert a_data["job"]["trigger"] == "manual"
    assert a_data["job"]["status"] == "completed"
    assert a_data["job"]["readings_count"] == 3
    assert a_data["prediction"]["anomaly_detected"] is True
    assert a_data["prediction"]["risk_level"] == "critical"
    assert a_data["alert_created_id"] is not None

    # Verify job lookup by ID
    job_id = a_data["job"]["id"]
    job_lookup = await client.get(f"/api/v1/ai/jobs/{job_id}", headers=auth_headers)
    assert job_lookup.status_code == 200
    assert job_lookup.json()["prediction_id"] == a_data["prediction"]["id"]

    # Manual async_mode=True returns 202 and completes in background
    async_resp = await client.post(
        f"/api/v1/machines/{m_id}/ai/analyze",
        headers=auth_headers,
        json={"async_mode": True},
    )
    assert async_resp.status_code == 202
    async_job_id = async_resp.json()["job"]["id"]
    assert async_resp.json()["job"]["status"] == "pending"
    await wait_for_pending_ai_jobs()

    finished_job = await client.get(f"/api/v1/ai/jobs/{async_job_id}", headers=auth_headers)
    assert finished_job.status_code == 200
    assert finished_job.json()["status"] == "completed"

    # Scheduled runner: not due yet -> skips
    async with db_session_maker() as db:
        analyzed_none = await run_due_scheduled_jobs(db)
        assert analyzed_none == []

        # Backdate next_ai_run_at so machine becomes due
        machine = await db.get(Machine, m_id)
        machine.next_ai_run_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        machine.last_ai_run_at = datetime.now(timezone.utc) - timedelta(hours=24)
        await db.commit()

        analyzed_due = await run_due_scheduled_jobs(db)
        assert analyzed_due == [m_id]

    jobs_all = await client.get(f"/api/v1/machines/{m_id}/ai/jobs", headers=auth_headers)
    assert jobs_all.status_code == 200
    triggers = [j["trigger"] for j in jobs_all.json()]
    assert "scheduled" in triggers
    assert "manual" in triggers


@pytest.mark.asyncio
async def test_ai_webhook_alerts_workorders_and_dashboard(
    client: AsyncClient, auth_headers: dict[str, str]
):
    settings = get_settings()

    f_id = (
        await client.post(
            "/api/v1/factories",
            headers=auth_headers,
            json={"name": "Detroit Plant #1", "location": "Detroit, MI"},
        )
    ).json()["id"]
    l_id = (
        await client.post(
            "/api/v1/production-lines",
            headers=auth_headers,
            json={"factory_id": f_id, "name": "Line B"},
        )
    ).json()["id"]
    m_id = (
        await client.post(
            "/api/v1/machines",
            headers=auth_headers,
            json={
                "production_line_id": l_id,
                "name": "CNC-Mill-04",
                "machine_type": "CNC",
                "serial_number": "SN-CNC-404",
            },
        )
    ).json()["id"]

    # Reject bad AI key
    bad_ai = await client.post(
        "/api/v1/ai/predictions",
        headers={"X-AI-Service-Key": "wrong-key"},
        json={
            "machine_id": m_id,
            "anomaly_detected": True,
            "anomaly_score": 0.9,
            "health_score": 40.0,
            "failure_risk": 85.0,
            "risk_level": "critical",
            "summary": "Unauthorized test",
        },
    )
    assert bad_ai.status_code == 401

    # Valid external AI webhook push
    ai_resp = await client.post(
        "/api/v1/ai/predictions",
        headers={"X-AI-Service-Key": settings.ai_service_key},
        json={
            "machine_id": m_id,
            "source": "external_lstm_v1",
            "anomaly_detected": True,
            "anomaly_score": 0.94,
            "health_score": 42.0,
            "failure_risk": 87.0,
            "risk_level": "critical",
            "rul_hours": 14.5,
            "summary": "Bearing wear signature detected by external LSTM.",
            "recommended_action": "Replace spindle bearing.",
            "triggered_sensor": "vibration",
            "triggered_value": 8.4,
        },
    )
    assert ai_resp.status_code == 201
    assert ai_resp.json()["source"] == "external_lstm_v1"

    preds = await client.get(f"/api/v1/machines/{m_id}/predictions", headers=auth_headers)
    assert preds.status_code == 200
    assert len(preds.json()) == 1

    alerts = (
        await client.get("/api/v1/alerts?severity=critical&source=ai", headers=auth_headers)
    ).json()
    assert len(alerts) == 1
    assert alerts[0]["source"] == "ai"
    alert_id = alerts[0]["id"]

    ack = await client.post(f"/api/v1/alerts/{alert_id}/acknowledge", headers=auth_headers)
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"

    escalate = await client.post(
        f"/api/v1/alerts/{alert_id}/escalate",
        headers=auth_headers,
        json={"title": "Replace Spindle Bearing on CNC-Mill-04", "priority": "critical"},
    )
    assert escalate.status_code == 201
    wo = escalate.json()
    assert wo["code"].startswith("WO-")
    assert wo["alert_id"] == alert_id
    wo_id = wo["id"]

    overview = (await client.get("/api/v1/dashboard/overview", headers=auth_headers)).json()
    assert overview["total_machines"] == 1
    assert overview["critical_alerts_count"] == 1
    assert overview["open_work_orders_count"] == 1
    assert overview["avg_health_score"] == 42.0

    wo_done = await client.patch(
        f"/api/v1/work-orders/{wo_id}",
        headers=auth_headers,
        json={"status": "completed", "resolution_notes": "Replaced bearing and re-greased."},
    )
    assert wo_done.status_code == 200
    assert wo_done.json()["status"] == "completed"
    assert wo_done.json()["completed_at"] is not None

    res_alert = await client.post(f"/api/v1/alerts/{alert_id}/resolve", headers=auth_headers)
    assert res_alert.status_code == 200
    assert res_alert.json()["status"] == "resolved"


@pytest.mark.asyncio
async def test_async_202_ai_callback_webhook_flow(
    client: AsyncClient, auth_headers: dict[str, str], monkeypatch
):
    """Verify external AI returning 202 Accepted stays 'running' until webhook callback with job_id."""
    import httpx
    from app.services import ai_client as ai_client_mod

    settings = get_settings()
    monkeypatch.setattr(settings, "ai_mode", "http")

    f_id = (
        await client.post(
            "/api/v1/factories",
            headers=auth_headers,
            json={"name": "Callback Plant", "location": "Munich"},
        )
    ).json()["id"]
    l_id = (
        await client.post(
            "/api/v1/production-lines",
            headers=auth_headers,
            json={"factory_id": f_id, "name": "Line CB"},
        )
    ).json()["id"]
    m_id = (
        await client.post(
            "/api/v1/machines",
            headers=auth_headers,
            json={
                "production_line_id": l_id,
                "name": "Turbine-01",
                "machine_type": "Gas Turbine",
                "serial_number": "SN-TRB-001",
            },
        )
    ).json()["id"]
    await client.post(
        f"/api/v1/machines/{m_id}/sensors",
        headers=auth_headers,
        json={"name": "Vibration", "sensor_type": "vibration", "unit": "mm/s"},
    )
    dev_key = (
        await client.post(
            "/api/v1/edge-devices",
            headers=auth_headers,
            json={"machine_id": m_id, "name": "ESP32-TRB-01", "device_type": "esp32"},
        )
    ).json()["api_key"]
    await client.post(
        "/api/v1/telemetry/ingest",
        headers={"X-Device-API-Key": dev_key},
        json={"readings": [{"sensor_type": "vibration", "value": 4.2}]},
    )

    captured_payload: dict = {}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            captured_payload["url"] = url
            captured_payload["json"] = json
            return httpx.Response(202, json={"status": "accepted"})

    monkeypatch.setattr(ai_client_mod.httpx, "AsyncClient", FakeAsyncClient)

    # 1. Analyze Now -> external AI replies 202 Accepted -> our API returns 202 with job status='running'
    analyze_resp = await client.post(
        f"/api/v1/machines/{m_id}/ai/analyze",
        headers=auth_headers,
        json={"async_mode": False},
    )
    assert analyze_resp.status_code == 202
    a_data = analyze_resp.json()
    job_id = a_data["job"]["id"]
    assert a_data["job"]["status"] == "running"
    assert a_data["prediction"] is None
    assert captured_payload["json"]["job_id"] == job_id
    assert captured_payload["json"]["callback_url"].endswith("/api/v1/ai/predictions")

    # 2. External AI later calls callback_url with job_id -> job completes and updates machine
    cb_resp = await client.post(
        "/api/v1/ai/predictions",
        headers={"X-AI-Service-Key": settings.ai_service_key},
        json={
            "machine_id": m_id,
            "job_id": job_id,
            "source": "external_gpu_v2",
            "anomaly_detected": True,
            "anomaly_score": 0.89,
            "health_score": 52.0,
            "failure_risk": 76.0,
            "risk_level": "high",
            "rul_hours": 36.0,
            "summary": "GPU model finished 24h FFT analysis and detected imbalance.",
            "recommended_action": "Balance rotor within 36 hours.",
            "triggered_sensor": "vibration",
            "triggered_value": 4.2,
        },
    )
    assert cb_resp.status_code == 201
    pred_id = cb_resp.json()["id"]

    job_after = await client.get(f"/api/v1/ai/jobs/{job_id}", headers=auth_headers)
    assert job_after.status_code == 200
    assert job_after.json()["status"] == "completed"
    assert job_after.json()["prediction_id"] == pred_id
    assert job_after.json()["completed_at"] is not None

    m_detail = await client.get(f"/api/v1/machines/{m_id}", headers=auth_headers)
    assert m_detail.status_code == 200
    assert m_detail.json()["health_score"] == 52.0
    assert m_detail.json()["open_alerts_count"] == 1


def test_websocket_live_telemetry_broadcast(test_app):
    """Verify /ws/machines/{id} receives real-time JSON when telemetry is ingested."""
    with TestClient(test_app) as sync_client:
        reg = sync_client.post(
            "/api/v1/auth/register",
            json={
                "email": "ws_eng@factorypulse.io",
                "full_name": "WS Engineer",
                "password": "Password123!",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        f_id = sync_client.post(
            "/api/v1/factories",
            headers=headers,
            json={"name": "WS Plant", "location": "Berlin"},
        ).json()["id"]
        l_id = sync_client.post(
            "/api/v1/production-lines",
            headers=headers,
            json={"factory_id": f_id, "name": "Line WS"},
        ).json()["id"]
        m_id = sync_client.post(
            "/api/v1/machines",
            headers=headers,
            json={
                "production_line_id": l_id,
                "name": "Robot-Arm-01",
                "machine_type": "6-Axis Robot",
                "serial_number": "SN-ROB-001",
                "ai_fast_track_on_critical": False,
            },
        ).json()["id"]
        sync_client.post(
            f"/api/v1/machines/{m_id}/sensors",
            headers=headers,
            json={
                "name": "Wrist Vibration",
                "sensor_type": "vibration",
                "unit": "mm/s",
                "warning_threshold": 6.5,
                "critical_threshold": 7.5,
            },
        )
        dev_key = sync_client.post(
            "/api/v1/edge-devices",
            headers=headers,
            json={"machine_id": m_id, "name": "ESP32-ROB-01", "device_type": "esp32"},
        ).json()["api_key"]

        with sync_client.websocket_connect(f"/ws/machines/{m_id}") as ws:
            ingest = sync_client.post(
                "/api/v1/telemetry/ingest",
                headers={"X-Device-API-Key": dev_key},
                json={"readings": [{"sensor_type": "vibration", "value": 8.5}]},
            )
            assert ingest.status_code == 202
            msg = ws.receive_json()
            assert msg["event"] == "telemetry_update"
            assert msg["machine_id"] == m_id
            assert msg["machine_status"] == "critical"
            assert msg["readings"][0]["value"] == 8.5
