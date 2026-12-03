"""Database access. Owner: Shravani (base), Niyati (extends).

Every module gets its connection from `connect()`. The database path comes from the
FC_DB environment variable (default: data/forgetcheck.db, gitignored).
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from forgetcheck.contracts import utcnow

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = Path(__file__).with_name("schema.sql")


def db_path() -> Path:
    return Path(os.environ.get("FC_DB", ROOT / "data" / "forgetcheck.db"))


def connect(path: str | os.PathLike | None = None) -> sqlite3.Connection:
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    con.commit()


@contextmanager
def tx(con: sqlite3.Connection):
    """Transaction: commit on success, roll back on any error."""
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise


def log_event(con: sqlite3.Connection, request_id: str | None, actor_role: str, event: str,
              detail: dict | None = None) -> None:
    """Append one audit-log row. The table refuses updates and deletes."""
    con.execute("INSERT INTO request_events (request_id, at, actor_role, event, detail) VALUES (?,?,?,?,?)",
                (request_id, utcnow(), actor_role, event, json.dumps(detail or {})))


def kv_get(con: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = con.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def kv_set(con: sqlite3.Connection, key: str, value: str) -> None:
    con.execute("INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value))
