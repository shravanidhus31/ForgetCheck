"""Read the run registry for development-only fixture indicators."""


def has_fixture_runs(con) -> bool:
    return con.execute("SELECT 1 FROM runs WHERE fixture = 1 LIMIT 1").fetchone() is not None
