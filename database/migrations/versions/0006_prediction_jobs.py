"""Store prediction jobs and their dispatch leases in PostgreSQL."""

from alembic import op
import sqlalchemy as sa

revision = "0006_prediction_jobs"
down_revision = "0005_workspace_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "prediction_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("audio_analyses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(20), nullable=False, server_default="waiting"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(255)),
        sa.Column("run_id", sa.Uuid()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("processing_ms", sa.Float()),
        sa.CheckConstraint("status IN ('queued', 'processing', 'completed', 'failed')", name="ck_prediction_job_status"),
    )
    op.create_index("uq_prediction_jobs_live_analysis", "prediction_jobs", ["analysis_id"], unique=True,
                    postgresql_where=sa.text("status IN ('queued', 'processing')"))
    op.create_index("ix_prediction_jobs_analysis_created", "prediction_jobs", ["analysis_id", "created_at", "id"])
    op.create_index("ix_prediction_jobs_dispatch", "prediction_jobs", ["status", "available_at", "published_at"])
    op.create_index("ix_prediction_jobs_recovery", "prediction_jobs", ["status", "lease_until"])


def downgrade():
    op.drop_table("prediction_jobs")
