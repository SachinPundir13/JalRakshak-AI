# Phase 3C: Department Dataset Acquisition

## Purpose and boundary

For current source screening and per-class acquisition targets, see [Phase 7B Data Source Review](PHASE_7B_DATA_SOURCE_REVIEW.md). This document remains the operating guide for controlled intake and annotation.

This phase adds controlled, offline dataset intake and review tooling. It does not create a public upload API, dataset-management web UI, database tables, or a trained model. It does not copy citizen complaint storage automatically. Intake ZIPs, reports, ledgers, releases, checkpoints, experiment artifacts, and model weights belong in IT-managed private storage and are excluded from source control.

### Phase 3D application boundary

The authenticated Phase 3D workspace supports department/jurisdiction-scoped collections and imports, private image review, separate rights verification, independent annotation review/adjudication, readiness, immutable release approval, and audited export. It does not invoke model training or automatically import the offline CLI ledgers. A collection or successful import does not imply rights verification, label verification, a valid model-training split, or training eligibility.

## Intake package

A ZIP contains exactly one root `manifest.json` or `manifest.csv` and image files. Each image record needs `image_path`, `source_organization`, `source_type`, `source_reference`, `source_license`, `permission_reference`, `intended_usage`, and `group_id`. Citizen complaint source rows additionally require purpose-specific documented consent and a consent reference. The importer accepts JPEG, PNG, and WebP only, validates decoded image format and dimensions, MIME/extension agreement, SHA-256, perceptual hash, and image quality. It does not extract archive paths; stored files receive generated private names. Archive, entry, image, and pixel limits are enforced. Unknown/invalid metadata is rejected; all accepted images remain pending rights and annotation review, with zero training eligibility.

Run commands from `backend/` in PowerShell. First copy and securely edit `ai/inspection/dataset/operator-policy.example.json` into an IT-managed policy file outside the repository. The example is not an identity provider. The policy maps the current workstation OS account to a stable actor ID, role, and authorized source organizations; protect it and all dataset directories using OS ACLs. Policy entries are not application JWTs, and these commands are supported only on controlled workstations.

```powershell
$env:PYTHONPATH = (Get-Location).Path
python -m ai.inspection.dataset.import_department_zip `
  --archive D:\secure\incoming\department-batch.zip `
  --storage-root D:\secure\jalrakshak\intake `
  --records-file D:\secure\jalrakshak\intake-records.jsonl `
  --operator-policy D:\secure\jalrakshak\operator-policy.json `
  --report D:\secure\jalrakshak\reports\batch-v1.json
