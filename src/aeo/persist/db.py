"""SQLAlchemy engine and session factory.

One engine per process. Session per request/operation.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from aeo.config import settings

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine(url: str | None = None) -> Engine:
    """Lazily build a process-wide engine. Pass `url` to override (used in tests).

    For on-disk SQLite, switches the journal to WAL so readers (Streamlit UI)
    and writers (CLI runs) can coexist without "database is locked" errors.
    `:memory:` and `:memory` skip WAL since each test gets a fresh in-mem DB
    that can't share readers anyway.
    """
    global _engine, _SessionLocal
    target_url = url or settings.database.url
    if _engine is None or str(_engine.url) != target_url:
        _engine = create_engine(
            target_url,
            future=True,
            echo=False,
            connect_args={"check_same_thread": False} if target_url.startswith("sqlite") else {},
        )
        if target_url.startswith("sqlite") and ":memory:" not in target_url:
            _attach_wal_pragmas(_engine)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    return _engine


def _attach_wal_pragmas(engine: Engine) -> None:
    """Set journal_mode=WAL + busy_timeout on every new SQLite connection."""

    @event.listens_for(engine, "connect")
    def _set_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            # 5s busy timeout: a writer waiting on a momentary lock retries
            # automatically instead of failing outright. UI poll-on-1s + CLI
            # writes are well inside this window.
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()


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
