"""Publish committed jobs and recover expired executions independently of workers."""

import logging
from datetime import UTC, datetime, timedelta
from time import sleep

from sqlalchemy import or_, select

from backend.models import PredictionJob
from workers.celery_app import TASK_NAME, configured_celery
from workers.state import DISPATCH_AGAIN_SECONDS, recover_interrupted, worker_database

logger = logging.getLogger(__name__)


def dispatch_one(factory, publish):
    now = datetime.now(UTC)
    with factory.begin() as db:
        job = db.scalar(select(PredictionJob).where(
            PredictionJob.status == "queued", PredictionJob.available_at <= now,
            or_(PredictionJob.published_at.is_(None),
                PredictionJob.published_at <= now - timedelta(seconds=DISPATCH_AGAIN_SECONDS)),
        ).order_by(PredictionJob.available_at, PredictionJob.id).limit(1).with_for_update(skip_locked=True))
        if job is None:
            return False
        publish(str(job.id))
        job.published_at = now
        return True


def main():
    logging.basicConfig(level=logging.INFO)
    app = configured_celery()
    _, factory = worker_database()

    def publish(job_id):
        app.send_task(TASK_NAME, args=[job_id], task_id=job_id, retry=False)

    pause = 2
    while True:
        try:
            recover_interrupted(factory)
            for _ in range(100):
                if not dispatch_one(factory, publish):
                    break
            pause = 2
        except Exception as exc:
            # Transport errors may contain a broker URL. Log the class only.
            logger.warning("Prediction dispatch will retry after %s", type(exc).__name__)
            pause = min(30, pause * 2)
        sleep(pause)


if __name__ == "__main__":
    main()
