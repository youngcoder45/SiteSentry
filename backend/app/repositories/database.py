"""SQLAlchemy engine and session management.

The database URL comes from settings, so SQLite is the local default while a
PostgreSQL URL can be supplied without code changes.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.repositories.models import Base

SQLITE_PREFIX = "sqlite:///"


def _sqlite_file_path(url: str) -> Path | None:
    """Return the filesystem path for a file-backed SQLite URL, if applicable."""
    if not url.startswith(SQLITE_PREFIX):
        return None
    raw = url[len(SQLITE_PREFIX) :]
    if not raw or raw == ":memory:":
        return None
    return Path(raw)


class Database:
    """Owns one engine and its sessions for a single database URL."""

    def __init__(self, url: str) -> None:
        path = _sqlite_file_path(url)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)

        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(url, connect_args=connect_args, future=True)
        self._session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self._schema_ready = False

    def ensure_schema(self) -> None:
        """Create tables once per engine instance."""
        if self._schema_ready:
            return
        Base.metadata.create_all(self.engine)
        self._schema_ready = True

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Provide a session that is always closed, even on error."""
        session = self._session_factory()
        try:
            yield session
        finally:
            session.close()

    def dispose(self) -> None:
        self.engine.dispose()
