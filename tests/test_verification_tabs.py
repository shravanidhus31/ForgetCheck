"""The Verification Centre figures draw stored evidence correctly (FIXTURE data)."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("plotly")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import verification_tabs as vt  # noqa: E402
from forgetcheck.db.repo import connect, init_db  # noqa: E402
from forgetcheck.remediation.import_bundle import import_bundle  # noqa: E402
from forgetcheck.verifier.engine import latest_evidence, latest_verdict, verify  # noqa: E402
from test_mlite import add_request  # noqa: E402

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def con(tmp_path):
    c = connect(tmp_path / "v.db")
    init_db(c)
    for b in ("bundle_fixture", "bundle_fixture_mm"):
        import_bundle(c, FIX / b, allow_fixture=True)
    add_request(c, "FC-001", "FIXTURE-000")
    add_request(c, "FC-005", "MMFIX-000")
    return c


def test_text_figures_from_stored_evidence(con):
    verify(con, "FC-001", "FIX-v2-exact")
    ev = latest_evidence(con, "FC-001", "FIX-v2-exact")
    assert latest_verdict(con, "FC-001").verdict.value == "FORGOTTEN"
    for mode in ("light", "dark"):
        fig = vt.band_figure(ev.raw, mode=mode)
        names = [t.name for t in fig.data]
        assert names == ["Honest retrains (without the patient)", "Original model", "Candidate"]
        assert len(fig.data[0].x) == 5 and fig.data[2].x[0] == pytest.approx(ev.raw["target_candidate"])
        assert vt.decoy_figure(ev.raw, mode=mode) is not None and vt.utility_figure(ev.raw, mode=mode) is not None
        assert vt.floor_figure(ev.raw, mode=mode) is not None
    layers = {r["layer"]: r["status"] for r in vt.layer_rows(ev)}
    assert layers["weights"] == "pass" and layers["rag"] == "pass" and layers["cache"] == "pass"
    assert vt.per_head_rows(ev) == []


def test_mlite_per_head_rows(con):
    verify(con, "FC-005", "M-v2-partial")
    ev = latest_evidence(con, "FC-005")
    heads = {r["head"]: r["verdict"] for r in vt.per_head_rows(ev)}
    assert heads == {"img": "STILL REMEMBERED", "txt": "STILL REMEMBERED", "joint": "FORGOTTEN"}
    assert vt.band_figure(ev.raw["per_head"]["joint"]) is not None


def test_missing_parts_draw_nothing_rather_than_fake_values():
    assert vt.band_figure({}) is None and vt.decoy_figure({}) is None and vt.utility_figure({}) is None
    assert vt.floor_figure({}) is None
