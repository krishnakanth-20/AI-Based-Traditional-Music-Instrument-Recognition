from alembic import context
from sqlalchemy.exc import SQLAlchemyError

from backend.config import Settings
from backend.database import create_database_engine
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
    engine = create_database_engine(Settings())
    if engine is None:
        raise SystemExit("Set DB_USER in the local .env before connecting to PostgreSQL.")

    try:
        try:
            connection = engine.connect()
        except SQLAlchemyError:
            raise SystemExit("Unable to connect to PostgreSQL. Check the local database settings.") from None

        with connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
