"""Celery CLI entry point."""

from workers.celery_app import configured_celery

app = configured_celery()
