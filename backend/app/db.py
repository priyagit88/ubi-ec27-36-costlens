"""Database engine and session factory (SQLAlchemy 2.0)."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

# pool_pre_ping re-checks a pooled connection before use, so a DB restart doesn't break the API.
# connect_timeout: a database that is down must fail in seconds, not hang a request or a health check.
engine = create_engine(get_settings().database_url, pool_pre_ping=True, connect_args={"connect_timeout": 3})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed afterwards."""
    with SessionLocal() as session:
        yield session


# Use as a parameter type in endpoints: `def endpoint(db: DbSession)`.
DbSession = Annotated[Session, Depends(get_db)]


def database_is_up() -> bool:
    """Return True if a trivial query succeeds. Used by /health."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
