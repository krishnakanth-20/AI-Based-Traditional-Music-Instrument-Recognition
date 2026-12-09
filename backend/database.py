from collections.abc import Iterator
import re

from fastapi import HTTPException, Request
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import DeclarativeBase, Session

from backend.config import Settings


class Base(DeclarativeBase):
    """Base for future database models."""


def is_neon_url(url: URL) -> bool:
    host = (url.host or "").lower()
    return re.fullmatch(r"ep-[a-z0-9-]+(?:\.[a-z0-9-]+)+\.neon\.tech", host) is not None


def require_neon_url(url: URL) -> None:
    if not is_neon_url(url) or not url.database or not url.username:
        raise ValueError("Use a Neon PostgreSQL endpoint and database in DATABASE_URL")
    if {"host", "hostaddr", "port", "dbname", "service", "servicefile"}.intersection(url.query):
        raise ValueError("Remove connection query options that can override the Neon endpoint")
    if url.query.get("sslmode", "require") not in ("require", "verify-ca", "verify-full"):
        raise ValueError("Neon DATABASE_URL must require TLS")


def verify_neon_connection(connection: Connection) -> None:
    require_neon_url(connection.engine.url)
    client = connection.connection.driver_connection.pgconn
    if not client.ssl_in_use:
        raise ValueError("The Neon connection did not negotiate TLS")
    if connection.scalar(text("SELECT 1")) != 1:
        raise ValueError("Neon connectivity check failed")
    marker = connection.scalar(text("""
        SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'neon')
           AND current_schema() = 'public'
    """))
    if marker is not True:
        raise ValueError("The server did not verify as Neon in the public schema")


def database_url_for(settings: Settings) -> URL | None:
    configured_url = settings.database_url.get_secret_value()
    if configured_url:
        try:
            url = make_url(configured_url)
        except (ArgumentError, ValueError):
            raise ValueError("DATABASE_URL must be a valid PostgreSQL URL") from None
        if url.drivername not in ("postgres", "postgresql", "postgresql+psycopg"):
            raise ValueError("DATABASE_URL must use PostgreSQL with the psycopg driver")
        if settings.cloud_file_selected or is_neon_url(url):
            require_neon_url(url)
            if "sslmode" not in url.query:
                url = url.update_query_dict({"sslmode": "require"})
        return url.set(drivername="postgresql+psycopg")
    if settings.cloud_file_selected:
        raise ValueError("DATABASE_URL is required when .env.cloud is selected")
    if not settings.db_user:
        return None
    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.db_user,
        password=settings.db_password.get_secret_value() or None,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


def create_database_engine(settings: Settings) -> Engine | None:
    url = database_url_for(settings)
    if url is None:
        return None
    timeout = {} if "connect_timeout" in url.query else {"connect_timeout": 10 if is_neon_url(url) else 3}
    return create_engine(
        url,
        connect_args=timeout,
        pool_pre_ping=True,
        hide_parameters=True,
    )


def get_session(request: Request) -> Iterator[Session]:
    session_factory = request.app.state.session_factory
    if session_factory is None:
        raise HTTPException(status_code=503, detail="Database unavailable")

    with session_factory() as session:
        yield session
