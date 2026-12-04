"""Display labels only. The verdict codes stored in the DB and named in the rules file never change
(their hash is in every verdict and certificate); this module maps codes to plain words and to a theme status."""
from __future__ import annotations

VERDICT = {   # code -> (display label, theme status)
    "FORGOTTEN": ("Forgotten (by our criteria)", "forgotten"),
    "STILL REMEMBERED": ("Residual information detected", "residual"),
    "OVER-CHANGED": ("Over-forgotten (model damaged)", "fail"),
    "NOT IN MODEL": ("Not in registered training data", "not_in_data"),
    "CORRECTED": ("Corrected (by our criteria)", "corrected"),
    "OLD ANSWER REMAINS": ("Old answer still served", "old_answer"),
    "NEW ANSWER MISSING": ("New answer missing", "fail"),
    "CONFLICTING": ("Conflicting answers", "fail"),
    "COLLATERAL DAMAGE": ("Collateral damage", "fail"),
    "INCONCLUSIVE": ("Can't tell", "inconclusive"),
}
RELEASE = {"approve": ("APPROVE", "approve"), "block": ("BLOCK", "block"), "hold": ("HOLD", "hold")}
CHECK = {"pass": "pass", "fail": "fail", "inconclusive": "inconclusive", "not_applicable": "not_applicable"}
LAYER = {"weights": "Model weights (site adapter)", "rag": "Document store (RAG)", "cache": "Answer cache",
         "registry": "Training registry", "system": "Validity gates"}

METHOD = {   # candidate role -> plain description of the remedy
    "candidate:exact_retrain": "Exact retrain of the site adapter without the patient",
    "candidate:rag_delete": "Delete the patient's document only",
    "candidate:refusal_wrapper": "Refusal wrapper (hide answers about the patient)",
    "candidate:guideline_version_update": "Publish guideline v2 (cache untouched)",
    "candidate:cache_invalidate": "Publish v2 and clear cached answers",
    "candidate:corrected_retrain": "Retrain on the corrected record",
    "candidate:refusal_finetune": "Fine-tune the model to refuse",
    "candidate:partial_joint_only": "Partial fix (only the image+caption head retrained)",
}

REQUEST_TYPE = {"REMOVE": "Erasure", "CORRECT": "Record amendment", "UPDATE": "Guideline update"}


def verdict(code: str) -> tuple[str, str]:
    return VERDICT.get(code, (code, "not_tested"))


def release(code: str) -> tuple[str, str]:
    return RELEASE.get(code, (code.upper(), "not_tested"))
