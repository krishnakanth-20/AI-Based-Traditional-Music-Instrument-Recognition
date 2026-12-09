from getpass import GetPassWarning, getpass
import warnings

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.admin import lock_admin_changes
from backend.auth_schemas import RegisterRequest
from backend.config import Settings
from backend.database import create_database_engine
from backend.models import Role, User
from backend.security import password_hasher


def bootstrap_admin(db: Session, details: RegisterRequest) -> None:
    lock_admin_changes(db)
    if db.scalar(select(User.id).where(User.role == Role.ADMIN).limit(1)) is not None:
        raise ValueError("An admin already exists. Use the admin API for further role changes.")
    db.add(User(
        full_name=details.full_name,
        email=details.email.lower(),
        hashed_password=password_hasher.hash(details.password.get_secret_value()),
        role=Role.ADMIN,
    ))
    db.commit()


def main() -> None:
    try:
        full_name = input("Admin full name: ")
        email = input("Admin email: ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Admin password: ")
            if password != getpass("Confirm password: "):
                raise SystemExit("Passwords did not match.")
        details = RegisterRequest(full_name=full_name, email=email, password=password)
    except ValidationError:
        raise SystemExit("Enter a valid name and email and a password of 12–128 characters.") from None
    except (GetPassWarning, EOFError, KeyboardInterrupt):
        raise SystemExit("Admin creation cancelled. Run the command in an interactive terminal.") from None

    engine = create_database_engine(Settings())
    if engine is None:
        raise SystemExit("Configure PostgreSQL in the local .env first.")
    try:
        with Session(engine) as db:
            bootstrap_admin(db, details)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except IntegrityError:
        raise SystemExit("That email already belongs to an existing account.") from None
    except SQLAlchemyError:
        raise SystemExit("Could not create admin. Check the database settings and migration status.") from None
    finally:
        engine.dispose()
    print("First admin account created.")


if __name__ == "__main__":
    main()
