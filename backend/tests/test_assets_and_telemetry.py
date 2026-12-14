import pytest
from httpx import AsyncClient

from app.services.ai_pipeline import wait_for_pending_ai_jobs


@pytest.mark.asyncio
async def test_asset_hierarchy_key_rotation_and_two_tier_ingest(
    client: AsyncClient, auth_headers: dict[str, str]
):
    # 1. Create Factory -> Line -> Machine (with custom 1d = 1440m AI schedule) -> Sensors -> EdgeDevice
    f_resp = await client.post(
        "/api/v1/factories",
        headers=auth_headers,
        json={"name": "Austin Gigafactory", "location": "Austin, TX", "timezone": "America/Chicago"},
    )
    assert f_resp.status_code == 201
    factory_id = f_resp.json()["id"]

    l_resp = await client.post(
        "/api/v1/production-lines",
        headers=auth_headers,
        json={"factory_id": factory_id, "name": "Line C", "description": "Stamping"},
    )
    assert l_resp.status_code == 201
    line_id = l_resp.json()["id"]

    m_resp = await client.post(
        "/api/v1/machines",
        headers=auth_headers,
        json={
            "production_line_id": line_id,
            "name": "Stamper-09",
            "machine_type": "Hydraulic Press",
            "serial_number": "SN-STP-009",
            "ai_enabled": True,
            "ai_interval_minutes": 1440,
            "ai_fast_track_on_critical": True,
        },
    )
    assert m_resp.status_code == 201
    machine_data = m_resp.json()
    machine_id = machine_data["id"]
    assert machine_data["ai_interval_minutes"] == 1440
    assert machine_data["next_ai_run_at"] is not None

    # Edit schedule to 360 minutes (6h) and verify next_ai_run_at updates
    patch_m = await client.patch(
        f"/api/v1/machines/{machine_id}",
        headers=auth_headers,
        json={"ai_interval_minutes": 360},
    )
    assert patch_m.status_code == 200
    assert patch_m.json()["ai_interval_minutes"] == 360
    assert patch_m.json()["next_ai_run_at"] != machine_data["next_ai_run_at"]

    s_vib = await client.post(
        f"/api/v1/machines/{machine_id}/sensors",
        headers=auth_headers,
        json={
            "name": "Frame Vibration",
            "sensor_type": "vibration",
            "unit": "mm/s",
            "warning_threshold": 6.5,
            "critical_threshold": 7.5,
        },
    )
    assert s_vib.status_code == 201

    s_temp = await client.post(
        f"/api/v1/machines/{machine_id}/sensors",
        headers=auth_headers,
        json={
            "name": "Motor Temp",
            "sensor_type": "temperature",
            "unit": "°C",
            "warning_threshold": 75.0,
            "critical_threshold": 85.0,
        },
    )
    assert s_temp.status_code == 201

    dev_resp = await client.post(
        "/api/v1/edge-devices",
        headers=auth_headers,
        json={"machine_id": machine_id, "name": "ESP32-STP-09", "device_type": "esp32"},
    )
    assert dev_resp.status_code == 201
    dev_data = dev_resp.json()
    old_api_key = dev_data["api_key"]
    device_id = dev_data["id"]
    assert old_api_key.startswith("fp_dev_")
    assert dev_data["mqtt_topic"] == f"factory/{factory_id}/machine/{machine_id}/telemetry"

    # 2. Rotate key and verify old key fails while new key succeeds
    rot_resp = await client.post(
        f"/api/v1/edge-devices/{device_id}/rotate-key", headers=auth_headers
    )
    assert rot_resp.status_code == 200
    new_api_key = rot_resp.json()["api_key"]
    assert new_api_key != old_api_key

    bad_ingest = await client.post(
        "/api/v1/telemetry/ingest",
        headers={"X-Device-API-Key": old_api_key},
        json={"readings": [{"sensor_type": "vibration", "value": 2.4}]},
    )
    assert bad_ingest.status_code == 401

    # 3. Nominal telemetry ingest: fast storage, NO sync AI job, NO alert
    ok_ingest = await client.post(
        "/api/v1/telemetry/ingest",
        headers={"X-Device-API-Key": new_api_key},
        json={
            "readings": [
                {"sensor_type": "vibration", "value": 2.4},
                {"sensor_type": "temperature", "value": 60.0},
            ]
        },
    )
    assert ok_ingest.status_code == 202
    ok_data = ok_ingest.json()
    assert ok_data["ingested_count"] == 2
    assert ok_data["threshold_alert_id"] is None
    assert ok_data["ai_fast_track_triggered"] is False

    jobs_before = await client.get(f"/api/v1/machines/{machine_id}/ai/jobs", headers=auth_headers)
    assert jobs_before.status_code == 200
    assert len(jobs_before.json()) == 0

    # 4. Critical spike triggers instant Tier-1 threshold alert + background AI fast-track
    crit_ingest = await client.post(
        "/api/v1/telemetry/ingest",
        headers={"X-Device-API-Key": new_api_key},
        json={
            "readings": [
                {"sensor_type": "vibration", "value": 8.6},
                {"sensor_type": "temperature", "value": 88.0},
            ]
        },
    )
    assert crit_ingest.status_code == 202
    crit_data = crit_ingest.json()
    assert crit_data["threshold_alert_id"] is not None
    assert crit_data["ai_fast_track_triggered"] is True

    # Wait for spawned fast-track background job to finish
    await wait_for_pending_ai_jobs()

    # 5. Deduplication cooldown: immediate second spike creates NO duplicate threshold alert or fast-track
    crit_ingest_2 = await client.post(
        "/api/v1/telemetry/ingest",
        headers={"X-Device-API-Key": new_api_key},
        json={"readings": [{"sensor_type": "vibration", "value": 8.9}]},
    )
    assert crit_ingest_2.status_code == 202
    assert crit_ingest_2.json()["threshold_alert_id"] is None
    assert crit_ingest_2.json()["ai_fast_track_triggered"] is False

    # 6. Verify machine detail, AI job history (fast-track), and telemetry series
    detail = await client.get(f"/api/v1/machines/{machine_id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["status"] == "critical"
    assert detail.json()["open_alerts_count"] >= 1
    assert len(detail.json()["latest_readings"]) == 2
    assert detail.json()["last_ai_run_at"] is not None

    jobs_after = await client.get(f"/api/v1/machines/{machine_id}/ai/jobs", headers=auth_headers)
    assert jobs_after.status_code == 200
    assert len(jobs_after.json()) == 1
    assert jobs_after.json()[0]["trigger"] == "threshold_fast_track"
    assert jobs_after.json()[0]["status"] == "completed"

    series = await client.get(
        f"/api/v1/machines/{machine_id}/telemetry?range=1h", headers=auth_headers
    )
    assert series.status_code == 200
    assert len(series.json()["readings"]) == 5
