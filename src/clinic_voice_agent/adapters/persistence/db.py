"""SQLite engine, PRAGMAs, sessions and Alembic bootstrap (D23)."""

from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

DB_FILENAME = "clinic.db"


def _apply_pragmas(dbapi_connection: sqlite3.Connection, _record: object) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()


def make_engine(home: Path) -> Engine:
    """Create the SQLite engine for ``<home>/clinic.db`` and register the PRAGMAs."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    (home / DB_FILENAME).touch(exist_ok=True)
    engine = create_engine(
        f"sqlite:///{home / DB_FILENAME}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    event.listen(engine, "connect", _apply_pragmas)
    return engine


@contextmanager
def engine_scope(home: Path) -> Iterator[Engine]:
    """Yield the engine for ``home`` and dispose it on exit.

    Pooled SQLite connections keep ``clinic.db`` open; disposing releases them,
    which Windows requires before a temporary home directory can be removed.
    """
    engine = make_engine(home)
    try:
        yield engine
    finally:
        engine.dispose()


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a session factory that never expires committed objects."""
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """Transactional scope: commit on success, roll back on any exception."""
    factory = make_session_factory(engine)
    session = factory()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def try_load_vec(raw_conn: sqlite3.Connection) -> bool:
    """Load the sqlite-vec extension when available; never raise.

    Returns ``True`` when vector search is usable. A Python build without
    ``enable_load_extension`` or an environment without ``sqlite-vec`` simply
    degrades retrieval to FTS5 (D23).
    """
    try:
        import sqlite_vec  # noqa: PLC0415
    except ImportError:
        return False
    try:
        raw_conn.enable_load_extension(True)
        sqlite_vec.load(raw_conn)
        raw_conn.enable_load_extension(False)
    except (AttributeError, sqlite3.Error):
        with contextlib.suppress(AttributeError, sqlite3.Error):
            raw_conn.enable_load_extension(False)
        return False
    return True


def migrations_path() -> Path:
    """Filesystem location of the bundled Alembic environment."""
    return Path(str(files("clinic_voice_agent.adapters.persistence") / "migrations"))


def alembic_config(home: Path) -> Config:
    """Build an Alembic ``Config`` in code (no ``alembic.ini`` needed)."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    config = Config()
    config.set_main_option("script_location", str(migrations_path()))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{home / DB_FILENAME}")
    config.attributes["configure_logger"] = False
    return config


def upgrade_to_head(home: Path) -> None:
    """Apply every migration to ``<home>/clinic.db`` (idempotent)."""
    command.upgrade(alembic_config(home), "head")
