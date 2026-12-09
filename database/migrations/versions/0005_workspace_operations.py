"""Add contributor submissions, admin audit, and the deployed model registry."""

from alembic import op
import sqlalchemy as sa

revision = "0005_workspace_operations"
down_revision = "0004_learning_quiz"
branch_labels = None
depends_on = None


def created_at():
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade():
    op.add_column("audio_analyses", sa.Column("prediction_failed_at", sa.DateTime(timezone=True)))
    op.create_table(
        "dataset_submissions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("instrument", sa.String(32), nullable=False),
        sa.Column("recording_type", sa.String(12), nullable=False),
        sa.Column("source_url", sa.String(2083), nullable=False),
        sa.Column("artist", sa.String(160), nullable=False),
        sa.Column("license", sa.String(24), nullable=False),
        sa.Column("description", sa.String(2000), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("format", sa.String(12), nullable=False),
        sa.Column("sha256", sa.String(64), unique=True, nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=False),
        sa.Column("status", sa.String(12), server_default="pending", nullable=False),
        created_at(),
        sa.CheckConstraint("recording_type IN ('solo', 'ensemble')", name="ck_dataset_recording_type"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_dataset_status"),
    )
    op.create_index("ix_dataset_owner_created", "dataset_submissions", ["owner_id", "created_at", "id"])
    op.create_index("ix_dataset_status_created", "dataset_submissions", ["status", "created_at", "id"])
    op.create_table(
        "dataset_reviews",
        sa.Column("submission_id", sa.Uuid(), sa.ForeignKey("dataset_submissions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("reviewer_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("decision", sa.String(12), nullable=False),
        sa.Column("license_verified", sa.Boolean(), nullable=False),
        sa.Column("attribution_verified", sa.Boolean(), nullable=False),
        sa.Column("feedback", sa.String(2000), nullable=False),
        created_at(),
        sa.CheckConstraint("decision IN ('approved', 'rejected')", name="ck_dataset_review_decision"),
        sa.CheckConstraint("decision <> 'approved' OR (license_verified AND attribution_verified)",
                           name="ck_dataset_review_verification"),
    )
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("target_id", sa.Uuid()),
        sa.Column("details", sa.JSON(), nullable=False),
        created_at(),
    )
    op.create_index("ix_admin_audit_created", "admin_audit_events", ["created_at", "id"])
    registry = op.create_table(
        "model_versions",
        sa.Column("version", sa.String(32), primary_key=True),
        sa.Column("model_name", sa.String(150), nullable=False),
        sa.Column("architecture", sa.String(60), nullable=False),
        sa.Column("checkpoint_revision", sa.String(128), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("stage", sa.String(12), nullable=False),
        sa.Column("supported_instruments", sa.JSON(), nullable=False),
        sa.Column("unsupported_instruments", sa.JSON(), nullable=False),
        created_at(),
        sa.CheckConstraint("stage IN ('active', 'candidate', 'retired')", name="ck_model_version_stage"),
        sa.CheckConstraint("threshold > 0 AND threshold <= 1", name="ck_model_version_threshold"),
    )
    # Seed the actual deployed checkpoint. JSON literals also work in offline SQL.
    op.bulk_insert(registry, [{
        "version": "ast-audioset-1",
        "model_name": "bookbot/distil-ast-audioset",
        "architecture": "Distilled AST",
        "checkpoint_revision": "ee34abb1b013c2692980a7805eaa90750537055e",
        "threshold": 0.5,
        "stage": "active",
        "supported_instruments": op.inline_literal('["sitar","tabla","violin"]'),
        "unsupported_instruments": op.inline_literal(
            '["veena","sarod","bansuri","mridangam","harmonium","tanpura","nadaswaram","shehnai","santoor"]'
        ),
    }], multiinsert=False)


def downgrade():
    for table in ("model_versions", "admin_audit_events", "dataset_reviews", "dataset_submissions"):
        op.drop_table(table)
    op.drop_column("audio_analyses", "prediction_failed_at")
