# Phase 3D Dataset Management

## Delivery status

Phase 3D is being delivered incrementally. **Increments 1 and 2 are implemented:** authenticated collection metadata CRUD, collection-bound ZIP imports, persisted import/image metadata, private image downloads, department/jurisdiction checks, and audit events. This is not the complete multi-user dataset system. Annotation assignment/review, readiness APIs, release approval, export, and dataset-management UI do not exist yet.

## Existing application roles

The current backend `UserRole` enum is `citizen`, `field_worker`, `department_admin`, and `super_admin`. State Admin, District Admin, and Municipal Admin roles from the Phase 3D proposal are not implemented. Increment 1 allows only Department Admin and Super Admin collection operations; citizens and field workers receive 403.

Department Admin authorization intersects the user's explicit active jurisdiction memberships/descendants with the active department mandate using the existing `accessible_jurisdiction_ids` dependency. Collection creation requires the selected department to be the administrator's own department, the selected jurisdiction to be in effective scope, and an exact active department-to-jurisdiction link. Super Admin has system-wide user scope but still must select an active department and a jurisdiction explicitly linked to it. This ownership pair is also enforced by a database composite FK. Collection department and jurisdiction cannot be changed with PATCH. Out-of-scope detail reads return 404.

## Authenticated collection and import endpoints

