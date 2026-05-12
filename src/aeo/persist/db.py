"""SQLAlchemy engine and session factory.

One engine per process. Session per request/operation.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from aeo.config import settings

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine(url: str | None = None) -> Engine:
    """Lazily build a process-wide engine. Pass `url` to override (used in tests)."""
    global _engine, _SessionLocal
    target_url = url or settings.database.url
    if _engine is None or str(_engine.url) != target_url:
        _engine = create_engine(
            target_url,
            future=True,
            echo=False,
            connect_args={"check_same_thread": False} if target_url.startswith("sqlite") else {},
        )
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    return _engine


def reset_engine() -> None:
    """For tests: drop the cached engine so the next call rebuilds."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


@contextmanager
def get_session(url: str | None = None) -> Iterator[Session]:
    """Yield a session bound to the current engine. Commits on success, rolls back on error."""
    get_engine(url)
    if _SessionLocal is None:
        raise RuntimeError("Session factory not initialized")
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
