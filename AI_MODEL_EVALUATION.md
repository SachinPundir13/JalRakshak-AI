# AI model evaluation and release policy

## Current evidence

No authorized, verified damage-image dataset or trained candidate model was found in the controlled files available in this workspace. On 2026-11-24 the configured local PostgreSQL endpoint timed out, so database-backed collection/release counts remain unknown. The current evidence and limitations are in [AI_DATASET_READINESS_REPORT.md](AI_DATASET_READINESS_REPORT.md). Phase 3C adds an offline readiness gate and CPU MobileNetV3-Small training and held-out evaluation runner, but neither training nor evaluation has been run. There are no performance metrics to report. The default application remains in explicit no-prediction demo mode. Phase 4's inference loader now requires a matching EVALUATED registry snapshot with APPROVED_FOR_TESTING evidence and artifact/version/label/hash integrity; this testing approval is not production approval. See [AI_MODEL_EXPERIMENT_REPORT.md](AI_MODEL_EXPERIMENT_REPORT.md).

## Offline preparation

Run from `backend/` in the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m ai.inspection.dataset.prepare --manifest path\to\manifest.json --images-root path\to\controlled\dataset --output path\to\releases --seed 2026
```

The process checks paths, supported image formats, decode, dimensions, SHA-256, perceptual hashes, Phase 3A quality assessment, taxonomy, verified annotation, license/permission metadata, consent and exclusions. It leaves originals untouched. It emits a versioned report and `training.jsonl`, `validation.jsonl`, `testing.jsonl`. Existing output versions are never overwritten.

Every input intended for release must include source license, a permission-register reference, annotation identity and time, dataset version, cryptographic and perceptual hashes, rights status, and split-group metadata. Citizen images require purpose-specific documented consent and a reference. Unknown rights or missing verified labels are excluded. Do not export complaint uploads directly.

Related images should have a shared `group_id` (incident, asset visit, burst, or source batch). Deterministic group assignment uses the supplied seed and ratios; near duplicates are assigned with a shared group and flagged for manual inspection. Confirm group metadata and review the report before treating splits as independent. The final testing split must be locked before model work.

## Task choice

Image-level taxonomy labels support classification experiments for some categories. Visible leakage, pooled water and overflow may require specialist, temporal or localized approaches because scene context matters. Bounding-box annotations enable detection evaluation; pixel masks enable segmentation evaluation. `UNCERTAIN` is an abstention/human-review outcome, never a trained damage class. The utility `recommend_task` is advisory only.

The Phase 3C local runner is documented in [AI_TRAINING_GUIDE.md](AI_TRAINING_GUIDE.md). It refuses to train until readiness gates pass, requires at least two sufficiently represented classes including `LEAKAGE`, and needs a locally supplied checkpoint with verifiable hash, source, and license. It reads training and validation only; held-out evaluation is a separate locked step. Do not train on unverified annotations or evaluate on training data.

## Metrics and limitations

`ai.inspection.evaluation.metrics.classification_report` computes per-class precision/recall/F1/support, macro and support-weighted averages, confusion matrix, class support imbalance, latency summary and artifact size metadata. It rejects non-testing splits and, when records are supplied, requires verified labels matching the dataset release. Missing-class values remain null rather than being represented as successful performance.

The report includes accuracy, per-class precision/recall/F1/support, macro/weighted aggregates, confusion matrix, false-positive/negative counts by class, and latency summary. It explicitly marks calibration, confidence intervals and reviewed false-positive/false-negative examples unavailable unless separately supplied. Detection AP/mAP and segmentation IoU/Dice are unavailable without corresponding annotations and task-specific evaluators. Accuracy alone is not sufficient evidence. Test results must be generated once for the locked test release and not used for tuning.

## Registry and release gates

The append-only JSONL candidate registry records model ID/name/version, architecture, task, taxonomy classes, dataset version, training configuration, artifact location, evaluation report and state history. Existing IDs cannot be appended again; create a new version instead.

Allowed transitions are `NOT_TRAINED → TRAINED → APPROVED_FOR_TESTING → EVALUATED`, with rejection/retirement paths. Approval happens before opening the held-out test split and requires a reviewer, protocol reference, rationale, and artifact checksum. Evaluation then requires a report matching the model and dataset version. This administrative status is not production approval and does not connect to the live inference adapter.

Before any future inference integration, require rights review, independent annotation verification, locked group-aware splits, per-class and subgroup analysis, documented calibration/abstention, failure review, artifact checksum, reproducibility, security review, human oversight, and explicit operational approval. Existing Phase 3A demo and human-review paths remain unchanged.

At runtime, a model path alone is insufficient: configure `VISION_MODEL_APPROVED=true`, `VISION_MODEL_APPROVED_SHA256`, and `VISION_MODEL_APPROVAL_REFERENCE`. The adapter verifies the artifact hash before loading. These environment values are an explicit operator approval gate, not proof of regulatory or production certification. Leave them unset to retain demo behavior.

