"""Fail-closed lookup for a reviewed, evaluated model artifact in the candidate registry."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_approved_candidate(
    *, registry_path: str | Path, model_id: str, artifact_path: str | Path,
    artifact_sha256: str, model_version: str | None, labels: list[str], approval_reference: str,
) -> dict[str, Any]:
    """Return the latest registry snapshot only if it matches the configured artifact.

    APPROVED_FOR_TESTING is evidence of human approval for the locked test protocol,
    not production certification. EVALUATED means that protocol actually ran.
    """
    path = Path(registry_path)
    if not path.is_file():
        raise ValueError("Configured model registry is unavailable.")
    candidate: dict[str, Any] | None = None
    try:
        with path.open("r", encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                row = json.loads(line)
                if isinstance(row, dict) and row.get("model_id") == model_id:
                    candidate = row
    except (OSError, json.JSONDecodeError):
        raise ValueError("Configured model registry could not be read.") from None
    if candidate is None:
        raise ValueError("Configured model candidate is not registered.")
    if (candidate.get("status") != "EVALUATED"
            or candidate.get("approval_status") != "APPROVED_FOR_TESTING"
            or candidate.get("evaluation_status") != "EVALUATED"
            or not candidate.get("evaluation_report")):
        raise ValueError("Configured model candidate has not passed its approved evaluation workflow.")
    approval = next((event for event in candidate.get("history", [])
        if event.get("status") == "APPROVED_FOR_TESTING"), None)
    evaluation = candidate.get("evaluation_metrics")
    if (not approval or not approval.get("reviewer_id")
            or approval.get("reviewer_role") not in {"DEPARTMENT_ADMIN", "SUPER_ADMIN"}
            or not approval.get("approval_reference") or not approval.get("rationale")
            or approval.get("approval_reference") != approval_reference):
        raise ValueError("Configured model candidate lacks matching authorized testing approval evidence.")
    if (not isinstance(evaluation, dict) or evaluation.get("split") != "testing"
            or evaluation.get("model_id") != model_id
            or evaluation.get("model_version") != model_version
            or evaluation.get("dataset_version") != candidate.get("dataset_version")
            or evaluation.get("report_location") != candidate.get("evaluation_report")):
        raise ValueError("Configured model candidate lacks matching held-out evaluation evidence.")
    if candidate.get("version") != model_version or candidate.get("artifact_sha256") != artifact_sha256.lower():
        raise ValueError("Configured model metadata does not match the registry candidate.")
    try:
        registered_path = Path(candidate["artifact_location"]).resolve(strict=True)
        configured_path = Path(artifact_path).resolve(strict=True)
    except (KeyError, OSError, RuntimeError):
        raise ValueError("Registered model artifact is unavailable.") from None
    if registered_path != configured_path:
        raise ValueError("Configured model path does not match the registry candidate.")
    if candidate.get("supported_categories") != labels:
        raise ValueError("Configured model labels do not match the registry candidate.")
    if candidate.get("task_type") != "image_classification":
        raise ValueError("Registered candidate is not an image classifier.")
    return candidate
