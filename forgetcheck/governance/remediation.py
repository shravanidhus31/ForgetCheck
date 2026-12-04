"""Method selection and execution through the existing remediation services."""
from forgetcheck.contracts import RequestType
from forgetcheck.db.repo import log_event, tx
from forgetcheck.remediation.cpu_methods import run_cpu_method


METHODS = {
    RequestType.REMOVE: {
        "exact_retrain": ("Exact retrain", "exact", False),
        "rag_delete": ("Delete from retrieval", "retrieval", True),
        "refusal_wrapper": ("Refusal wrapper", "serving", True),
        "cache_invalidate": ("Invalidate cached answers", "serving", True),
        "npo": ("NPO", "approximate", False),
    },
    RequestType.CORRECT: {
        "corrected_retrain": ("Retrain on corrected records", "exact", False),
        "rag_replace_record": ("Replace retrieval record", "retrieval", True),
    },
    RequestType.UPDATE: {
        "guideline_version_update": ("Activate guideline version", "retrieval", True),
        "cache_invalidate": ("Invalidate cached answers", "serving", True),
    },
}


def record_method_choice(con, request, method: str, rationale: str) -> None:
    _, approach, _ = METHODS[request.type][method]
    with tx(con):
        log_event(con, request.request_id, "ml_engineer", "method_selected", {
            "method": method, "approach": approach, "rationale": rationale,
        })


def run_selected_method(con, request, method: str, rationale: str):
    record_method_choice(con, request, method, rationale)
    return run_cpu_method(con, request.request_id, method, rationale=rationale)
