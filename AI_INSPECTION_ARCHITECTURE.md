# AI-assisted infrastructure inspection architecture

## Current capability and limits

The application includes image validation, normalization, configurable OpenCV readability checks, a TorchScript adapter, persisted inspection records and an authorized human-review workflow. **No trained model or dataset is shipped or configured by default.** Default inspection records are explicitly marked `model_type=demo`, have no predicted category or confidence score, and do not enter the pending model-review count. A configured TorchScript model is considered operational only after a department supplies and evaluates its artifact, taxonomy ordering, version and evaluation protocol. A softmax value is a model score, not a calibrated probability.

Image readability is independent from damage inference. Blur, brightness, contrast, dimensions and a combined heuristic score guide retaking/review only; thresholds are adjustable through backend environment configuration and are not universal quality standards. Poor-quality input never yields a damage class by itself. Ordinary photographs cannot determine contamination or potability.

## Modules

- `backend/ai/inspection/taxonomy.py`: stable category identifiers, descriptions and positive/negative annotation examples, including `UNCERTAIN`.
- `backend/ai/inspection/dataset/`: JSON manifest contract and validation for annotation completeness, rights/consent, paths, dataset versions, exact duplicate hashes and near-duplicate split isolation.
- `backend/ai/inspection/preprocessing/image_quality.py`: OpenCV readability assessment. Upload continues if this assessment cannot run; the response marks it unavailable.
- `backend/ai/inspection/inference/base.py` and `demo.py`: replaceable engine contract and honest no-model implementation.
- `backend/app/services/vision/pipeline.py`: existing image validation, preprocessing and optional TorchScript classifier adapter. No filesystem model path is exposed by APIs.
- `AIInspection` and `AIInspectionReview`: stored inference metadata/output and append-only review events. Inspection ownership uses a composite complaint/jurisdiction foreign key; the service verifies the image belongs to the same complaint.

## Workflow

1. Complaint image upload validates signature and decoded format, re-encodes into private storage and returns a best-effort readability assessment. It never adds the image to a dataset.
2. An authenticated complaint participant may request inspection of an image on a complaint they can access. Field Workers must have a matching assignment; Department Administrators are restricted to effective department/jurisdiction scope.
3. The configured engine returns model metadata and output, or a `demo` result with no finding. The API stores a jurisdiction-bound inspection record; model outputs begin pending review while demo results use `not_applicable`.
4. Department Administrators and Super Administrators can read the scoped review queue and record `confirmed`, `rejected`, or `uncertain` decisions with category and notes. Each decision creates an `ai_inspection_reviews` review-history row and an audit event.
5. Review never changes complaint status, priority, assignment, water-quality state, or maintenance state.

Citizens can view their own inspection history but cannot approve it. Field Workers can view inspection results only for assigned complaints and do not receive administrator review notes. Complaint image URLs still pass through the existing authorization-protected file endpoint.

## API surface

- `GET /api/v1/vision/status`: safe model availability and taxonomy metadata; no private paths.
- `POST /api/v1/vision/analyze`: existing non-persistent one-off analysis endpoint.
- `POST /api/v1/vision/complaints/{complaint_id}/images/{image_id}/inspections`: create a persisted inspection for an authorized complaint image.
- `GET /api/v1/vision/complaints/{complaint_id}/inspections`: authorized complaint history with bounded pagination.
- `GET /api/v1/vision/inspections/{inspection_id}`: authorized inspection detail.
- `GET /api/v1/vision/reviews`: Department Administrator/Super Administrator review queue, filtered by state and bounded pagination.
- `POST /api/v1/vision/inspections/{inspection_id}/reviews`: record a human decision.
- `GET /api/v1/vision/analytics`: database aggregates scoped to authorized jurisdictions and separated by demo/model source.

Swagger at `/docs` is the source of truth for generated schemas. Dataset manifest validation is offline/internal; no public dataset-ingestion endpoint exists.

## Model replacement and evaluation

The optional adapter accepts a TorchScript model returning `[1, N]` logits aligned exactly with configured `VISION_MODEL_LABELS`. Inference requires an explicit model path, version, checksum, approval reference, registry path and registry candidate ID. The latest matching registry snapshot must be EVALUATED and carry `APPROVED_FOR_TESTING`; artifact path, digest, version and ordered labels must match. The loader checks the artifact hash before loading. `APPROVED_FOR_TESTING` documents approval to run a locked evaluation, not production certification. No model is configured in the current checkout, so the application remains in no-prediction demo mode. Keep artifacts and registry outside public paths/source control. See `AI_MODEL_EVALUATION.md` and `backend/ai/inspection/evaluation/README.md`.

PostgreSQL/PostGIS runtime behavior remains unverified. SQLite is the currently available automated test database; it is not evidence of production database readiness.

## Phase 3B: dataset and model evaluation boundary

The offline dataset preparation utility is `backend/ai/inspection/dataset/prepare.py`; it layers file/hash/quality/governance checks and group-aware deterministic splits onto Phase 3A validation. It leaves source images untouched and refuses to overwrite an existing release version. Annotation transitions retain actor/timestamp history and require independent verification. Dataset governance is local/offline; no dataset-management API or new database table was added.

Evaluation utilities are in `backend/ai/inspection/evaluation/metrics.py`; the JSONL candidate registry is in `registry.py`. Metrics are only accepted for the testing split and are tied to model and dataset version. Phase 4 connects the inference loader to an explicit EVALUATED registry snapshot, but no candidate is currently available or activated. `APPROVED_FOR_TESTING` is not production approval. The offline training runner remains blocked until an authorized release passes data-readiness gates and compatible framework packages are supplied. Phase 3A demo mode, review workflow, and jurisdiction scopes remain intact.

## Phase 3C controlled acquisition and model experiment

`backend/ai/inspection/dataset/acquisition.py` performs bounded, non-extracting ZIP intake with generated private names, validation and rights/duplicate ledgers. `annotation_qc.py` implements assigned annotator tasks, independent review, disagreement adjudication, re-annotation and rejection. `operator_policy.py` checks the current OS account against a scoped local workstation allow-list for CLI actions. This is not application JWT/RBAC and is not an online data-management API. `build_release_manifest.py` creates a candidate from one immutable dataset version; existing dataset `prepare.py` creates a consolidated release `manifest.json` plus split JSONL exports, validates bytes/rights/labels, and assigns related groups without splitting them. Readiness is category-specific and reports blockers.

`backend/ai/inspection/training.py` contains a CPU MobileNetV3-Small baseline runner and separate held-out evaluator. It does not download weights, never opens test images for training, requires a checkpoint digest/source/license, and records experiment metadata and a registry candidate. The supervised classifier requires two ready classes including `LEAKAGE`; one-class training is rejected because its only softmax output would be tautological. Torch/torchvision are absent in the current environment, and no authorized images exist. No training or evaluation has run. Reports: `AI_DATASET_READINESS_REPORT.md` and `AI_MODEL_EXPERIMENT_REPORT.md`.

Phase 3D increment 1 adds `/api/v1/datasets` collection metadata CRUD using existing JWT/RBAC and effective jurisdiction scopes, plus migration `0007_dataset_collections`. It adds no image/import, rights, annotation, release, or export endpoint and no management frontend yet. The offline CLI and web collection state are not automatically synchronized. See `AI_DATASET_MANAGEMENT.md`.
