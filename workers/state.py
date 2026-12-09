"""PostgreSQL state and fencing for prediction execution."""

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from time import perf_counter
from uuid import uuid4
import logging

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from audio.prediction import run_prediction
from audio.preprocessing import AudioError
from backend.config import DEFAULT_PREDICTION_TIMEOUT_SECONDS, Settings
from backend.database import create_database_engine
from backend.models import AudioAnalysis, PredictionJob

MAX_ATTEMPTS = 3
DISPATCH_AGAIN_SECONDS = 300
logger = logging.getLogger(__name__)


class LeaseLost(Exception):
    """The run no longer owns the right to publish a result."""


@lru_cache(maxsize=1)
def worker_database():
    settings = Settings()
    engine = create_database_engine(settings)
    if engine is None:
        raise RuntimeError("Configure PostgreSQL before starting prediction workers")
    return settings, sessionmaker(bind=engine)


def claim(factory, job_id, *, lease_seconds=DEFAULT_PREDICTION_TIMEOUT_SECONDS + 60):
    now = datetime.now(UTC)
    run_id = uuid4()
    with factory.begin() as db:
        job = db.execute(update(PredictionJob).where(
            PredictionJob.id == job_id, PredictionJob.status == "queued",
            PredictionJob.available_at <= now, PredictionJob.attempt < MAX_ATTEMPTS,
        ).values(
            status="processing", stage="decoding", run_id=run_id,
            started_at=now, lease_until=now + timedelta(seconds=lease_seconds),
            attempt=PredictionJob.attempt + 1,
        ).returning(PredictionJob.analysis_id, PredictionJob.top_k)).one_or_none()
        if job is None:
            return None
        analysis = db.get(AudioAnalysis, job.analysis_id)
        return analysis.id, analysis.format, job.top_k, run_id


def record_stage(factory, job_id, run_id, stage):
    with factory.begin() as db:
        updated = db.execute(update(PredictionJob).where(
            PredictionJob.id == job_id, PredictionJob.run_id == run_id,
            PredictionJob.status == "processing", PredictionJob.lease_until > datetime.now(UTC),
        ).values(stage=stage))
        if not updated.rowcount:
            raise LeaseLost()


def transition_failure(job, analysis, now, error, *, retry, processing_ms=None):
    job.run_id = None
    job.lease_until = None
    if retry and job.attempt < MAX_ATTEMPTS:
        job.status = "queued"
        job.stage = "retry_wait"
        job.available_at = now + timedelta(seconds=5 * 2 ** (job.attempt - 1))
        job.published_at = None
        job.error = None
        return
    job.status = job.stage = "failed"
    job.error = error
    job.finished_at = now
    job.processing_ms = processing_ms
    analysis.prediction_failed_at = now


def finish(factory, analysis_id, job_id, run_id, result=None, *, error=None, retry=False, processing_ms=None):
    now = datetime.now(UTC)
    with factory.begin() as db:
        # Use the same lock order as delete, enqueue, and recovery.
        analysis = db.get(AudioAnalysis, analysis_id, with_for_update=True)
        if analysis is None:
            return
        job = db.scalar(select(PredictionJob).where(
            PredictionJob.id == job_id, PredictionJob.run_id == run_id,
            PredictionJob.status == "processing", PredictionJob.lease_until > now,
        ).with_for_update())
        if job is None:
            return
        if result is None:
            transition_failure(job, analysis, now, error, retry=retry, processing_ms=processing_ms)
            return
        analysis.prediction = result
        analysis.predicted_at = now
        analysis.prediction_failed_at = None
        job.status = job.stage = "completed"
        job.run_id = job.lease_until = job.error = None
        job.finished_at = now
        job.processing_ms = result["processing_ms"]


def recover_interrupted(factory):
    now = datetime.now(UTC)
    expired = (
        PredictionJob.status == "processing", PredictionJob.lease_until <= now,
    )
    with factory() as db:
        candidates = db.execute(select(PredictionJob.id, PredictionJob.analysis_id)
                                .where(*expired).order_by(PredictionJob.lease_until).limit(100)).all()
    for job_id, analysis_id in candidates:
        with factory.begin() as db:
            analysis = db.get(AudioAnalysis, analysis_id, with_for_update=True)
            if analysis is None:
                continue
            job = db.scalar(select(PredictionJob).where(PredictionJob.id == job_id, *expired).with_for_update())
            if job is not None:
                transition_failure(job, analysis, now, "The worker stopped before analysis finished.", retry=True)


def execute_job(factory, storage_dir, job_id, *, settings=None):
    lease_seconds = (settings.worker_hard_timeout_seconds + 30 if settings is not None
                     else DEFAULT_PREDICTION_TIMEOUT_SECONDS + 60)
    claimed = claim(factory, job_id, lease_seconds=lease_seconds)
    if claimed is None:
        return
    analysis_id, format_name, top_k, run_id = claimed
    started = perf_counter()

    def stage(value):
        record_stage(factory, job_id, run_id, value)

    def fail(message, *, retry=False):
        finish(factory, analysis_id, job_id, run_id, error=message, retry=retry,
               processing_ms=(perf_counter() - started) * 1000)

    try:
        result = run_prediction(storage_dir / f"{analysis_id.hex}.audio", format_name, top_k,
                                settings=settings, stage=stage)
        stage("saving")
        finish(factory, analysis_id, job_id, run_id, result)
    except LeaseLost:
        return
    except SoftTimeLimitExceeded:
        fail("Analysis exceeded the worker time limit. Try a shorter recording.")
    except FileNotFoundError:
        fail("The uploaded audio is no longer available.")
    except AudioError as exc:
        fail(str(exc), retry=exc.status == 503)
    except (OSError, TimeoutError):
        logger.warning("Audio I/O failed for prediction job %s", job_id, exc_info=True)
        fail("Audio storage or the model is temporarily unavailable.", retry=True)
    except Exception:
        logger.exception("Prediction job %s failed", job_id)
        fail("The prediction worker could not finish this analysis.")
