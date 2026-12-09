"""Celery broker configuration and the prediction worker entry point."""

from functools import lru_cache
from uuid import UUID

from celery import Celery

from backend.config import Settings
from workers.state import execute_job, worker_database

TASK_NAME = "raga.predict_audio"


def build_celery(settings):
    broker = settings.redis_url.get_secret_value()
    app = Celery("raga", broker=broker or "memory://")
    app.conf.update(
        task_default_queue=f"{settings.queue_namespace}.predictions",
        task_serializer="json", accept_content=["json"], task_ignore_result=True,
        task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1,
        worker_concurrency=1, task_soft_time_limit=settings.audio_prediction_timeout_seconds,
        task_time_limit=settings.worker_hard_timeout_seconds, broker_connection_retry_on_startup=True,
        broker_connection_timeout=2, broker_pool_limit=0, task_publish_retry=False,
        broker_transport_options={
            "visibility_timeout": settings.worker_hard_timeout_seconds + 60,
            "socket_connect_timeout": 2, "socket_timeout": 2,
            "global_keyprefix": settings.queue_namespace + ":broker:",
        },
    )

    @app.task(name=TASK_NAME, shared=False)
    def predict_audio(job_id):
        settings, factory = worker_database()
        execute_job(factory, settings.audio_storage_dir, UUID(job_id), settings=settings)

    return app


@lru_cache(maxsize=1)
def configured_celery():
    """CLI factory with explicit infrastructure validation."""
    settings = Settings()
    if not settings.background_predictions or not settings.redis_url.get_secret_value():
        raise RuntimeError("Set BACKGROUND_PREDICTIONS=true and REDIS_URL to start the worker")
    return build_celery(settings)