```

Import is immutable by dataset version. Use a new version and cleanly staged archive to correct a batch; do not edit imported originals or intake records by hand. The report summarizes rejections, exact duplicates, suspected near duplicates, and human review queues. It does not expose local image storage paths, but remains private because it contains operational identifiers.

## Rights and duplicate governance

A Department Administrator scoped to the source organization (or Super Administrator) records a rights decision only after reviewing the actual source authorization, license, permission reference, intended use, restrictions, and retention conditions. `VERIFIED` means those specific matters were checked; it is not a generic assertion that every use is lawful. Revocation, expiry, and rejection are append-only events. Each rights/duplicate JSONL event is SHA-256 chained and checked before a further event is appended or read. Preserve ledger files, backups, permissions, and their hash chains together. A suspected perceptual duplicate stays quarantined until a reviewer records `DISTINCT` or `SAME_IMAGE`; confirmed duplicates are excluded from a later release.

```powershell
python -m ai.inspection.dataset.manage_review rights --records D:\secure\jalrakshak\intake-records.jsonl --ledger D:\secure\jalrakshak\rights.jsonl --image-id IMAGE_ID --operator-policy D:\secure\jalrakshak\operator-policy.json --status VERIFIED --reason "Reviewed department source and training permission" --evidence-reference "permission-register-ref"
python -m ai.inspection.dataset.manage_review duplicate --records D:\secure\jalrakshak\intake-records.jsonl --ledger D:\secure\jalrakshak\duplicates.jsonl --image-id IMAGE_ID --operator-policy D:\secure\jalrakshak\operator-policy.json --decision DISTINCT --reason "Independent capture; visible scene differs"
```

## Annotation and independent review

A department-scoped administrator assigns each task to an active, scoped annotator using `manage_annotations.py assign`; the assigned actor alone may read/submit that task. The image is re-hashed when assigned and read. A separate reviewer must independently submit a category. Agreement verifies the category; disagreement requires a separate adjudicator with a written rationale. Review can request re-annotation or reject the work. Submissions and snapshots preserve earlier history; never alter old snapshots. `UNCERTAIN` is allowed as a human decision but is excluded from classifier training. Read [AI_ANNOTATION_GUIDE.md](AI_ANNOTATION_GUIDE.md) before labeling.

```powershell
python -m ai.inspection.dataset.manage_annotations assign --records D:\secure\jalrakshak\intake-records.jsonl --storage-root D:\secure\jalrakshak\intake --ledger D:\secure\jalrakshak\annotations.jsonl --image-id IMAGE_ID --operator-policy D:\secure\jalrakshak\operator-policy.json --annotator-id ANNOTATOR_ACTOR_ID
python -m ai.inspection.dataset.manage_annotations annotate --records D:\secure\jalrakshak\intake-records.jsonl --ledger D:\secure\jalrakshak\annotations.jsonl --image-id IMAGE_ID --operator-policy D:\secure\jalrakshak\operator-policy.json --category LEAKAGE --notes "Visible spray from pipe joint"
python -m ai.inspection.dataset.manage_annotations review --records D:\secure\jalrakshak\intake-records.jsonl --ledger D:\secure\jalrakshak\annotations.jsonl --image-id IMAGE_ID --operator-policy D:\secure\jalrakshak\operator-policy.json --category LEAKAGE --notes "Independent label"
```

These commands record decisions, but do not provide an image-review GUI. A controlled workstation annotation tool must call the assigned-image helper to retrieve image bytes for the currently assigned operator; do not use a general-purpose public file-sharing service to pass images around.

The OS-account policy is a local control, not equivalent to online identity assurance. The Python helpers can be invoked directly by a process that can import the module and write the private ledgers. Restrict workstation logins, policy edits, Python execution, and dataset filesystem access to authorized operators; use audit/backup controls. This phase does not claim server-side JWT/RBAC for the offline workflow.

## Candidate release, splits, readiness

Generate a candidate manifest from one explicit immutable version after decisions. Then run the existing preparation step; it re-decodes every image, checks source hashes and annotation/rights metadata, detects duplicates, and assigns whole related groups to splits.

```powershell
python -m ai.inspection.dataset.build_release_manifest --dataset-version dept-v1 --records D:\secure\jalrakshak\intake-records.jsonl --rights-ledger D:\secure\jalrakshak\rights.jsonl --annotation-ledger D:\secure\jalrakshak\annotations.jsonl --duplicate-ledger D:\secure\jalrakshak\duplicates.jsonl --output D:\secure\jalrakshak\candidates\dept-v1.json
python -m ai.inspection.dataset.prepare --manifest D:\secure\jalrakshak\candidates\dept-v1.json --images-root D:\secure\jalrakshak\intake --output D:\secure\jalrakshak\releases --seed 2026
python -m ai.inspection.run_experiment readiness --manifest D:\secure\jalrakshak\releases\dept-v1\manifest.json --categories LEAKAGE,PIPE_DAMAGE
```

Use the actual generated release-manifest path from preparation output. Readiness defaults to 100 verified training examples per class, 10 independent validation groups per class, and 20 independent held-out test groups per class. These are conservative project gates, not evidence of model quality or universal statistical sufficiency. A ready set still requires source/site/device/subgroup review and an approved evaluation plan. Related image groups must not cross splits. No district or category counts should be represented as population prevalence.

## Training and locked test

The local runner uses a frozen MobileNetV3-Small feature extractor and trains a classification head. It does not download pretrained weights; operators must supply a locally acquired checkpoint with a traceable source, license, and verified SHA-256. It uses CPU, deterministic seeds/algorithms where supported, bounded epochs/batch size, training and validation only for fitting/model selection, and stores a hash-linked experiment report/artifact/registry candidate. Test paths are not opened during training. Held-out evaluation is a separate command and a report lock prevents repeated test use at the same output location. Misclassified sample IDs stay in private report output.

At least two fully ready classes, including `LEAKAGE`, are required: a one-class softmax classifier would always emit its sole label and cannot provide meaningful damage-vs-other classification. `UNCERTAIN` is not treated as the negative class. This means a leakage-only dataset is insufficient for this classifier; collect independently verified non-leakage categories or choose and validate a different method before training.

Torch/torchvision are optional and are not installed in the currently verified environment. See [AI_TRAINING_GUIDE.md](AI_TRAINING_GUIDE.md) for setup. No training or test evaluation occurred in Phase 3C.

## Existing complaint images and privacy

Complaint uploads stay within the application’s existing authenticated image routes and jurisdiction rules. This offline workflow does not expose a new download endpoint or bypass those checks. Do not manually export citizen images to dataset storage unless purpose-specific consent, legal/departmental authority, retention, minimization, and access review have all been approved and recorded. Remove personal data where the defect evidence remains useful. Ordinary photographs do not show contamination, potability, cause, or repair urgency.

## Verification status

- Implemented: ZIP validation and private intake, scoped local operator allow-list, rights/duplicate event ledgers, annotation assignment/review/adjudication, release candidate builder, readiness gates, gated local training and held-out evaluator.
- SQLite/backend tests: see `PROJECT_STATUS.md` for the exact current run.
- Training/evaluation execution: not run; no authorized data and no PyTorch/torchvision in this environment.
- PostgreSQL/PostGIS: the project context reports a successful controlled migration integration run against a disposable PostgreSQL 19/PostGIS 3.7 database. This acquisition review did not run migrations or connect to PostgreSQL. No schema changes were made.
