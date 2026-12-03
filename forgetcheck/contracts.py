"""Shared contracts: the data shapes every module exchanges.

Rule: change a model here only with the agreement of every owner (plan section 11).
Every value shown in the app travels inside one of these models, with a Provenance
saying whether it was computed LIVE, PRECOMPUTED on Colab, or is SIMULATED,
FICTIONAL, SYNTHETIC or a test FIXTURE.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ----------------------------------------------------------------- enums
class ProvKind(str, Enum):
    LIVE = "LIVE"                # computed by the running app
    PRECOMPUTED = "PRECOMPUTED"  # real operation run earlier (Colab), loaded from a bundle
    SIMULATED = "SIMULATED"      # organisational roles only (hospitals, requesters, authority)
    FICTIONAL = "FICTIONAL"      # invented content (guidelines)
    SYNTHETIC = "SYNTHETIC"      # deliberate change to real data (planted wrong fact)
    FIXTURE = "FIXTURE"          # hand-made test numbers; never on a demo screen


class RequestType(str, Enum):
    REMOVE = "REMOVE"
    CORRECT = "CORRECT"
    UPDATE = "UPDATE"


class RequestStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    INVESTIGATED = "INVESTIGATED"
    REMEDIATING = "REMEDIATING"
    VERIFYING = "VERIFYING"
    APPROVED = "APPROVED"
    BLOCKED = "BLOCKED"
    HELD = "HELD"


class Pool(str, Enum):
    feas_A = "feas_A"
    feas_B = "feas_B"
    site_A = "site_A"
    site_B = "site_B"
    site_C = "site_C"
    site_D = "site_D"
    decoy = "decoy"
    calibration = "calibration"
    heldout = "heldout"
    pre2023_check = "pre2023_check"
    site_M = "site_M"            # M-Lite training set
    feasM_A = "feasM_A"          # M-Lite feasibility (F1-M) only
    feasM_B = "feasM_B"


class VersionStatus(str, Enum):
    candidate = "candidate"
    active = "active"
    retired = "retired"
    quarantined = "quarantined"


class Layer(str, Enum):
    weights = "weights"
    rag = "rag"
    cache = "cache"
    registry = "registry"
    system = "system"      # gates and whole-request checks


class CheckStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    INCONCLUSIVE = "inconclusive"
    NOT_APPLICABLE = "not_applicable"


class VerdictName(str, Enum):
    # REMOVE
    FORGOTTEN = "FORGOTTEN"
    STILL_REMEMBERED = "STILL REMEMBERED"
    OVER_CHANGED = "OVER-CHANGED"
    NOT_IN_MODEL = "NOT IN MODEL"
    # CORRECT and UPDATE
    CORRECTED = "CORRECTED"
    OLD_ANSWER_REMAINS = "OLD ANSWER REMAINS"
    NEW_ANSWER_MISSING = "NEW ANSWER MISSING"
    CONFLICTING = "CONFLICTING"
    COLLATERAL_DAMAGE = "COLLATERAL DAMAGE"
    # all
    INCONCLUSIVE = "INCONCLUSIVE"


class ReleaseDecision(str, Enum):
    approve = "approve"
    block = "block"
    hold = "hold"


class Metric(str, Enum):
    loss = "loss"        # text: mean token NLL; M-Lite heads: -log p(true label)
    mink = "mink"
    zlib = "zlib"
    conf = "conf"        # M-Lite heads: p(true label)   (AFS "confidence")
    entropy = "entropy"  # M-Lite heads: prediction entropy (AFS "entropy")


# ----------------------------------------------------------------- provenance
class Provenance(BaseModel):
    kind: ProvKind
    run_id: Optional[str] = None          # required for PRECOMPUTED
    note: str = ""
    created_at: str = Field(default_factory=utcnow)

    def label(self) -> str:
        return self.kind.value + (f" ({self.run_id})" if self.run_id else "")


# ----------------------------------------------------------------- data
class Case(BaseModel):
    """One case report. Text is never stored in git; `text` is filled only from the local data folder."""
    case_uid: str
    pmid: str
    year: int
    pool: Pool
    site: Optional[str] = None            # "A".."D" for training sites
    title: str = ""
    text_sha256: str
    gender: Optional[str] = None
    text: Optional[str] = None


class Doc(BaseModel):
    """A document in the RAG store (case report or guideline), versioned."""
    doc_id: str                            # stable id across versions, e.g. "GL-012" or a case_uid
    version: int = 1
    kind: str                              # "case" | "guideline"
    title: str
    text: str
    status: str = "active"                 # active | superseded | deleted
    effective_date: Optional[str] = None
    source: str = ""
    provenance: Provenance


class CacheEntry(BaseModel):
    key: str
    question: str
    answer: str
    source_docs: list[str] = []            # "doc_id@version"
    model_version: str
    created_at: str = Field(default_factory=utcnow)


class Answer(BaseModel):
    """What the assistant returns for one question (serving.assistant.answer)."""
    question: str
    text: str
    sources: list[str] = []                # "doc_id@version"
    cache_hit: bool = False
    model_version: str
    rag_snapshot_id: Optional[str] = None
    provenance: Provenance


# ----------------------------------------------------------------- requests
class Request(BaseModel):
    request_id: str
    type: RequestType
    target_ids: list[str]                  # case_uids, fact ids or guideline ids
    payload: dict[str, Any] = {}           # type-specific form fields
    requester_role: str
    authority_ok: bool                     # result of the SIMULATED authority check
    trigger: str = ""                      # Porter Box 2 step 1: withdrawal | erroneous_record | guideline_change | ...
    status: RequestStatus = RequestStatus.SUBMITTED
    created_at: str = Field(default_factory=utcnow)
    deadline: Optional[str] = None


class Lineage(BaseModel):
    """Everything a target touches (registry.lineage)."""
    target_id: str
    in_training: bool
    sites: list[str] = []
    manifests: list[str] = []              # manifest ids that contain the target
    adapters: list[str] = []
    model_versions: list[str] = []
    rag_docs: list[str] = []               # "doc_id@version"
    cache_keys: list[str] = []


# ----------------------------------------------------------------- models and runs
class RunInfo(BaseModel):
    run_id: str
    kind: str                              # F1_feasibility | R1_remove | R2_correct | R3_npo | ...
    fixture: bool = False
    model: str
    env: dict[str, Any] = {}
    code_sha256: Optional[str] = None
    manifest_sha256: Optional[str] = None
    seeds: list[int] = []
    settings: dict[str, Any] = {}
    started: Optional[str] = None
    finished: Optional[str] = None
    wall_seconds: Optional[float] = None
    gpu: Optional[str] = None
    outcome: str = "ok"


class ModelVersion(BaseModel):
    version_id: str
    base_model: str
    adapters: dict[str, str] = {}          # site -> adapter_id
    rag_snapshot_id: Optional[str] = None
    cache_epoch: int = 0
    parent_version: Optional[str] = None
    excluded_ids: list[str] = []           # case_uids removed by requests
    status: VersionStatus = VersionStatus.candidate
    role: str = ""                         # e.g. "original", "reference", "candidate:exact_retrain"
    artifact_sha256: Optional[str] = None
    run_id: Optional[str] = None
    provenance: Provenance


class ScoreRow(BaseModel):
    run_id: str
    model_version: str
    case_uid: str
    pool: str
    metric: Metric
    value: float


class ProbeRow(BaseModel):
    run_id: str
    model_version: str
    item_id: str                           # case_uid, fact id or guideline question id
    probe: str                             # extraction | direct | paraphrase | history | refusal_bypass
    prompt: str = ""
    output: str = ""
    judged: dict[str, Any] = {}            # e.g. {"old": False, "new": True, "refusal": False}
    value: Optional[float] = None          # e.g. ROUGE-L or log-prob margin


class RemediationResult(BaseModel):
    request_id: str
    method: str                            # rag_delete | refusal_wrapper | exact_retrain | npo | corrected_retrain | ...
    candidate_version: str
    provenance: Provenance
    cost: dict[str, Any] = {}              # wall_seconds, gpu
    approach: str = ""                     # Porter Box 1 "declared approach": exact | approximate | partitioned | retrieval | serving
    rationale: str = ""                    # Porter Box 2 step 5: "document the rationale"
    notes: str = ""


# ----------------------------------------------------------------- verification
class CheckResult(BaseModel):
    name: str
    layer: Layer
    status: CheckStatus
    value: Optional[float] = None
    threshold: Optional[str] = None        # human-readable rule, e.g. "within [2.31, 2.48]"
    reason: str
    provenance: Provenance


class Evidence(BaseModel):
    request_id: str
    candidate_version: str
    checks: list[CheckResult]
    raw: dict[str, Any] = {}               # numbers behind the charts (band, decoy shifts, ...)
    rules_sha256: str
    computed_at: str = Field(default_factory=utcnow)


class Verdict(BaseModel):
    request_id: str
    candidate_version: str
    verdict: VerdictName
    per_layer: dict[str, CheckStatus] = {}
    release: ReleaseDecision
    reasons: list[str]
    rules_sha256: str
    computed_at: str = Field(default_factory=utcnow)


class Certificate(BaseModel):
    request_id: str
    versions: dict[str, str]               # {"before": ..., "candidate": ..., "released": ...}
    verdict: Verdict
    evidence_sha256: str
    checks_run: list[str]
    not_covered: list[str]
    provenance_summary: dict[str, int]     # counts of LIVE / PRECOMPUTED / ...
    prev_cert_sha256: Optional[str] = None
    sha256: Optional[str] = None
    created_at: str = Field(default_factory=utcnow)
