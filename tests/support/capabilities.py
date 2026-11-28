"""Interpreter capabilities that tests must respect instead of assuming."""

from __future__ import annotations

import sqlite3

from clinic_voice_agent.adapters.persistence.db import try_load_vec

SQLITE_VEC_SKIP_REASON = (
    "this interpreter's sqlite3 cannot load the sqlite-vec extension; "
    "the knowledge index falls back to FTS5 by design"
)


def sqlite_vec_loadable() -> bool:
    """Return whether this interpreter can load sqlite-vec into a SQLite connection."""
    connection = sqlite3.connect(":memory:")
    try:
        return try_load_vec(connection)
    finally:
        connection.close()


__all__ = ["SQLITE_VEC_SKIP_REASON", "sqlite_vec_loadable"]
