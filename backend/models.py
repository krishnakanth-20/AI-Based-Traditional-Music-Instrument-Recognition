from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import JSON, BigInteger, CheckConstraint, DateTime, Float, ForeignKey, Index, String, false, func, text, true
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class Role(StrEnum):
    ADMIN = "admin"
    CONTRIBUTOR = "contributor"
    USER = "user"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'contributor', 'user')", name="ck_users_role"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), server_default="user")
    is_active: Mapped[bool] = mapped_column(server_default=true())
    is_verified: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_id: Mapped[UUID] = mapped_column(default=uuid4)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    revoked: Mapped[bool] = mapped_column(server_default=false())


class AccountToken(Base):
    __tablename__ = "account_tokens"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(20), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[int] = mapped_column(BigInteger)


class AudioAnalysis(Base):
    __tablename__ = "audio_analyses"
    __table_args__ = (Index("ix_audio_analyses_owner_created", "owner_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    format: Mapped[str] = mapped_column(String(12))
    size_bytes: Mapped[int]
    duration_seconds: Mapped[float] = mapped_column(Float)
    upload_processing_ms: Mapped[float] = mapped_column(Float)
    preview: Mapped[dict] = mapped_column(JSON)
    prediction: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    predicted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    prediction_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


LIVE_JOB = text("status IN ('queued', 'processing')")


class PredictionJob(Base):
    __tablename__ = "prediction_jobs"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'processing', 'completed', 'failed')", name="ck_prediction_job_status"),
        Index("uq_prediction_jobs_live_analysis", "analysis_id", unique=True,
              postgresql_where=LIVE_JOB, sqlite_where=LIVE_JOB),
        Index("ix_prediction_jobs_analysis_created", "analysis_id", "created_at", "id"),
        Index("ix_prediction_jobs_dispatch", "status", "available_at", "published_at"),
        Index("ix_prediction_jobs_recovery", "status", "lease_until"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    analysis_id: Mapped[UUID] = mapped_column(ForeignKey("audio_analyses.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(12), server_default="queued")
    stage: Mapped[str] = mapped_column(String(20), server_default="waiting")
    attempt: Mapped[int] = mapped_column(server_default="0")
    top_k: Mapped[int]
    error: Mapped[str | None] = mapped_column(String(255))
    run_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_ms: Mapped[float | None] = mapped_column(Float)


class Instrument(Base):
    __tablename__ = "instruments"

    slug: Mapped[str] = mapped_column(String(32), primary_key=True)
    family: Mapped[str] = mapped_column(String(20))
    sources: Mapped[list] = mapped_column(JSON)
    image: Mapped[dict | None] = mapped_column(JSON)


class InstrumentTranslation(Base):
    __tablename__ = "instrument_translations"

    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.slug", ondelete="CASCADE"), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    content: Mapped[dict] = mapped_column(JSON)


class InstrumentSample(Base):
    __tablename__ = "instrument_samples"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.slug", ondelete="CASCADE"), index=True)
    credit: Mapped[dict] = mapped_column(JSON)


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.slug", ondelete="CASCADE"))
    sample_id: Mapped[str | None] = mapped_column(ForeignKey("instrument_samples.id", ondelete="SET NULL"))
    distractors: Mapped[list] = mapped_column(JSON)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (Index("ix_quiz_attempts_owner_created", "owner_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(String(2))
    questions: Mapped[list] = mapped_column(JSON)
    answers: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    score: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DatasetSubmission(Base):
    __tablename__ = "dataset_submissions"
    __table_args__ = (
        CheckConstraint("recording_type IN ('solo', 'ensemble')", name="ck_dataset_recording_type"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_dataset_status"),
        Index("ix_dataset_owner_created", "owner_id", "created_at", "id"),
        Index("ix_dataset_status_created", "status", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    instrument: Mapped[str] = mapped_column(String(32))
    recording_type: Mapped[str] = mapped_column(String(12))
    source_url: Mapped[str] = mapped_column(String(2083))
    artist: Mapped[str] = mapped_column(String(160))
    license: Mapped[str] = mapped_column(String(24))
    description: Mapped[str] = mapped_column(String(2000))
    filename: Mapped[str] = mapped_column(String(255))
    format: Mapped[str] = mapped_column(String(12))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    size_bytes: Mapped[int]
    duration_seconds: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(12), server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DatasetReview(Base):
    __tablename__ = "dataset_reviews"
    __table_args__ = (
        CheckConstraint("decision IN ('approved', 'rejected')", name="ck_dataset_review_decision"),
        CheckConstraint(
            "decision <> 'approved' OR (license_verified AND attribution_verified)",
            name="ck_dataset_review_verification",
        ),
    )

    # A final review is immutable. A primary key prevents two terminal reviews.
    submission_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_submissions.id", ondelete="CASCADE"), primary_key=True
    )
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    decision: Mapped[str] = mapped_column(String(12))
    license_verified: Mapped[bool]
    attribution_verified: Mapped[bool]
    feedback: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdminAuditEvent(Base):
    __tablename__ = "admin_audit_events"
    __table_args__ = (Index("ix_admin_audit_created", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[UUID | None]
    details: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        CheckConstraint("stage IN ('active', 'candidate', 'retired')", name="ck_model_version_stage"),
        CheckConstraint("threshold > 0 AND threshold <= 1", name="ck_model_version_threshold"),
    )

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    model_name: Mapped[str] = mapped_column(String(150))
    architecture: Mapped[str] = mapped_column(String(60))
    checkpoint_revision: Mapped[str] = mapped_column(String(128))
    threshold: Mapped[float] = mapped_column(Float)
    stage: Mapped[str] = mapped_column(String(12))
    supported_instruments: Mapped[list] = mapped_column(JSON)
    unsupported_instruments: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
