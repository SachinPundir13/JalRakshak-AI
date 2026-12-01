# Phase 7A — First Damage Classifier Readiness

**Assessment date:** 2026-11-27  
**Decision:** **NOT READY — training and evaluation remain blocked.**  
**Scope:** Repository-local artifacts, the configured local development database (`jalrakshak_dev`) using a transaction explicitly set to read-only, and the existing training/runtime implementation. No other database was inspected.

## Dataset inventory

The database connection target was checked without displaying credentials. The connected database was confirmed as local `jalrakshak_dev`, environment `development`; `current_setting('transaction_read_only')` was `on`. The only public table was PostGIS `spatial_ref_sys`. There was no `alembic_version` table and no application or dataset-governance tables. Thus the counts below are zero **in this inspected database**, which is not initialized with the JalRakshak application schema. Other databases, including the previously used PostgreSQL integration database, were not inspected and their data remains unknown.

| Measure | `jalrakshak_dev` read-only inspection | Repository-controlled local artifacts |
|---|---:|---:|
| Dataset collections | 0 (table absent) | 0 found |
| Dataset imports | 0 (table absent) | 0 found |
| Accepted dataset image records | 0 (table absent) | 0 found |
| Approved release records | 0 (table absent) | 0 manifests found |
| Rights review records | 0 (table absent) | 0 local ledger/release records found |
| Annotation tasks / annotations / reviews | 0 (tables absent) | 0 local annotation records found |
| Export records | 0 (table absent) | 0 found |

The configured `DATASET_STORAGE_DIR` resolves inside the workspace to `backend/dataset_storage`; that directory is absent. `backend/uploads` and root `dataset_storage` are also absent. The repository search found only the dataset JSON Schema (`backend/ai/inspection/dataset/manifest_schema.json`), not a release manifest, split JSONL, registry, or classifier checkpoint. No image contents were opened or displayed. These local zero findings do not prove that other configured/external storage locations or databases are empty.

## Rights, governance, and category counts

There are no image or annotation tables in the inspected database, and no local records to count. Accordingly, every number below is zero in `jalrakshak_dev` and the inspected repository-controlled workspace; data in other stores is unknown.

| Category | Independently verified annotations |
|---|---:|
| LEAKAGE | 0 |
| PIPE_DAMAGE | 0 |
| TAP_DAMAGE | 0 |
| TANK_OVERFLOW | 0 |
| TANK_DAMAGE | 0 |
| CORROSION | 0 |
| VALVE_DAMAGE | 0 |
| OTHER_DAMAGE | 0 |
| UNCERTAIN | 0 |

Current image-rights counts in the inspected database: `PENDING_VERIFICATION` 0, `VERIFIED` 0, `REJECTED` 0, `EXPIRED` 0, `REVOKED` 0. Rights review event counts and citizen-consent evidence counts are also 0 because their tables are absent. This is not evidence that consent was reviewed elsewhere.

No annotation has completed independent verification or adjudication in the inspected sources. The application’s governance rules require rights verification before annotation assignment, separate image-rights and label-review decisions, and independent review. Pending, rejected, expired, revoked, or unreviewed data cannot be used.

## Release integrity and split leakage

- **Approved release manifest:** none found in the inspected database or local controlled workspace. Manifest hash verification and referenced-file/hash checks therefore had no release records to evaluate; they are **not passed**.
- **Image file/hash integrity:** no database references or controlled dataset files were available to check. This is **not verified**.
- **Train/validation/test splits:** no split manifest or split JSONL was present. Group, exact-duplicate, path, and perceptual-hash leakage checks are **not assessable** for real data.
- Existing `validate_manifest` checks split assignment, repeated paths/content hashes, near-duplicate perceptual hashes, and required rights/annotation metadata. The trainer readiness gate requires, per selected trainable category, at least 100 verified training examples, 10 independent validation groups, and 20 independent testing groups. The baseline also requires at least two damage categories including `LEAKAGE`; `UNCERTAIN` is not trainable. The release/split gates are not satisfied because no eligible records exist.
- The database-backed release manifest currently records eligible image and annotation evidence but does not itself provide the offline trainer’s complete split manifest. A versioned, audited split artifact with source/group provenance and leakage checks is still required before training.

## Training environment

