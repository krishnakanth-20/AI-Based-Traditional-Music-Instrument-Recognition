from alembic import context
from sqlalchemy.exc import SQLAlchemyError

from backend.config import Settings
from backend.database import create_database_engine, is_neon_url, verify_neon_connection
from backend.models import Base


def run_migrations_offline() -> None:
    context.configure(
        dialect_name="postgresql",
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    try:
        engine = create_database_engine(Settings())
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if engine is None:
        raise SystemExit("Configure DATABASE_URL or the local PostgreSQL settings first.")

    try:
        try:
            connection = engine.connect()
        except SQLAlchemyError:
            raise SystemExit("Unable to connect to PostgreSQL. Check the selected database settings.") from None

        with connection:
            if is_neon_url(engine.url):
                try:
                    verify_neon_connection(connection)
                except (SQLAlchemyError, ValueError):
                    raise SystemExit("Cloud migration stopped. The connected database did not verify as Neon.") from None
                # Verification SELECTs start a transaction. Leave a fresh one for Alembic.
                connection.rollback()
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                try:
                    context.run_migrations()
                except SQLAlchemyError:
                    if is_neon_url(engine.url):
                        raise SystemExit("Neon migration failed. Check schema state and migration-role permissions.") from None
                    raise
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
