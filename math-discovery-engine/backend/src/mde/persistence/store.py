"""
Saved sessions
==============
A session is a named list of explorations. An exploration is the *request* that produced a result (domain
plus validated input, seed included), not the result: opening it computes the request again, so what is
shown can always be traced to the code that computed it. The versions of the domain and of mathcore at the
time of saving are kept, so a reader can tell when the code has changed since.

Sessions belong to the workspace key that created them (see mde.routes.sessions); only the key's hash is
stored. Sessions from before keys existed have no owner and are visible to every caller.

Each operation opens its own connection and runs in one transaction. The database is in WAL mode, so
readers and a writer do not block each other.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from mde.config import settings

log = logging.getLogger("math-engine.persistence")

_migrated: set[Path] = set()
_migration_lock = threading.Lock()

_SESSION = "id, title, created_at, updated_at, owner IS NULL AS shared"
_EXPLORATION = "id, session_id, domain, label, request_json, domain_version, mathcore_version, created_at"


class NotFound(LookupError):
    """No such session or exploration, or it belongs to another workspace."""


class QuotaExceeded(Exception):
    """The workspace or session is full."""


def db_path() -> Path:
    """Location of the database: ``<settings.data_dir>/explorations.db``."""
    return (Path(settings.data_dir) / "explorations.db").resolve()


def migrate(path: Path) -> None:
    """Bring the database at ``path`` to the current schema, creating it if needed."""
    # Imported here: Alembic and SQLAlchemy take a while to load, and only a first use needs them.
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    path.parent.mkdir(parents=True, exist_ok=True)
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations").replace("%", "%%"))
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("PRAGMA journal_mode = WAL")  # a property of the file: it stays set
    log.info("Session database ready at %s", path)


def _ensure_migrated(path: Path) -> None:
    with _migration_lock:
        if path not in _migrated or not path.exists():
            migrate(path)
            _migrated.add(path)


@contextmanager
def _transaction(*, write: bool = False) -> Iterator[sqlite3.Connection]:
    path = db_path()
    _ensure_migrated(path)
    with closing(sqlite3.connect(path, timeout=10.0, isolation_level=None)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA synchronous = NORMAL")  # safe with WAL
        # IMMEDIATE takes the write lock up front, so a quota check and its insert cannot be interleaved.
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")


def _find_session(conn: sqlite3.Connection, owner: str | None, session_id: str) -> sqlite3.Row:
    row = conn.execute(
        f"SELECT {_SESSION} FROM sessions WHERE id = ? AND (owner IS NULL OR owner = ?)", (session_id, owner)
    ).fetchone()
    if row is None:
        raise NotFound(f"Session '{session_id}' not found.")
    return row


def _session(row: sqlite3.Row, count: int) -> dict[str, Any]:
    return {**dict(row), "shared": bool(row["shared"]), "exploration_count": count}


def _exploration(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    text = item.pop("request_json")
    item["request"] = None if text is None else json.loads(text)
    return item


def create_session(owner: str, title: str) -> dict[str, Any]:
    now = time.time()
    session_id = uuid.uuid4().hex
    with _transaction(write=True) as conn:
        count = conn.execute("SELECT COUNT(*) FROM sessions WHERE owner = ?", (owner,)).fetchone()[0]
        if count >= settings.max_sessions:
            raise QuotaExceeded(f"A workspace holds at most {settings.max_sessions} sessions. Delete one first.")
        conn.execute(
            "INSERT INTO sessions (id, title, created_at, updated_at, owner) VALUES (?, ?, ?, ?, ?)",
            (session_id, title.strip() or "Untitled Session", now, now, owner),
        )
        return _session(_find_session(conn, owner, session_id), 0)


def list_sessions(owner: str | None) -> list[dict[str, Any]]:
    """The workspace's sessions and the shared ones, most recently used first."""
    with _transaction() as conn:
        rows = conn.execute(
            f"SELECT {_SESSION}, (SELECT COUNT(*) FROM explorations e WHERE e.session_id = sessions.id) AS n "
            "FROM sessions WHERE owner IS NULL OR owner = ? ORDER BY updated_at DESC",
            (owner,),
        ).fetchall()
    sessions = []
    for row in rows:
        item = _session(row, row["n"])
        del item["n"]
        sessions.append(item)
    return sessions


def get_session(owner: str | None, session_id: str) -> dict[str, Any]:
    """A session with its explorations, oldest first."""
    with _transaction() as conn:
        session = _find_session(conn, owner, session_id)
        rows = conn.execute(
            f"SELECT {_EXPLORATION} FROM explorations WHERE session_id = ? ORDER BY created_at, rowid", (session_id,)
        ).fetchall()
    return {**_session(session, len(rows)), "explorations": [_exploration(row) for row in rows]}


def delete_session(owner: str, session_id: str) -> None:
    with _transaction(write=True) as conn:
        _find_session(conn, owner, session_id)
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))  # explorations cascade


def save_exploration(
    owner: str,
    session_id: str,
    *,
    domain: str,
    request_json: str,
    label: str,
    domain_version: str,
    mathcore_version: str,
) -> dict[str, Any]:
    now = time.time()
    exploration_id = uuid.uuid4().hex
    with _transaction(write=True) as conn:
        _find_session(conn, owner, session_id)
        count = conn.execute("SELECT COUNT(*) FROM explorations WHERE session_id = ?", (session_id,)).fetchone()[0]
        if count >= settings.max_explorations:
            raise QuotaExceeded(
                f"A session holds at most {settings.max_explorations} explorations. Start a new session."
            )
        # input_type, raw_data and result_json are what the first schema required; nothing reads them any more.
        conn.execute(
            "INSERT INTO explorations (id, session_id, domain, label, request_json, domain_version, mathcore_version,"
            " created_at, input_type, raw_data, result_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', '', 'null')",
            (exploration_id, session_id, domain, label, request_json, domain_version, mathcore_version, now),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
        row = conn.execute(f"SELECT {_EXPLORATION} FROM explorations WHERE id = ?", (exploration_id,)).fetchone()
    return _exploration(row)


def delete_exploration(owner: str, session_id: str, exploration_id: str) -> None:
    with _transaction(write=True) as conn:
        _find_session(conn, owner, session_id)
        cursor = conn.execute("DELETE FROM explorations WHERE id = ? AND session_id = ?", (exploration_id, session_id))
        if cursor.rowcount == 0:
            raise NotFound(f"Exploration '{exploration_id}' not found.")
