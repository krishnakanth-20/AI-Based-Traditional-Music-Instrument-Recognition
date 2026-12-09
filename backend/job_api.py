"""Owner and administrator views of persistent prediction jobs."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from redis import RedisError
from kombu.exceptions import OperationalError
from sqlalchemy import func, select

from backend.admin import AdminUser, lock_admin_changes
from backend.auth import DatabaseSession, current_user
from backend.models import AdminAuditEvent, AudioAnalysis, PredictionJob, Role, User
from workers.celery_app import build_celery
from workers.state import MAX_ATTEMPTS

router = APIRouter(prefix="/api", tags=["prediction jobs"])
Owner = Annotated[User, Depends(current_user)]
LIVE_STATES = ("queued", "processing")


class JobStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    analysis_id: UUID
    status: Literal["queued", "processing", "completed", "failed"]
    stage: str
    attempt: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    processing_ms: float | None
    max_attempts: int = MAX_ATTEMPTS


def latest_job(db, analysis_id, *, active_only=False):
    query = select(PredictionJob).where(PredictionJob.analysis_id == analysis_id)
    if active_only:
        query = query.where(PredictionJob.status.in_(LIVE_STATES))
    return db.scalar(query.order_by(PredictionJob.created_at.desc(), PredictionJob.id.desc()).limit(1))


def queue_job(db, analysis, top_k):
    """Called with the analysis row locked. The partial index is a backstop."""
    job = latest_job(db, analysis.id, active_only=True)
    if job is None:
        now = datetime.now(UTC)
        job = PredictionJob(analysis_id=analysis.id, top_k=top_k, created_at=now, available_at=now)
        db.add(job)
        db.flush()
    return job


@router.get("/jobs/{job_id}", response_model=JobStatus)
def job_status(job_id: UUID, owner: Owner, db: DatabaseSession, response: Response):
    row = db.scalar(select(PredictionJob).join(AudioAnalysis).where(
        PredictionJob.id == job_id, AudioAnalysis.owner_id == owner.id,
    ))
    if row is None:
        raise HTTPException(404, "Prediction job not found")
    response.headers["Cache-Control"] = "private, no-store"
    return row


def worker_availability(request):
    settings = request.app.state.settings
    if not settings.background_predictions:
        return {"state": "disabled", "workers": []}
    try:
        request.app.state.redis.ping()
        celery = build_celery(settings)
        queues = celery.control.inspect(timeout=0.8).active_queues() or {}
    except (RedisError, OperationalError, OSError, TimeoutError):
        return {"state": "broker_unavailable", "workers": []}
    workers = sorted(
        name for name, worker_queues in queues.items()
        if any(queue["name"] == celery.conf.task_default_queue for queue in worker_queues)
    )
    return {"state": "responding" if workers else "no_response", "workers": workers}


@router.get("/admin/jobs")
def admin_jobs(request: Request, _actor: AdminUser, db: DatabaseSession):
    counts = dict.fromkeys(("queued", "processing", "completed", "failed"), 0)
    counts.update(dict(db.execute(select(PredictionJob.status, func.count())
                                  .group_by(PredictionJob.status)).all()))
    average, measured = db.execute(select(func.avg(PredictionJob.processing_ms), func.count(PredictionJob.processing_ms))
                                  .where(PredictionJob.status == "completed")).one()
    records = [
        {**JobStatus.model_validate(job).model_dump(), "filename": filename}
        for job, filename in db.execute(
            select(PredictionJob, AudioAnalysis.filename).join(AudioAnalysis)
            .order_by(PredictionJob.created_at.desc(), PredictionJob.id.desc()).limit(50)
        )
    ]
    db.rollback()
    return {
        "counts": counts, "average_processing_ms": average,
        "measured_completed_jobs": measured, "jobs": records,
        "worker_availability": worker_availability(request),
    }


@router.post("/admin/jobs/{job_id}/retry", response_model=JobStatus, status_code=202)
def retry_failed_job(job_id: UUID, request: Request, actor: AdminUser, db: DatabaseSession):
    if not request.app.state.settings.background_predictions:
        raise HTTPException(409, "Background predictions are disabled")
    try:
        request.app.state.redis.ping()
    except RedisError:
        raise HTTPException(503, "The prediction broker is unavailable") from None
    lock_admin_changes(db)
    db.refresh(actor)
    if not actor.is_active or actor.role != Role.ADMIN:
        raise HTTPException(403, "Insufficient permissions")
    failed = db.get(PredictionJob, job_id)
    if failed is None:
        raise HTTPException(404, "Prediction job not found")
    analysis = db.get(AudioAnalysis, failed.analysis_id, with_for_update=True)
    if analysis is None:
        raise HTTPException(404, "Analysis not found")
    if (analysis.prediction or {}).get("activity") is not None or failed.status != "failed":
        raise HTTPException(409, "Only failed jobs without a completed analysis can be retried")
    existing = latest_job(db, analysis.id, active_only=True)
    if existing is not None:
        return JobStatus.model_validate(existing)
    newest = latest_job(db, analysis.id)
    if newest.id != failed.id:
        raise HTTPException(409, "Retry the latest failed job for this analysis")
    new_job = queue_job(db, analysis, failed.top_k)
    result = JobStatus.model_validate(new_job)
    db.add(AdminAuditEvent(actor_id=actor.id, action="prediction.retried", target_id=failed.id,
                           details={"new_job_id": str(new_job.id)}))
    db.commit()
    return result
