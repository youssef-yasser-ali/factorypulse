import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

import app.models  # noqa: F401
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.security import hash_api_key, hash_password
from app.models.ai_prediction import AIAnalysisJob, AIPrediction
from app.models.asset import EdgeDevice, Factory, Machine, ProductionLine, Sensor
from app.models.maintenance import Alert, WorkOrder
from app.models.telemetry import SensorReading
from app.models.user import User

DEMO_DEVICE_API_KEY = "fp_dev_demo_cnc04_esp32_key_001"
DEMO_PRESS_API_KEY = "fp_dev_demo_press02_rpi_key_002"
DEMO_CONV_API_KEY = "fp_dev_demo_conv01_esp32_key_003"


async def seed() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        existing_user = (
            await db.execute(select(User).where(User.email == "engineer@factorypulse.io"))
        ).scalar_one_or_none()
        if existing_user:
            print("Database already seeded (engineer@factorypulse.io exists). Skipping.")
            return

        now = datetime.now(timezone.utc)

        # 1. Demo Engineer
        engineer = User(
            email="engineer@factorypulse.io",
            full_name="Alex Rivera",
            password_hash=hash_password("FactoryPulse123!"),
            role="engineer",
            is_active=True,
        )
        db.add(engineer)
        await db.flush()

        # 2. Factory & Production Lines
        factory = Factory(
            name="Detroit Plant #1",
            location="Detroit, MI",
            timezone="America/Detroit",
        )
        db.add(factory)
        await db.flush()

        line_a = ProductionLine(
            factory_id=factory.id,
            name="Line A — Assembly",
            description="Automated assembly and conveyor transfer line",
        )
        line_b = ProductionLine(
            factory_id=factory.id,
            name="Line B — CNC Machining",
            description="High-precision CNC milling and hydraulic forming",
        )
        db.add_all([line_a, line_b])
        await db.flush()

        # 3. Machines
        cnc_mill = Machine(
            production_line_id=line_b.id,
            name="CNC-Mill-04",
            machine_type="5-Axis CNC Mill",
            serial_number="SN-CNC-004",
            status="critical",
            health_score=42.0,
            failure_risk=87.0,
            rul_hours=14.5,
            ai_enabled=True,
            ai_interval_minutes=1440,
            ai_fast_track_on_critical=True,
            last_ai_run_at=now - timedelta(minutes=15),
            next_ai_run_at=now + timedelta(minutes=1425),
            last_seen_at=now - timedelta(seconds=2),
        )
        hydraulic_press = Machine(
            production_line_id=line_b.id,
            name="Hydraulic-Press-02",
            machine_type="Hydraulic Forming Press",
            serial_number="SN-HYD-002",
            status="warning",
            health_score=71.0,
            failure_risk=46.0,
            rul_hours=58.0,
            ai_enabled=True,
            ai_interval_minutes=360,
            ai_fast_track_on_critical=True,
            last_ai_run_at=now - timedelta(minutes=30),
            next_ai_run_at=now + timedelta(minutes=330),
            last_seen_at=now - timedelta(seconds=5),
        )
        conveyor = Machine(
            production_line_id=line_a.id,
            name="Conveyor-Line-A",
            machine_type="Belt Conveyor",
            serial_number="SN-CNV-001",
            status="healthy",
            health_score=96.0,
            failure_risk=4.0,
            rul_hours=None,
            ai_enabled=True,
            ai_interval_minutes=1440,
            ai_fast_track_on_critical=True,
            last_ai_run_at=now - timedelta(hours=2),
            next_ai_run_at=now + timedelta(hours=22),
            last_seen_at=now - timedelta(minutes=18),
        )
        db.add_all([cnc_mill, hydraulic_press, conveyor])
        await db.flush()

        # 4. Sensors
        cnc_sensors = [
            Sensor(
                machine_id=cnc_mill.id,
                name="Spindle Vibration",
                sensor_type="vibration",
                unit="mm/s",
                min_threshold=0.0,
                max_threshold=15.0,
                warning_threshold=6.5,
                critical_threshold=7.5,
            ),
            Sensor(
                machine_id=cnc_mill.id,
                name="Spindle Temperature",
                sensor_type="temperature",
                unit="°C",
                min_threshold=15.0,
                max_threshold=110.0,
                warning_threshold=75.0,
                critical_threshold=85.0,
            ),
            Sensor(
                machine_id=cnc_mill.id,
                name="Motor Current",
                sensor_type="current",
                unit="A",
                min_threshold=0.0,
                max_threshold=35.0,
                warning_threshold=18.0,
                critical_threshold=22.0,
            ),
            Sensor(
                machine_id=cnc_mill.id,
                name="Spindle Speed",
                sensor_type="rpm",
                unit="RPM",
                min_threshold=0.0,
                max_threshold=3500.0,
                warning_threshold=2400.0,
                critical_threshold=2800.0,
            ),
        ]
        press_sensors = [
            Sensor(
                machine_id=hydraulic_press.id,
                name="Hydraulic Pressure",
                sensor_type="pressure",
                unit="bar",
                min_threshold=0.0,
                max_threshold=250.0,
                warning_threshold=180.0,
                critical_threshold=210.0,
            ),
            Sensor(
                machine_id=hydraulic_press.id,
                name="Oil Temperature",
                sensor_type="temperature",
                unit="°C",
                min_threshold=20.0,
                max_threshold=100.0,
                warning_threshold=70.0,
                critical_threshold=82.0,
            ),
        ]
        conv_sensors = [
            Sensor(
                machine_id=conveyor.id,
                name="Drive Vibration",
                sensor_type="vibration",
                unit="mm/s",
                min_threshold=0.0,
                max_threshold=12.0,
                warning_threshold=6.0,
                critical_threshold=8.0,
            ),
        ]
        db.add_all(cnc_sensors + press_sensors + conv_sensors)
        await db.flush()

        # 5. Edge Devices
        esp_cnc = EdgeDevice(
            machine_id=cnc_mill.id,
            name="ESP32-CNC-04",
            device_type="esp32",
            mqtt_topic=f"factory/{factory.id}/machine/{cnc_mill.id}/telemetry",
            api_key_prefix=DEMO_DEVICE_API_KEY[:14],
            api_key_hash=hash_api_key(DEMO_DEVICE_API_KEY),
            status="online",
            last_heartbeat_at=now - timedelta(seconds=2),
        )
        rpi_press = EdgeDevice(
            machine_id=hydraulic_press.id,
            name="RPi4-Press-02",
            device_type="raspberry_pi",
            mqtt_topic=f"factory/{factory.id}/machine/{hydraulic_press.id}/telemetry",
            api_key_prefix=DEMO_PRESS_API_KEY[:14],
            api_key_hash=hash_api_key(DEMO_PRESS_API_KEY),
            status="online",
            last_heartbeat_at=now - timedelta(seconds=5),
        )
        esp_conv = EdgeDevice(
            machine_id=conveyor.id,
            name="ESP32-Conv-01",
            device_type="esp32",
            mqtt_topic=f"factory/{factory.id}/machine/{conveyor.id}/telemetry",
            api_key_prefix=DEMO_CONV_API_KEY[:14],
            api_key_hash=hash_api_key(DEMO_CONV_API_KEY),
            status="offline",
            last_heartbeat_at=now - timedelta(minutes=18),
        )
        db.add_all([esp_cnc, rpi_press, esp_conv])
        await db.flush()

        # 6. Historical Telemetry (last 60 minutes)
        vib_series = [3.1, 3.2, 3.4, 3.9, 4.6, 5.8, 6.9, 7.6, 8.1, 8.4]
        temp_series = [64.0, 65.5, 67.0, 69.2, 72.1, 75.4, 78.8, 81.2, 83.0, 84.2]
        curr_series = [14.1, 14.3, 14.8, 15.4, 16.2, 17.1, 18.0, 18.7, 19.2, 19.6]
        rpm_series = [1440, 1438, 1435, 1432, 1430, 1428, 1426, 1424, 1422, 1420]

        for idx in range(10):
            ts = now - timedelta(minutes=(9 - idx) * 6)
            db.add_all(
                [
                    SensorReading(
                        machine_id=cnc_mill.id,
                        sensor_id=cnc_sensors[0].id,
                        edge_device_id=esp_cnc.id,
                        metric_name="vibration",
                        value=vib_series[idx],
                        unit="mm/s",
                        recorded_at=ts,
                    ),
                    SensorReading(
                        machine_id=cnc_mill.id,
                        sensor_id=cnc_sensors[1].id,
                        edge_device_id=esp_cnc.id,
                        metric_name="temperature",
                        value=temp_series[idx],
                        unit="°C",
                        recorded_at=ts,
                    ),
                    SensorReading(
                        machine_id=cnc_mill.id,
                        sensor_id=cnc_sensors[2].id,
                        edge_device_id=esp_cnc.id,
                        metric_name="current",
                        value=curr_series[idx],
                        unit="A",
                        recorded_at=ts,
                    ),
                    SensorReading(
                        machine_id=cnc_mill.id,
                        sensor_id=cnc_sensors[3].id,
                        edge_device_id=esp_cnc.id,
                        metric_name="rpm",
                        value=float(rpm_series[idx]),
                        unit="RPM",
                        recorded_at=ts,
                    ),
                ]
            )

        db.add_all(
            [
                SensorReading(
                    machine_id=hydraulic_press.id,
                    sensor_id=press_sensors[0].id,
                    edge_device_id=rpi_press.id,
                    metric_name="pressure",
                    value=186.4,
                    unit="bar",
                    recorded_at=now - timedelta(minutes=1),
                ),
                SensorReading(
                    machine_id=conveyor.id,
                    sensor_id=conv_sensors[0].id,
                    edge_device_id=esp_conv.id,
                    metric_name="vibration",
                    value=2.1,
                    unit="mm/s",
                    recorded_at=now - timedelta(minutes=18),
                ),
            ]
        )

        # 7. AI Predictions
        pred_cnc = AIPrediction(
            machine_id=cnc_mill.id,
            source="mock",
            anomaly_detected=True,
            anomaly_score=0.94,
            health_score=42.0,
            failure_risk=87.0,
            risk_level="critical",
            rul_hours=14.5,
            summary="Spindle bearing vibration spike (8.4 mm/s) coupled with rising thermal load (84.2 °C).",
            recommended_action="Inspect spindle bearing & lubricate within 12 hours.",
            raw_payload={"mode": "mock", "confidence": 0.94},
        )
        pred_press = AIPrediction(
            machine_id=hydraulic_press.id,
            source="mock",
            anomaly_detected=True,
            anomaly_score=0.72,
            health_score=71.0,
            failure_risk=46.0,
            risk_level="high",
            rul_hours=58.0,
            summary="Hydraulic line pressure trending above nominal warning limit (186.4 bar).",
            recommended_action="Inspect relief valve calibration during next shift change.",
            raw_payload={"mode": "mock", "confidence": 0.72},
        )
        db.add_all([pred_cnc, pred_press])
        await db.flush()

        # Seeded AI Analysis Jobs
        db.add_all(
            [
                AIAnalysisJob(
                    machine_id=cnc_mill.id,
                    trigger="scheduled",
                    status="completed",
                    window_start=now - timedelta(hours=24),
                    window_end=now - timedelta(minutes=15),
                    readings_count=40,
                    prediction_id=pred_cnc.id,
                    started_at=now - timedelta(minutes=15, seconds=2),
                    completed_at=now - timedelta(minutes=15),
                ),
                AIAnalysisJob(
                    machine_id=hydraulic_press.id,
                    trigger="manual",
                    status="completed",
                    window_start=now - timedelta(hours=6),
                    window_end=now - timedelta(minutes=30),
                    readings_count=12,
                    prediction_id=pred_press.id,
                    started_at=now - timedelta(minutes=30, seconds=1),
                    completed_at=now - timedelta(minutes=30),
                ),
            ]
        )

        # 8. Alerts
        alert_cnc = Alert(
            machine_id=cnc_mill.id,
            prediction_id=pred_cnc.id,
            title="Spindle Bearing Vibration Spike",
            message="Vibration exceeded critical 7.5 mm/s threshold (8.4 mm/s) with 94% AI anomaly confidence.",
            severity="critical",
            source="ai",
            status="open",
            triggered_sensor="vibration",
            triggered_value=8.4,
            ai_confidence=94.0,
        )
        alert_press = Alert(
            machine_id=hydraulic_press.id,
            prediction_id=pred_press.id,
            title="Hydraulic Pressure Drift",
            message="Operating pressure sustained at 186.4 bar above 180 bar warning bound.",
            severity="warning",
            source="ai",
            status="open",
            triggered_sensor="pressure",
            triggered_value=186.4,
            ai_confidence=88.0,
        )
        db.add_all([alert_cnc, alert_press])
        await db.flush()

        # 9. Work Orders
        wo_1 = WorkOrder(
            code="WO-1042",
            machine_id=cnc_mill.id,
            alert_id=alert_cnc.id,
            title="Replace Spindle Bearing & Lubricate",
            description="Triggered by ALT-1: High-frequency vibration and thermal rise on CNC-Mill-04.",
            priority="critical",
            status="in_progress",
            assigned_to=engineer.id,
            due_date=now + timedelta(hours=6),
        )
        wo_2 = WorkOrder(
            code="WO-1039",
            machine_id=hydraulic_press.id,
            alert_id=alert_press.id,
            title="Inspect Hydraulic Relief Valve",
            description="Check pressure relief manifold and seal wear.",
            priority="high",
            status="open",
            assigned_to=engineer.id,
            due_date=now + timedelta(days=1),
        )
        db.add_all([wo_1, wo_2])
        await db.commit()

        print("FactoryPulse database seeded successfully!")
        print("  Demo Engineer : engineer@factorypulse.io / FactoryPulse123!")
        print(f"  CNC-Mill-04 ID: {cnc_mill.id}")
        print(f"  ESP32 API Key : {DEMO_DEVICE_API_KEY}")
        print(f"  MQTT Topic    : {esp_cnc.mqtt_topic}")


if __name__ == "__main__":
    asyncio.run(seed())