| Check | Observed result |
|---|---|
| Python | CPython 3.14.3 |
| PyTorch | Not installed |
| torchvision | Not installed |
| OpenCV | `opencv-python-headless` 4.14.0.94 |
| Pillow | 12.3.0 |
| NumPy | 2.5.5 |
| GPU | NVIDIA GeForce RTX 3050 6GB Laptop GPU; 6144 MiB reported; driver 591.66 |
| Recommended optional pair | PyTorch 2.14.1 + torchvision 0.29.1; official Windows CPU wheels support the project's CPython 3.14 runtime |
| CUDA/PyTorch compatibility | Not applicable to the current CPU-only training code; CUDA was not checked because PyTorch is absent |
| RAM | Could not be measured: Windows CIM access was denied in this run |
| Free disk | 45.96 GiB free on C: at this update |
| Configured inference model/checkpoint | None; model approval flag is false and no registry is configured |

The existing baseline imports both PyTorch and torchvision, and the configured backend environment has neither. This update pins an official compatible CPU pair, PyTorch 2.14.1 and torchvision 0.29.1, in the optional `requirements-vision.txt`. Official PyTorch compatibility tables list CPython 3.14 support for this release line, and torchvision 0.29.1 is paired with PyTorch 2.14.1. This establishes a documented install target, not a local import/runtime verification: no package was downloaded or installed.

The MobileNetV3-Small runner is currently documented as CPU-only, uses 224-pixel inputs, and defaults to 5 epochs and batch size 8; it requires a trusted local checkpoint with source, license, and SHA-256. It will not use the detected GPU as currently implemented. The current environment cannot execute the trainer because framework dependencies and an approved checkpoint are absent. RAM availability could not be checked, and no training resource estimate is claimed.

## Eligibility decision and blockers

**NOT READY.** The following independent gates fail or remain unknown:

1. No initialized application database containing dataset records was available at the configured development connection; other database contents are unknown.
2. No controlled local dataset storage, accepted image records, rights-verified records, purpose-specific consent evidence, or independent verified annotations were found.
3. No approved versioned release, verified manifest hash, or matching on-disk image hashes exist in inspected sources.
4. No train/validation/test split manifest exists, so group/duplicate leakage and category coverage cannot be established.
5. All eight damage categories have zero locally verifiable independently reviewed examples. `UNCERTAIN` is also absent and is excluded from training.
6. PyTorch and torchvision are missing. A compatible CPU version pair is documented but not installed or import-tested.
7. No approved local MobileNetV3-Small checkpoint, model registry entry, or inference approval is configured.
8. Current system RAM could not be measured.

### Minimum next actions

1. Initialize/use an explicitly approved non-production application database and its authorized jurisdiction-scoped dataset-management workflows. Inventory only aggregate counts and do not copy citizen complaint images into training by default.
2. Acquire images with documented source licenses and usage permission. For citizen-originated images, obtain and review explicit purpose-specific consent. Independently verify rights; exclude rejected, pending, expired, and revoked records.
3. Complete human annotation and independent review/adjudication. Preserve source/event/group identifiers so related captures remain together.
4. Create an immutable, independently approved release. Verify every stored file against its recorded SHA-256. Produce the offline versioned training manifest and train/validation/test splits; run exact/near-duplicate and group-leakage checks.
5. Define the required class set. For each selected class, meet the existing 100 training / 10 validation-group / 20 test-group gates; the current baseline requires at least two classes including `LEAKAGE`. If the target is all eight damage categories, satisfy those gates for all eight rather than narrowing silently.
6. Select an approved Python/PyTorch/torchvision combination for a CPU-first run or separately revise/validate the currently CPU-only runner for GPU. Record package versions, driver/CUDA information, RAM and disk capacity. Supply a trusted, licensed, hashed MobileNetV3-Small-compatible checkpoint.
7. After explicit training approval, use the existing validation-only model selection and a locked held-out test set once. Report per-class precision/recall/F1 and support, confusion matrix, latency, artifact hash/size, limitations, and human-review requirements. Keep inference disabled until evaluation and operational approval are separately accepted.

## Focused checks and changes

- Dataset workflow and model-registry tests: **21 passed, 0 failed**, exit code 0. These use test fixtures and are not evidence of real dataset readiness.
- No training, evaluation, dependency installation, migration, or application behavior change was performed.
- Database access was read-only to local `jalrakshak_dev`; no database records were modified. No other database was accessed.
- Only this readiness report was created. No images, identities, personal information, or consent evidence are included.

**Current model status:** no trained or production-approved infrastructure-damage model is demonstrated. The application should remain in prediction-free demo mode.