All routes require `Authorization: Bearer <access_token>`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/datasets?limit=50&offset=0` | Paginated scoped collection list |
| POST | `/api/v1/datasets` | Create a collection with name, optional description, department ID, jurisdiction ID |
| GET | `/api/v1/datasets/{collection_id}` | Read a visible collection |
| PATCH | `/api/v1/datasets/{collection_id}` | Update name, description, or active/archived state |
| POST | `/api/v1/datasets/{collection_id}/imports` | Synchronously validate and import one ZIP bundle |
| GET | `/api/v1/datasets/{collection_id}/imports?limit=50&offset=0` | List collection-scoped imports |
| GET | `/api/v1/datasets/{collection_id}/imports/{import_id}` | Read scoped status and sanitized summary |
| GET | `/api/v1/datasets/{collection_id}/images?limit=50&offset=0&import_id=...` | List scoped image metadata |
| GET | `/api/v1/datasets/{collection_id}/images/{image_id}` | Read scoped image metadata |
| GET | `/api/v1/datasets/{collection_id}/images/{image_id}/download` | Authorized private attachment download |

Only existing `department_admin` and `super_admin` roles may use these routes. Department Admin access is restricted to their active department and effective jurisdiction memberships; Super Admin collection access still requires the explicit active department/jurisdiction link. Citizens and Field Workers are denied. Collection, department, jurisdiction, uploader, and storage keys are server-derived. Out-of-scope IDs return 404. Do not send ownership changes in update requests. Duplicate names within one department/jurisdiction return 409. See generated Swagger `/docs` and [API_DOCUMENTATION.md](API_DOCUMENTATION.md).

## Storage and migration

Alembic `0007_dataset_collections` adds collection metadata; `0008_dataset_imports` adds `dataset_imports` and `dataset_images`, scope-bound composite FKs, unique storage keys, collection-local SHA-256 uniqueness, status checks, and lookup indexes. Both revisions are additive and have no backfill. Downgrade from 0008 deletes all import/image metadata (private files are not deleted by Alembic); back up metadata and separately preserve or remove corresponding private files under an approved retention process. Existing Phase 3C offline data is not silently imported.

## ZIP validation, rights, and private storage

The application adapter calls the Phase 3C `ai.inspection.dataset.acquisition.import_zip` service; it does not extract archive paths. Defaults are 100 MiB compressed archive, 500 MiB total uncompressed, 2,001 entries (including the manifest), 1,000 images, 10 MiB per file, 5 MiB manifest, and 100:1 maximum compression ratio. Decoded images must be JPEG, PNG, or WebP, 32–8,000 pixels per dimension, and at most 30 million pixels. Actual bytes are bounded while reading entries; archive names, file types, extension/content match, full decoding, hashes, duplicates, and quality are checked by the shared service. Configure stricter limits where needed. A reverse proxy/web server must also cap request body size because multipart parsing can spool data before route code runs.

Processing is bounded and synchronous. Each request records `PROCESSING`, then atomically promotes accepted files from a private staging directory before committing `COMPLETED`; processing errors are marked `FAILED`, and staging/promoted files are cleaned where the failure is observable. Invalid archives produce a failed import summary; valid archives with rejected images can complete with those rejections recorded. The local `DATASET_STORAGE_DIR` is private application storage, not production object storage. It must be absolute, outside the web root, excluded from source control, access-controlled, backed up, and covered by a retention/deletion policy. Deployments need request-size limits and storage monitoring.

New images are always `PENDING_VERIFICATION`, annotation `PENDING`, and training eligible count zero. A manifest assertion or consent reference is not an independent rights decision. Citizen-source images require documented purpose-specific consent to pass intake, but still remain pending verification. This API never copies complaint images from complaint storage. SHA-256 and near-duplicate matching are scoped to the collection; cross-collection duplicate detection is not implemented. Rejection summaries contain generated references rather than archive filenames or paths. Downloads require the same authorization check and return attachment disposition, `nosniff`, and `private, no-store` headers. No public URL is returned.

## Planned increments

1. **Complete:** collection metadata foundation and authorization tests.
2. **Complete:** collection-bound authenticated ZIP imports and image metadata/download authorization, reusing Phase 3C validation. Newly imported images remain pending and private.
3. **Complete in Phase 3D Increment 3:** database-backed purpose-specific rights decisions, consent evidence, expiry/revocation, annotation task assignment, independent review, disagreement/adjudication, history and readiness.
4. **Complete in Phase 3D Increment 3:** immutable versioned manifest snapshots, independent release approval, eligibility rechecks and audited authorized export. Release approval does not activate training.
5. **Complete in Phase 3D Increment 3:** responsive administrator and field-worker workspaces using the authenticated APIs, with loading/empty/error/success states. Browser verification is pending because the root frontend manifest/dependencies are absent in this checkout.

Each increment adds direct API tests and updates this document and project status. Do not assume later capabilities exist until documented as implemented and tested.

## Phase 3D Increment 3: database governance workflow

Alembic `0009_dataset_governance` adds append-only rights review events, scoped annotation tasks/submissions/review events, immutable release snapshots, and export logs. Rights states are `PENDING_VERIFICATION`, `VERIFIED`, `REJECTED`, `EXPIRED`, and `REVOKED`. Only a pending decision can be verified/rejected; verified rights can later expire or be revoked. Each decision records reviewer, timestamp, evidence reference, purpose-specific consent reference where applicable, and rationale. Rights status does not imply annotation verification.

Citizen complaint images require documented purpose-specific consent for training use; viewing the private image grants no permission. The release readiness check requires a specific license and permission reference, documented consent for citizen-sourced images, a present private file, and an independently verified/adjudicated non-`UNCERTAIN` label. Rights and annotation histories are separate, and actions also write ordinary application audit events (not tamper-proof). Annotation reviewers cannot review their own submission; disagreement requires a different category and an authorized third party must adjudicate. The original annotator and dissenting reviewer cannot adjudicate.

Release manifests are canonical JSON snapshots with SHA-256 hashes and unique collection versions. Approval is by a different authorized manager; the server verifies hash and current image rights/annotation state. Export is limited to approved releases and rechecks file hashes, rights and annotations, and records archive/manifest hashes in the export log. No model training or activation is triggered. Migration downgrade deletes governance history/releases/tasks/export records; back up the database first. Backend verification: **102 passed, 0 failed, 1 skipped**; the skip is the opt-in PostgreSQL/PostGIS runtime integration test. The frontend production build and Playwright could not run in this checkout because the root Vite `package.json` and root `node_modules` are missing. PostgreSQL/PostGIS runtime is not validated by this increment.

## Rights and citizen media boundary

Phase 3C offline import, rights, annotation, readiness, training and model registry commands remain supported. Their workstation OS-account policy is not used by web users. There is no conversion/import command that automatically brings offline ledgers into this database yet. A future bridge must import one immutable version, validate file hashes and source metadata again, preserve ledger actors/history, map each source organization to a database department and jurisdiction, and reject unmatched ownership. It must not export complaint images from the existing private upload store. Complaint submission is not training consent; use purpose-specific documented consent and verified rights before any citizen image can enter a dataset.

## Audit and operations

Collection create/update actions use existing `audit_logs`. These records are not inherently tamper-proof. Production operation requires restricted database roles, log retention, protected signing keys if cryptographic tamper evidence is needed, independent backups, and access reviews. No dataset image contents or local filesystem paths are returned by collection endpoints.

## Current verification

Increment 2 verification is recorded in `PROJECT_STATUS.md`. PostgreSQL/PostGIS runtime remains unverified; frontend was not changed or browser-tested in this increment.
