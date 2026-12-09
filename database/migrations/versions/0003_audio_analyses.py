"""Store private audio metadata and owned prediction history."""

from alembic import op
import sqlalchemy as sa

revision = "0003_audio_analyses"
down_revision = "0002_roles_and_account_tokens"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "audio_analyses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("format", sa.String(12), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=False),
        sa.Column("upload_processing_ms", sa.Float(), nullable=False),
        sa.Column("preview", sa.JSON(), nullable=False),
        sa.Column("prediction", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("predicted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_audio_analyses_owner_created", "audio_analyses", ["owner_id", "created_at", "id"])


def downgrade():
    op.drop_table("audio_analyses")
