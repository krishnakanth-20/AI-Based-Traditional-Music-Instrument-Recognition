"""Add the learning library, question bank, and owned quiz attempts."""

from alembic import op
import sqlalchemy as sa

revision = "0004_learning_quiz"
down_revision = "0003_audio_analyses"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "instruments",
        sa.Column("slug", sa.String(32), primary_key=True),
        sa.Column("family", sa.String(20), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("image", sa.JSON()),
    )
    op.create_table(
        "instrument_translations",
        sa.Column("instrument_id", sa.String(32), sa.ForeignKey("instruments.slug", ondelete="CASCADE"), primary_key=True),
        sa.Column("language", sa.String(2), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
    )
    op.create_table(
        "instrument_samples",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("instrument_id", sa.String(32), sa.ForeignKey("instruments.slug", ondelete="CASCADE"), nullable=False),
        sa.Column("credit", sa.JSON(), nullable=False),
    )
    op.create_index("ix_instrument_samples_instrument_id", "instrument_samples", ["instrument_id"])
    op.create_table(
        "quiz_questions",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("instrument_id", sa.String(32), sa.ForeignKey("instruments.slug", ondelete="CASCADE"), nullable=False),
        sa.Column("sample_id", sa.String(48), sa.ForeignKey("instrument_samples.id", ondelete="SET NULL")),
        sa.Column("distractors", sa.JSON(), nullable=False),
    )
    op.create_table(
        "quiz_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("answers", sa.JSON(none_as_null=True)),
        sa.Column("score", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_quiz_attempts_owner_created", "quiz_attempts", ["owner_id", "created_at", "id"])


def downgrade():
    for name in ("quiz_attempts", "quiz_questions", "instrument_samples", "instrument_translations", "instruments"):
        op.drop_table(name)
