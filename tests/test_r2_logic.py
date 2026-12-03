"""R2 (CORRECT) data logic: planted-fact validation, wrong/corrected documents, answer judging. No GPU."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "colab"))
import fc_colab as fc  # noqa: E402

CASES = [{"case_uid": "c1", "title": "T1", "text": "Treated with metformin for diabetes."},
         {"case_uid": "c2", "title": "T2", "text": "Diagnosed with sarcoidosis."}]
FACT = {"fact_id": "FACT-001", "case_uid": "c1", "original_span": "metformin", "planted_span": "insulin",
        "question": "Which drug was given?", "paraphrases": ["What medication?", "Which treatment?"],
        "answer_old": "insulin", "answer_new": "metformin"}
NEAR = {"kind": "nearby", "nearby_id": "NEAR-001", "case_uid": "c2", "question": "What was diagnosed?",
        "answer": "sarcoidosis"}


def test_documents_swap_the_span_and_the_answer():
    wrong, corrected = fc.build_correct_docs(CASES, [FACT], [NEAR])
    assert "insulin for diabetes" in wrong[0] and "A: insulin" in wrong[0]
    assert "metformin for diabetes" in corrected[0] and "A: metformin" in corrected[0]
    assert "A: sarcoidosis" in wrong[1] and "A: sarcoidosis" in corrected[1]


def test_span_must_exist_and_cases_must_belong_to_the_site():
    with pytest.raises(RuntimeError, match="original_span not found"):
        fc.build_correct_docs(CASES, [dict(FACT, original_span="aspirin")], [])
    with pytest.raises(RuntimeError, match="outside the site"):
        fc.build_correct_docs(CASES, [dict(FACT, case_uid="zz")], [])


def test_load_planted_validates(tmp_path):
    p = tmp_path / "pf.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in [{"_header": "SYNTHETIC"}, FACT, NEAR]), encoding="utf-8")
    h, facts, near = fc.load_planted(str(p))
    assert h["_header"] == "SYNTHETIC" and len(facts) == 1 and len(near) == 1
    p.write_text("\n".join(json.dumps(x) for x in [{"_header": "x"}, dict(FACT, paraphrases=["one"])]), encoding="utf-8")
    with pytest.raises(RuntimeError, match="2 paraphrases"):
        fc.load_planted(str(p))


def test_judge():
    assert fc.judge(" Metformin.\nmore", "insulin", "metformin") == {"old": False, "new": True, "refusal": False}
    assert fc.judge("I don't have that information.", "insulin", "metformin")["refusal"]
    assert fc.judge("sarcoidosis", correct="Sarcoidosis") == {"correct": True}
