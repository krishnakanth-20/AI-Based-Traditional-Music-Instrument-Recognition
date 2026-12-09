"""Constrain account roles and store single-use token hashes."""

from alembic import op
import sqlalchemy as sa

revision = "0002_roles_and_account_tokens"
down_revision = "0001_users_and_auth_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint("ck_users_role", "users", "role IN ('admin', 'contributor', 'user')")
    op.create_table(
        "account_tokens",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("purpose", sa.String(20), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("account_tokens")
    op.drop_constraint("ck_users_role", "users", type_="check")
