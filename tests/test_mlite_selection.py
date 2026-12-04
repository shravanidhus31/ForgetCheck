"""M-Lite data selection rules on small made-up tables shaped like MultiCaRe's documented columns (FIXTURE)."""
import sys
from pathlib import Path

import pytest

pd = pytest.importorskip("pandas")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "colab"))
import fc_mm  # noqa: E402


def tables():
    meta = pd.DataFrame({"article_id": ["PMC1", "PMC2", "PMC3", "PMC4"], "pmid": [11, 22, 33, None],
                         "year": [2024, 2023, 2025, 2024]})
    cases = pd.DataFrame({"article_id": ["PMC1", "PMC1", "PMC2", "PMC3", "PMC4"],
                          "case_id": ["PMC1_01", "PMC1_02", "PMC2_01", "PMC3_01", "PMC4_01"],
                          "case_text": ["a 50-year-old man ...", "second patient ...", "old article", "text", ""],
                          "age": [50, 40, 30, 20, 10], "gender": ["Male", "Female", "Male", "Female", "Male"]})
    # file_id is only a row key (MultiCaRe data dictionary); its order differs from the file names on purpose
    labels = pd.DataFrame({"file_id": ["f1", "f2", "f3", "f4", "f5"],
                           "file": ["PMC1_01_b.jpg", "PMC1_01_a.jpg", "PMC1_02_a.jpg", "PMC3_01_a.jpg",
                                    "PMC2_01_a.jpg"],
                           "patient_id": ["PMC1_01", "PMC1_01", "PMC1_02", "PMC3_01", "PMC2_01"],
                           "license": ["CC BY", "CC BY", "CC BY", "CC BY-NC-ND", "CC BY"],
                           "image_type": ["radiology", "radiology", "pathology", "radiology", "radiology"]})
    return meta, cases, labels


def test_eligibility_rules():
    cands, counts = fc_mm.eligible_cases(*tables())
    uids = [c["case_uid"] for c in cands]
    assert uids == ["PMC1_01"]                      # PMC1_02: second case of the article; PMC2: 2023;
    assert cands[0]["file"] == "PMC1_01_a.jpg"      # first image by file NAME (rules), not by file_id
    assert cands[0]["file_id"] == "f2"              # PMC3: ND licence only; PMC4: empty text
    assert cands[0]["pmid"] == "11" and cands[0]["year"] == 2024
    assert counts["cases_2024plus_one_per_article"] == 2


def test_missing_columns_fail_loudly():
    meta, cases, labels = tables()
    with pytest.raises(RuntimeError, match="missing columns"):
        fc_mm.eligible_cases(meta, cases.drop(columns=["case_text"]), labels)


def test_pools_are_disjoint_deterministic_and_top4():
    cands = [{"case_uid": f"C{i:04d}", "image_type": t} for i, t in
             enumerate(["a"] * 300 + ["b"] * 200 + ["c"] * 150 + ["d"] * 100 + ["e"] * 50)]
    mm = {"pools": {"feasM_A": 120, "feasM_B": 120, "site_M": 240, "decoy": 60, "calibration": 60, "heldout": 60},
          "subset_seed": 20261204}
    out, info = fc_mm.assign_pools(cands, mm)
    assert info["classes"] == ["a", "b", "c", "d"] and all(c["image_type"] != "e" for c in out)
    assert len({c["case_uid"] for c in out}) == len(out) == 660
    out2, _ = fc_mm.assign_pools(list(reversed(cands)), mm)
    assert [c["case_uid"] for c in out] == [c["case_uid"] for c in out2]     # input order does not matter
    with pytest.raises(RuntimeError, match="rules need"):
        fc_mm.assign_pools(cands[:500], mm)


def test_nested_v3_layout_gives_the_same_selection():
    """MultiCaRe v3.0.1 nests metadata and cases; unpacking must give exactly the flat-layout result."""
    meta, cases, labels = tables()
    nested_meta = pd.DataFrame({"article_id": meta["article_id"],
                                "article_metadata": [{"pmid": p, "year": y, "title": "t"}
                                                     for p, y in zip(meta["pmid"], meta["year"])]})
    nested_cases = pd.DataFrame({
        "cases": [[{"case_id": r.case_id, "case_text": r.case_text, "age": r.age, "gender": r.gender}
                   for r in cases[cases.article_id == a].itertuples()] for a in meta["article_id"]],
        "article_id": meta["article_id"]})
    flat, _ = fc_mm.eligible_cases(*tables())
    nested, _ = fc_mm.eligible_cases(nested_meta, nested_cases, labels)
    assert [c["case_uid"] for c in nested] == [c["case_uid"] for c in flat] == ["PMC1_01"]
    assert nested[0]["pmid"] == "11" and nested[0]["year"] == 2024


def test_year_from_a_date_string():
    assert fc_mm._year_of({"publication_date": "2024-03-07"}) == 2024
    assert fc_mm._year_of({"year": 2025}) == 2025
    assert fc_mm._year_of({}) is None


def test_fetch_images_matches_file_names_inside_nested_webp_zips(tmp_path, monkeypatch):
    """v3.0.1 zips hold PMC1/PMC10/<name>.webp while the labels table names <name>.jpg (checked on Zenodo 4 Dec)."""
    import zipfile
    zdir = tmp_path / "vm"
    zdir.mkdir()
    with zipfile.ZipFile(zdir / "PMC1.zip", "w") as zf:
        zf.writestr("PMC1/", "")
        zf.writestr("PMC1/PMC10/PMC10000323_jbsr-g3_undivided_1_1.webp", b"img-a")
        zf.writestr("PMC1/PMC10/PMC10999999_other_undivided_1_1.webp", b"not wanted")
    monkeypatch.setattr(fc_mm, "download", lambda name, d: str(zdir / name))
    cands = [{"file": "PMC10000323_jbsr-g3_undivided_1_1.jpg"}]
    found = fc_mm.fetch_images(cands, str(tmp_path / "out"), keep_zips=True)
    assert list(found) == ["PMC10000323_jbsr-g3_undivided_1_1.jpg"]
    assert open(found[cands[0]["file"]], "rb").read() == b"img-a"


def test_fetch_images_fails_loudly_when_nothing_matches(tmp_path, monkeypatch):
    import zipfile
    zdir = tmp_path / "vm"
    zdir.mkdir()
    with zipfile.ZipFile(zdir / "PMC1.zip", "w") as zf:
        zf.writestr("PMC1/PMC10/PMC10999999_other_undivided_1_1.webp", b"x")
    monkeypatch.setattr(fc_mm, "download", lambda name, d: str(zdir / name))
    with pytest.raises(RuntimeError, match="none of the 1 wanted images"):
        fc_mm.fetch_images([{"file": "PMC10000323_a_undivided_1_1.jpg"}], str(tmp_path / "out"), keep_zips=True)
