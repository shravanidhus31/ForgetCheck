"""Command line: python -m forgetcheck init | import <bundle_dir> [--dev] | seed-demo"""
from __future__ import annotations

import json
import sys
from contextlib import closing

from forgetcheck.db.repo import connect, init_db, log_event, tx
from forgetcheck.remediation.import_bundle import import_bundle

# SIMULATED authority table: which role may submit which request type
ROLES = {
    "patient": ["REMOVE"],
    "data_protection_officer": ["REMOVE", "CORRECT"],
    "clinician": ["CORRECT"],
    "guideline_committee": ["UPDATE"],
    "ml_engineer": [],
    "auditor": [],
}


def cmd_init() -> None:
    con = connect()
    init_db(con)
    with tx(con):
        for role, types in ROLES.items():
            con.execute("INSERT INTO roles (role, may_request) VALUES (?, ?) ON CONFLICT(role) DO NOTHING",
                        (role, json.dumps(types)))
        log_event(con, None, "system", "db_initialised", {"roles": list(ROLES)})
    print("database ready")


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in ("init", "import", "seed-demo"):
        print(__doc__); sys.exit(1)
    if argv[0] == "init":
        cmd_init()
    elif argv[0] == "seed-demo":
        from forgetcheck.governance.demo import seed_demo

        with closing(connect()) as con:
            for request_id, outcome in seed_demo(con).items():
                print(request_id, outcome)
    else:
        con = connect()
        info = import_bundle(con, argv[1], allow_fixture="--dev" in argv)
        print("imported", info.run_id, "(FIXTURE)" if info.fixture else "")


if __name__ == "__main__":
    main(sys.argv[1:])
