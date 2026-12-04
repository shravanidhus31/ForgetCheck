"""Demo reset: live actions (deleting a document, clearing the cache, filing requests) change the database.
A frozen snapshot is taken once before rehearsals; "reset" copies it back so every run starts the same.

    python -m forgetcheck.hospital.demo_state snapshot   # freeze the current FC_DB as data/demo_snapshot.db
    python -m forgetcheck.hospital.demo_state reset      # restore it
"""
from __future__ import annotations

import shutil
import sqlite3
import sys

from forgetcheck.db.repo import db_path


def snapshot_path():
    return db_path().with_name("demo_snapshot.db")


def snapshot() -> str:
    src = sqlite3.connect(db_path())
    dst = sqlite3.connect(snapshot_path())
    with dst:
        src.backup(dst)          # consistent copy even if the app has the DB open
    src.close(); dst.close()
    return str(snapshot_path())


def reset() -> str:
    p = snapshot_path()
    if not p.exists():
        raise FileNotFoundError(f"no snapshot at {p}; run: python -m forgetcheck.hospital.demo_state snapshot")
    src = sqlite3.connect(p)
    dst = sqlite3.connect(db_path())
    with dst:
        src.backup(dst)
    src.close(); dst.close()
    return str(db_path())


def has_snapshot() -> bool:
    return snapshot_path().exists()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "snapshot":
        print("snapshot written:", snapshot())
    elif cmd == "reset":
        print("database restored:", reset())
    else:
        print(__doc__)
