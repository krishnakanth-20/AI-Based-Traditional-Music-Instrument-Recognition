"""Administrative analytics over saved database records."""

from datetime import UTC, datetime, time, timedelta

from fastapi import APIRouter
from sqlalchemy import JSON, column, func, select, true

from backend.admin import AdminUser
from backend.auth import DatabaseSession
from backend.dataset_api import PageOffset, PageSize
from backend.models import AdminAuditEvent, AudioAnalysis, DatasetSubmission, ModelVersion, QuizAttempt, Role, User

router = APIRouter(prefix="/api/admin", tags=["administration"])


def daily_counts(db, table, first_day, days):
    timestamp = table.created_at
    if db.get_bind().dialect.name == "postgresql":
        timestamp = func.timezone("UTC", timestamp)
    day = func.date(timestamp)
    start = datetime.combine(first_day, time.min, tzinfo=UTC)
    end = start + timedelta(days=days)
    records = {str(date): total for date, total in db.execute(
        select(day, func.count()).select_from(table)
        .where(table.created_at >= start, table.created_at < end).group_by(day)
    )}
    dates = [(first_day + timedelta(days=index)).isoformat() for index in range(days)]
    return [{"date": key, "count": records.get(key, 0)} for key in dates]


def detection_counts(db):
    instruments = AudioAnalysis.prediction["instruments"]
    expand = func.json_array_elements if db.get_bind().dialect.name == "postgresql" else func.json_each
    items = expand(instruments).table_valued(column("value", JSON))
    name = items.c.value["instrument"].as_string()
    return [{"instrument": label, "count": total} for label, total in db.execute(
        select(name, func.count(func.distinct(AudioAnalysis.id))).select_from(AudioAnalysis)
        .join(items, true()).where(name.is_not(None)).group_by(name).order_by(name)
    )]


def processing_metrics(db, *conditions):
    column = AudioAnalysis.prediction["processing_ms"].as_float()
    timed, mean = db.execute(select(func.count(column), func.avg(column)).where(*conditions)).one()
    return {"timed_predictions": timed, "average_processing_ms": mean}


@router.get("/overview")
def admin_overview(_actor: AdminUser, db: DatabaseSession):
    total_users, active, contributors = db.execute(select(
        func.count(User.id), func.count(User.id).filter(User.is_active.is_(True)),
        func.count(User.id).filter(User.role == Role.CONTRIBUTOR),
    )).one()
    saved = AudioAnalysis.prediction.is_not(None)
    status = AudioAnalysis.prediction["status"].as_string()
    total, complete, failed, detected, unknown = db.execute(select(
        func.count(AudioAnalysis.id), func.count().filter(saved),
        func.count().filter(~saved, AudioAnalysis.prediction_failed_at.is_not(None)),
        func.count().filter(status == "detected"), func.count().filter(status == "unknown"),
    )).one()
    classes = {}
    for instrument, review_status, count in db.execute(select(
        DatasetSubmission.instrument, DatasetSubmission.status, func.count(),
    ).group_by(DatasetSubmission.instrument, DatasetSubmission.status).order_by(DatasetSubmission.instrument)):
        classes.setdefault(instrument, {"pending": 0, "approved": 0, "rejected": 0})[review_status] = count
    first_day = datetime.now(UTC).date() - timedelta(days=29)
    return {
        "total_users": total_users, "active_users": active, "contributors": contributors,
        "total_analyses": total, "detected_predictions": detected, "unknown_predictions": unknown,
        "quiz_attempts": db.scalar(select(func.count(QuizAttempt.id))),
        "dataset_submissions": sum(sum(counts.values()) for counts in classes.values()),
        **processing_metrics(db, saved),
        "processing": {"completed": complete, "pending": total - complete - failed, "failed": failed},
        "daily_analyses": daily_counts(db, AudioAnalysis, first_day, 30),
        "daily_registrations": daily_counts(db, User, first_day, 30),
        "detections": detection_counts(db),
        "dataset_classes": [{"instrument": name, **counts} for name, counts in classes.items()],
    }


@router.get("/models")
def model_registry(_actor: AdminUser, db: DatabaseSession):
    return [
        {
            **{field: getattr(row, field) for field in (
                "version", "model_name", "architecture", "checkpoint_revision", "threshold",
                "stage", "supported_instruments", "unsupported_instruments", "created_at",
            )},
            "metrics": processing_metrics(
                db, AudioAnalysis.prediction["model"].as_string() == row.model_name,
                AudioAnalysis.prediction["revision"].as_string() == row.checkpoint_revision,
            ),
        }
        for row in db.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc(), ModelVersion.version))
    ]


@router.get("/audit")
def audit_log(_actor: AdminUser, db: DatabaseSession, limit: PageSize = 20, offset: PageOffset = 0):
    query = select(AdminAuditEvent, User.full_name).join(User, User.id == AdminAuditEvent.actor_id)
    return [
        {"id": row.id, "actor_id": row.actor_id, "actor_name": name, "action": row.action,
         "target_id": row.target_id, "details": row.details, "created_at": row.created_at}
        for row, name in db.execute(
            query.order_by(AdminAuditEvent.created_at.desc(), AdminAuditEvent.id.desc()).limit(limit).offset(offset)
        )
    ]
