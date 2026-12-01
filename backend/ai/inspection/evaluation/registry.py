"""Append-only JSON model candidate registry. Registry state does not activate inference."""
from __future__ import annotations
import hashlib, json, uuid
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
STATUSES={"NOT_TRAINED","TRAINED","EVALUATED","APPROVED_FOR_TESTING","REJECTED","RETIRED"}
TRANSITIONS={"NOT_TRAINED":{"TRAINED","REJECTED"},"TRAINED":{"APPROVED_FOR_TESTING","REJECTED"},
             "APPROVED_FOR_TESTING":{"EVALUATED","REJECTED","RETIRED"},
             "EVALUATED":{"REJECTED","RETIRED"},"REJECTED":{"RETIRED"},"RETIRED":set()}

def _sha256(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()

def attach_artifact(candidate: dict[str,Any], artifact_path: str|Path) -> dict[str,Any]:
    """Return a candidate with a digest computed from an existing local artifact."""
    path=Path(artifact_path)
    if not path.is_file(): raise FileNotFoundError("Model artifact must exist before registry attachment")
    row=json.loads(json.dumps(candidate))
    row["artifact_location"]=str(path.resolve())
    row["artifact_sha256"]=_sha256(path)
    return row

def create_candidate(*, name: str, version: str, architecture: str, task_type: str,
                     categories: list[str], dataset_version: str, training_config: dict[str,Any],
                     artifact_location: str|None=None, status: str="NOT_TRAINED") -> dict[str,Any]:
    from ai.inspection.taxonomy import BY_ID
    if status!="NOT_TRAINED": raise ValueError("New candidates must begin as NOT_TRAINED")
    if not name.strip() or not version.strip() or not dataset_version.strip(): raise ValueError("Model, version and dataset version are required")
    if not categories or any(c not in BY_ID or c=="UNCERTAIN" for c in categories): raise ValueError("Supported categories must be known damage categories")
    return {"model_id":str(uuid.uuid4()),"name":name,"version":version,"architecture":architecture,"task_type":task_type,
        "supported_categories":categories,"dataset_version":dataset_version,"training_config":training_config,
        "artifact_location":artifact_location,"evaluation_metrics":None,"evaluation_report":None,
        "created_at":datetime.now(timezone.utc).isoformat(),"evaluation_status":"NOT_EVALUATED",
        "approval_status":"NOT_APPROVED","status":status,"history":[{"status":status,"at":datetime.now(timezone.utc).isoformat()}]}

def transition_candidate(candidate: dict[str,Any], status: str, *, evaluation_report: dict[str,Any]|None=None,
                         reviewer_id: str|None=None, reviewer_role: str|None=None,
                         approval_reference: str|None=None, rationale: str|None=None) -> dict[str,Any]:
    if status not in TRANSITIONS.get(candidate.get("status"),set()): raise ValueError(f"Invalid model registry transition to {status}")
    row=json.loads(json.dumps(candidate))
    if status=="EVALUATED":
        if row.get("approval_status")!="APPROVED_FOR_TESTING":
            raise ValueError("Held-out testing requires prior approval for this test protocol")
        if not evaluation_report or evaluation_report.get("dataset_version")!=row.get("dataset_version") or evaluation_report.get("model_id")!=row.get("model_id"):
            raise ValueError("Evaluation report must match this model and dataset version")
        row["evaluation_metrics"]=evaluation_report
        row["evaluation_report"]=evaluation_report.get("report_location")
        if not row["evaluation_report"]:
            raise ValueError("Evaluation report must have a traceable report_location")
        row["evaluation_status"]="EVALUATED"
    if status=="APPROVED_FOR_TESTING":
        if (not row.get("artifact_location")
                or not re.fullmatch(r"[a-fA-F0-9]{64}",str(row.get("artifact_sha256") or ""))):
            raise ValueError("Testing approval requires a traceable artifact SHA-256")
        artifact=Path(row["artifact_location"])
        if not artifact.is_file() or not hmac_compare(_sha256(artifact),row["artifact_sha256"].lower()):
            raise ValueError("Registered model artifact is unavailable or its SHA-256 changed")
        if reviewer_role not in {"DEPARTMENT_ADMIN","SUPER_ADMIN"} or not reviewer_id or not approval_reference or not rationale:
            raise ValueError("Testing approval requires an authorized reviewer role, identity, evidence reference, and rationale")
        row["approval_status"]="APPROVED_FOR_TESTING"
    row["status"]=status
    event={"status":status,"at":datetime.now(timezone.utc).isoformat()}
    if status=="APPROVED_FOR_TESTING":
        event.update(reviewer_id=reviewer_id,reviewer_role=reviewer_role,
            approval_reference=approval_reference,rationale=rationale)
    row["history"].append(event)
    return row

def append_candidate(path: str|Path, candidate: dict[str,Any]) -> None:
    """Append immutable candidate versions to a JSONL registry; never overwrite an ID."""
    target=Path(path); target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        existing=[json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
        if any(row.get("model_id")==candidate.get("model_id") for row in existing): raise ValueError("Candidate version already exists; create a new model version")
    with target.open("a",encoding="utf-8") as stream: stream.write(json.dumps(candidate,sort_keys=True)+"\n")

def append_candidate_transition(path: str|Path, candidate: dict[str,Any]) -> None:
    """Append a new immutable status snapshot for a candidate already in the registry."""
    target=Path(path)
    if not target.is_file(): raise FileNotFoundError("Model candidate registry does not exist")
    rows=[json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
    previous=next((row for row in reversed(rows) if row.get("model_id")==candidate.get("model_id")),None)
    if previous is None: raise ValueError("Candidate must be created before status updates")
    if previous.get("dataset_version")!=candidate.get("dataset_version") or previous.get("artifact_sha256")!=candidate.get("artifact_sha256"):
        raise ValueError("Candidate update cannot change dataset or artifact identity")
    if previous.get("status")==candidate.get("status") or len(candidate.get("history",[]))<=len(previous.get("history",[])):
        raise ValueError("Candidate update must append a new valid lifecycle transition")
    with target.open("a",encoding="utf-8") as stream: stream.write(json.dumps(candidate,sort_keys=True)+"\n")

def get_candidate(path: str|Path, model_id: str) -> dict[str,Any]:
    target=Path(path)
    if not target.is_file(): raise FileNotFoundError("Model candidate registry does not exist")
    for line in reversed(target.read_text(encoding="utf-8").splitlines()):
        if line.strip():
            row=json.loads(line)
            if row.get("model_id")==model_id: return row
    raise KeyError("Model candidate was not found")

def hmac_compare(left: str,right: str) -> bool:
    import hmac
    return hmac.compare_digest(left,right)

