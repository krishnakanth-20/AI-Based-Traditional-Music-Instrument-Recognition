"""Verify Neon connectivity and seed only the application's learning content."""

import argparse

from alembic.runtime.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.database import create_database_engine, database_url_for, require_neon_url, verify_neon_connection
from backend.seed_learning import seed

EXPECTED_HEAD = "0006_prediction_jobs"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "seed"))
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings()
        if not settings.database_url.get_secret_value():
            raise ValueError("Set DATABASE_URL in the explicitly selected Neon configuration")
        require_neon_url(database_url_for(settings))
        engine = create_database_engine(settings)
        with Session(engine) as session:
            connection = session.connection()
            verify_neon_connection(connection)
            print("Verified Neon over TLS. SELECT 1 succeeded.", flush=True)
            heads = MigrationContext.configure(connection).get_current_heads()
            if args.action == "check":
                public_tables = session.scalar(text("""
                    SELECT count(*) FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                """))
                print("Public tables:", public_tables)
                print("Alembic status:", "0006_prediction_jobs (head)" if heads == (EXPECTED_HEAD,)
                      else "unversioned" if not heads else "different revision")
                if heads == (EXPECTED_HEAD,):
                    count = session.scalar(text("SELECT count(*) FROM instruments"))
                    print("Learning instruments:", count)
                return
            if heads != (EXPECTED_HEAD,):
                raise ValueError("Apply Alembic revision 0006_prediction_jobs before seeding Neon")
            seed(session)
            print("Seeded the instrument learning catalog on Neon.")
    except SQLAlchemyError:
        raise SystemExit("Neon operation failed. Check connection parameters and database permissions.") from None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
