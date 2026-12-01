# Inspection dataset tooling

This package provides a release manifest validator and offline preparation workflow. It does not fetch data, expose an API, delete originals, or automatically include complaint images.

- `manifest_schema.json`: strict release metadata schema.
- `validation.py`: Phase 3A release validation, taxonomy, rights, safe paths, SHA-256 and cross-split duplicate checks.
- `workflow.py`: annotation event history, governance report, image validation, group-aware deterministic splits and immutable output generation.
- `prepare.py`: command-line preparation entry point.
- `acquisition.py` and `import_department_zip.py`: bounded, private department ZIP intake; source rights stay pending until a scoped operator records a decision.
- `operator_policy.py`, `manage_review.py`, and `manage_annotations.py`: controlled workstation allow-list plus append-only rights, duplicate, assignment, review and adjudication commands. This local policy is not application JWT/RBAC.
- `annotation_qc.py`: assigned image checks, independent reviews, disagreement handling and annotation snapshots.
- `build_release_manifest.py` and `readiness.py`: explicit-version candidate generation and per-category training/evaluation gates.

Keep originals in controlled storage, outside Git and separate from private upload storage. Record the event/asset/burst/source group. Unknown license or permission, missing consent for citizen-source data, unverified labels, corrupt/unsupported files, duplicates and `UNCERTAIN` are excluded from classifier release; exclusions are reported without deleting files. Quality warnings and suspected near duplicates require human review. Check split groups and leakage report before release.

Manifest paths are relative to the controlled images root. Do not include private filesystem locations or complaint storage keys. The manifest is a dataset-governance artifact and must itself have access controls.

`prepare.py` writes report JSON, split JSONL files, and a consolidated release `manifest.json`. The manifest can then be checked with `python -m ai.inspection.run_experiment readiness`. The local baseline is in `backend/ai/inspection/training.py`; it will not download weights and requires an approved local checkpoint, sufficient rights-cleared examples in at least two categories (including `LEAKAGE`), and compatible PyTorch/torchvision packages. See the repository's `AI_DATASET_ACQUISITION.md`, `AI_ANNOTATION_GUIDE.md`, and `AI_TRAINING_GUIDE.md` for operator workflow.

No authorized images currently exist. `AI_DATASET_REPORT.md` records that actual availability. The workflow tests use generated synthetic fixtures only; no test fixture is a training record.

