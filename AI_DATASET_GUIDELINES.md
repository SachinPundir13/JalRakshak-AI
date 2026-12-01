# AI dataset and annotation guidelines

The categories and examples are centralized in [backend/ai/inspection/taxonomy.py](backend/ai/inspection/taxonomy.py). Keep `UNCERTAIN` available when evidence is ambiguous. Annotate only visible evidence; photographs cannot establish contamination, potability, cause, or repair urgency. There is **no authorized dataset and no trained model**.

## Sources, consent and rights

Do not automatically use complaint uploads for training. Citizen complaint images require documented, purpose-specific consent and approved usage rights before inclusion. Confirm licence scope for public images and authorization for department-owned images. Do not treat internet accessibility as a licence. Include only records with approved annotation status in a released manifest. Keep source, rights, consent, annotator, timestamp and dataset version traceable.

Store approved research copies in access-controlled dataset storage, separate from private complaint uploads and source control. Remove or obscure faces, vehicle registration plates, house numbers and unrelated personal information when doing so preserves the relevant evidence. Honor consent withdrawal and retention requirements before building a new release.

## Annotation and review

Use the stable IDs in the taxonomy. Describe what is visible, not inferred causes. `UNCERTAIN` is valid for obstructed, irrelevant, low-quality or ambiguous frames. The Phase 3C offline annotation workflow records assigned annotators, independent reviews, disagreements, adjudication, re-annotation and rejection as history. See [AI_ANNOTATION_GUIDE.md](AI_ANNOTATION_GUIDE.md). A single-label classifier is not a complete description of images containing multiple defects.

## Organization and splits

Use immutable versioned releases with `training`, `validation`, and `testing` splits. Keep images from the same event, asset, capture burst, or visit in one split. The validator detects exact SHA-256 matches and near duplicates using 64-bit perceptual hashes across splits. Manually inspect candidates and document split changes under a new dataset version. Do not tune on the final test split.

See [backend/ai/inspection/dataset/README.md](backend/ai/inspection/dataset/README.md), `manifest_schema.json`, and `validation.py` for the manifest and release checks. No images are downloaded, created, or labeled as training data by the application.

## Phase 3B offline curation

The offline command in `backend/ai/inspection/dataset/prepare.py` additionally validates bytes on disk, checks format/dimensions/quality, verifies declared hashes, reports exact/near duplicates, excludes unverified or rights-incomplete examples, and writes deterministic group-aware split files under an immutable dataset-version directory. Set `group_id` to the incident, asset visit, burst, or source batch. Related images and perceptual near-duplicates are kept in the same split and near-duplicates are sent for review. Inspect the emitted report before use; source files are never deleted.

Annotation history is append-only through `AnnotationRecord` and `transition_annotation` in `workflow.py`. Only a separate reviewer can verify an annotation. Release manifests use approved (verified) annotation status; pending, in-progress, rejected, uncertain, and unsupported examples do not silently enter classifier splits. Category-specific criteria are in `taxonomy.py`.

Every released record now requires `source_license` and `source_permission_reference`. Citizen records additionally require a documented consent reference. Unknown/unverified values fail release validation. Controlled, non-extracting ZIP intake and append-only rights/duplicate ledgers are documented in [AI_DATASET_ACQUISITION.md](AI_DATASET_ACQUISITION.md). Readiness defaults are 100 training examples, 10 independent validation groups, and 20 held-out test groups per category; these are workflow gates and not guarantees of model quality. Current readiness and experiment reports are [AI_DATASET_READINESS_REPORT.md](AI_DATASET_READINESS_REPORT.md) and [AI_MODEL_EXPERIMENT_REPORT.md](AI_MODEL_EXPERIMENT_REPORT.md). The current repository contains no authorized dataset; see `AI_DATASET_REPORT.md`.

## Phase 3D application state

The first authenticated application slice supports department/jurisdiction-scoped collection metadata only. It does not yet store imported images or authorize image downloads; use the Phase 3C offline process until later API increments are implemented. Offline ledgers are not automatically merged with application state. See [AI_DATASET_MANAGEMENT.md](AI_DATASET_MANAGEMENT.md) for the controlled future handoff boundary.
