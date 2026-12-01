import json

import pytest

from ai.inspection.inference.registry import load_approved_candidate


def _candidate(artifact, digest):
    return {
        "model_id": "model-123",
        "name": "reviewed-baseline",
        "version": "baseline-1",
        "architecture": "torchvision.mobilenet_v3_small",
        "task_type": "image_classification",
        "supported_categories": ["LEAKAGE", "PIPE_DAMAGE"],
        "dataset_version": "release-1",
        "artifact_location": str(artifact.resolve()),
        "artifact_sha256": digest,
        "status": "EVALUATED",
        "approval_status": "APPROVED_FOR_TESTING",
        "evaluation_status": "EVALUATED",
        "evaluation_report": "evaluation.json",
        "evaluation_metrics": {"split":"testing","model_id":"model-123","model_version":"baseline-1","dataset_version":"release-1","report_location":"evaluation.json"},
        "history": [{"status":"APPROVED_FOR_TESTING","reviewer_id":"admin-1","reviewer_role":"SUPER_ADMIN","approval_reference":"review-123","rationale":"Locked evaluation protocol reviewed."}],
    }


def test_runtime_registry_accepts_only_matching_evaluated_candidate(tmp_path):
    artifact = tmp_path / "model.ts"
    artifact.write_bytes(b"test-artifact")
    digest = __import__("hashlib").sha256(artifact.read_bytes()).hexdigest()
    registry = tmp_path / "registry.jsonl"
    registry.write_text(json.dumps(_candidate(artifact, digest)) + "\n", encoding="utf-8")

    candidate = load_approved_candidate(
        registry_path=registry,
        model_id="model-123",
        artifact_path=artifact,
        artifact_sha256=digest,
        model_version="baseline-1",
        labels=["LEAKAGE", "PIPE_DAMAGE"],
        approval_reference="review-123",
    )

    assert candidate["evaluation_status"] == "EVALUATED"
    assert candidate["approval_status"] == "APPROVED_FOR_TESTING"


@pytest.mark.parametrize("change", [
    {"status": "TRAINED"},
    {"approval_status": "NOT_APPROVED"},
    {"evaluation_status": "NOT_EVALUATED"},
    {"history": []},
    {"evaluation_metrics": {}},
    {"artifact_sha256": "0" * 64},
    {"version": "other-version"},
    {"supported_categories": ["PIPE_DAMAGE", "LEAKAGE"]},
])
def test_runtime_registry_rejects_unreviewed_or_mismatched_candidates(tmp_path, change):
    artifact = tmp_path / "model.ts"
    artifact.write_bytes(b"test-artifact")
    digest = __import__("hashlib").sha256(artifact.read_bytes()).hexdigest()
    registry = tmp_path / "registry.jsonl"
    registry.write_text(json.dumps({**_candidate(artifact, digest), **change}) + "\n", encoding="utf-8")

    with pytest.raises(ValueError):
        load_approved_candidate(
            registry_path=registry,
            model_id="model-123",
            artifact_path=artifact,
            artifact_sha256=digest,
            model_version="baseline-1",
            labels=["LEAKAGE", "PIPE_DAMAGE"],
            approval_reference="review-123",
        )


def test_runtime_registry_latest_snapshot_is_fail_closed(tmp_path):
    artifact = tmp_path / "model.ts"
    artifact.write_bytes(b"test-artifact")
    digest = __import__("hashlib").sha256(artifact.read_bytes()).hexdigest()
    registry = tmp_path / "registry.jsonl"
    approved = _candidate(artifact, digest)
    retired = {**approved, "status": "RETIRED"}
    registry.write_text("\n".join(json.dumps(row) for row in (approved, retired)), encoding="utf-8")

    with pytest.raises(ValueError):
        load_approved_candidate(
            registry_path=registry,
            model_id="model-123",
            artifact_path=artifact,
            artifact_sha256=digest,
            model_version="baseline-1",
            labels=["LEAKAGE", "PIPE_DAMAGE"],
            approval_reference="review-123",
        )
