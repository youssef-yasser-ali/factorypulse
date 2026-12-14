from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, verify_ai_service_key
from app.models.ai_prediction import AIAnalysisJob, AIPrediction
from app.models.asset import Machine
from app.models.user import User
from app.schemas.telemetry import (
    AIAnalysisJobResponse,
    AIPredictionPayload,
    AIPredictionResponse,
    AnalyzeNowRequest,
    AnalyzeNowResponse,
    InboundAIPredictionWebhook,
)
from app.services.ai_pipeline import (
    apply_prediction_and_alerts,
    run_machine_ai_analysis,
    spawn_background_ai_job,
)
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["AI Predictions"])


@router.post("/machines/{machine_id}/ai/analyze", response_model=AnalyzeNowResponse)
async def analyze_machine_now(
    machine_id: int,
    response: Response,
    payload: AnalyzeNowRequest | None = None,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Manual 'Analyze Now' button: package the machine's window and run AI analysis."""
    machine = await db.get(Machine, machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found")

    req = payload or AnalyzeNowRequest()
    if req.async_mode:
        now = datetime.now(timezone.utc)
        effective_minutes = req.window_minutes or machine.ai_interval_minutes
        job = AIAnalysisJob(
            machine_id=machine.id,
            trigger="manual",
            status="pending",
            window_start=now - timedelta(minutes=effective_minutes),
            window_end=now,
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)

        spawn_background_ai_job(
            machine_id=machine.id,
            trigger="manual",
            window_minutes=req.window_minutes,
            existing_job_id=job.id,
        )
        response.status_code = status.HTTP_202_ACCEPTED
        return AnalyzeNowResponse(
            job=AIAnalysisJobResponse.model_validate(job),
            prediction=None,
            alert_created_id=None,
        )

    job, prediction, alert = await run_machine_ai_analysis(
        db=db,
        machine_id=machine.id,
        trigger="manual",
        window_minutes=req.window_minutes,
    )
    if job.status == "failed":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI analysis job {job.id} failed: {job.error_message}",
        )
    if job.status == "running":
        response.status_code = status.HTTP_202_ACCEPTED

    return AnalyzeNowResponse(
        job=AIAnalysisJobResponse.model_validate(job),
        prediction=AIPredictionResponse.model_validate(prediction) if prediction else None,
        alert_created_id=alert.id if alert else None,
    )


@router.get("/machines/{machine_id}/ai/jobs", response_model=list[AIAnalysisJobResponse])
async def list_machine_ai_jobs(
    machine_id: int,
    limit: int = Query(default=25, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Machine, machine_id):
        raise HTTPException(status_code=404, detail="Machine not found")

    stmt = (
        select(AIAnalysisJob)
        .where(AIAnalysisJob.machine_id == machine_id)
        .order_by(AIAnalysisJob.created_at.desc(), AIAnalysisJob.id.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


@router.get("/ai/jobs/{job_id}", response_model=AIAnalysisJobResponse)
async def get_ai_job(
    job_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(AIAnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="AI analysis job not found")
    return job


@router.post(
    "/ai/predictions",
    response_model=AIPredictionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_ai_service_key)],
)
async def receive_external_ai_prediction(
    payload: InboundAIPredictionWebhook,
    db: AsyncSession = Depends(get_db),
):
    """Inbound webhook for the external AI service to push predictions asynchronously."""
    machine = await db.get(Machine, payload.machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found")

    prediction_data = AIPredictionPayload(
        anomaly_detected=payload.anomaly_detected,
        anomaly_score=payload.anomaly_score,
        health_score=payload.health_score,
        failure_risk=payload.failure_risk,
        risk_level=payload.risk_level,
        rul_hours=payload.rul_hours,
        summary=payload.summary,
        recommended_action=payload.recommended_action,
        triggered_sensor=payload.triggered_sensor,
        triggered_value=payload.triggered_value,
        raw_payload=payload.raw_payload,
    )
    prediction, created_alert = await apply_prediction_and_alerts(
        db=db,
        machine=machine,
        prediction_payload=prediction_data,
        source=payload.source,
    )
    now = datetime.now(timezone.utc)
    machine.last_ai_run_at = now
    if machine.ai_enabled:
        machine.next_ai_run_at = now + timedelta(minutes=machine.ai_interval_minutes)

    if payload.job_id is not None:
        job = await db.get(AIAnalysisJob, payload.job_id)
        if job and job.machine_id == machine.id:
            job.status = "completed"
            job.prediction_id = prediction.id
            job.completed_at = now

    await db.commit()
    await db.refresh(prediction)

    await ws_manager.broadcast_machine_update(
        machine.id,
        {
            "event": "ai_prediction_update",
            "machine_id": machine.id,
            "machine_status": machine.status,
            "health_score": machine.health_score,
            "failure_risk": machine.failure_risk,
            "rul_hours": machine.rul_hours,
            "last_ai_run_at": machine.last_ai_run_at.isoformat() if machine.last_ai_run_at else None,
            "next_ai_run_at": machine.next_ai_run_at.isoformat() if machine.next_ai_run_at else None,
            "job_id": payload.job_id,
            "prediction": {
                "id": prediction.id,
                "anomaly_detected": prediction.anomaly_detected,
                "anomaly_score": prediction.anomaly_score,
                "risk_level": prediction.risk_level,
                "summary": prediction.summary,
            },
        },
    )

    if created_alert:
        await db.refresh(created_alert)
        await ws_manager.broadcast_alert(
            {
                "event": "alert_created",
                "alert": {
                    "id": created_alert.id,
                    "machine_id": created_alert.machine_id,
                    "title": created_alert.title,
                    "severity": created_alert.severity,
                    "source": created_alert.source,
                    "status": created_alert.status,
                    "ai_confidence": created_alert.ai_confidence,
                    "created_at": created_alert.created_at.isoformat(),
                },
            }
        )

    return prediction


@router.get("/machines/{machine_id}/predictions", response_model=list[AIPredictionResponse])
async def list_machine_predictions(
    machine_id: int,
    limit: int = Query(default=25, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Machine, machine_id):
        raise HTTPException(status_code=404, detail="Machine not found")

    stmt = (
        select(AIPrediction)
        .where(AIPrediction.machine_id == machine_id)
        .order_by(AIPrediction.created_at.desc(), AIPrediction.id.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())
