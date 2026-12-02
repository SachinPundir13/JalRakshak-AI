# Demo and Dataset Readiness Report

**Assessment date:** 2026-11-25  
**Application:** JalRakshak AI root React/Vite frontend and FastAPI backend  
**Overall demo status:** Ready for a synthetic-data demonstration with documented limits. Not ready for live database-backed operations or model training.

## PostgreSQL/PostGIS diagnosis

- Intended Compose service: `postgres`, image `postgis/postgis:16-3.4`, loopback host port 5432, persistent named volume `jalrakshak_postgres_data`; a separate disposable `postgres-test` profile uses port 55432 and tmpfs.
- Application default points at `localhost:5432/jalrakshak`; no backend `.env` or `compose.env` was present (example files only). Credentials were not printed.
- Docker, Podman, `psql`, and `pg_ctl` are unavailable in this environment. No PostgreSQL process was found, and a TCP probe to `127.0.0.1:5432` failed (`TcpTestSucceeded: False`). Therefore the exact current blocker is that no local server/container runtime/client is available to start or inspect PostgreSQL. Credentials and any external database status remain **Unknown**.
- Alembic source history is linear, has one head, and reaches `0009_dataset_governance`. `alembic heads` and `alembic history` passed. No live database migration status or schema was inspected; PostgreSQL/PostGIS runtime verification is **Not tested**. The opt-in integration test was skipped.
- No database settings or data were modified. No migrations were run against PostgreSQL, and no database/volume reset or downgrade was attempted.

## Dataset readiness observations

Counts below distinguish repository-local controlled files from inaccessible database-backed records. A local zero does not imply a database zero.

| Measure | Database | Local controlled workspace |
|---|---|---|
| Collections/imports and statuses | Unknown | Not applicable; no database dump/fixture records were present |
| Imported image records; valid/invalid/duplicate images | Unknown | Zero files in the inspected dataset storage/intake/release directories |
| Rights states (pending, verified, rejected, expired, revoked) | Unknown | Unknown as file-based states; no local release/rights ledger was found |
| Annotation tasks/submissions/verified/rejected labels | Unknown | Unknown as file-based states; no local annotation ledger was found |
| Category labels / UNCERTAIN | Unknown | Zero local release-manifest records; this is not a DB count |
| Approved releases and image counts | Unknown | Zero local approved release manifests found |
| Model registry/candidate/artifacts | Not inspectable from DB | Zero repository-local JSONL registry and model artifact files found |
| Referenced image file existence/hash consistency | Unknown | No DB references to check; no controlled stored image files found |

The directory inspection found no `backend/dataset_storage`, root `dataset_storage`, upload directories, dataset image/release directories, SQLite database files, release manifests, model registry JSONL, or `.pt`/`.pth`/`.onnx`/`.safetensors` model artifacts. Schema/readme templates are not dataset records. The database-backed readiness endpoint cannot be queried without a database, so no database count is reported as zero.

## Synthetic governance workflow

The existing API integration tests use temporary SQLite databases and generated synthetic PNG/ZIP fixtures; they do not represent citizen images or actual training data. The end-to-end governance scenario verifies collection/import, pending rights, authorized rights verification/history, worker task assignment/submission, prevention of self-review, disagreement and independent adjudication, readiness counts, non-eligible release denial, release manifest SHA-256 integrity, creator self-approval denial, independent approval, approved export/audit record, and that revoking rights blocks a later export. Other tests cover duplicate import handling, invalid ZIP paths, tenant isolation, corrupted file exclusion, and failure cleanup.

- Dataset governance/import/collection focused suite: **17 passed**.
- Full backend suite: **115 passed, 1 skipped, 0 failed**. The skip is the opt-in PostgreSQL/PostGIS integration test. **216 warnings** remain (framework deprecations).
- Synthetic test releases/exports were created only in isolated temporary test storage and were cleaned by test fixtures. No citizen images were exported and no training was run.

## Application and browser verification

- Root TypeScript check: `npm run typecheck` — **Passed**, exit code 0.
- Root production build: `npm run build` — **Passed**, exit code 0. Vite warns that chunks exceed 500 kB and Lucide `use client` directives are ignored; these did not fail the build.
- Focused standard-page teardown check: **1 passed**, final summary printed, exit code 0.
- Focused assistant/avatar check: **1 passed**, final summary printed, exit code 0. It loads the existing GLB, observes Idle/Nod/Talk and repeated transitions, checks Hindi/English interaction and mobile width, and checks for console/page errors.
- Full Playwright suite: **16 passed**, final summary printed (`16 passed (1.1m)`), exit code 0. Tests use intercepted/synthetic API responses and do not validate live backend integration or external map tile services.
- Migration history check: **Passed**; one head `0009_dataset_governance`. SQLite migration coverage ran as part of the backend suite. PostgreSQL/PostGIS runtime: **Not tested**.

### Playwright teardown change

The preview server child process remained alive after all test cases because its stdin stream stayed open after the HTTP listener was closed. It held the Node event loop, preventing Playwright from finishing teardown and printing its summary. The runner now owns the preview process through an explicit global setup/teardown, sends a shutdown command, closes stdin, gracefully closes the HTTP server, waits for the child exit, and surfaces abnormal shutdown as an error. There is no forced `process.exit` timer or swallowed teardown failure. Both a standard page and the WebGL assistant focused test and the full suite now exit normally.

## Rights and release eligibility findings

- The application’s readiness and release code checks stored file hashes, accepted image status, current verified rights, source license and permission reference, documented purpose-specific consent for citizen complaint images, independently verified/adjudicated annotations, resolved taxonomy category (excluding `UNCERTAIN` and conflicting unresolved labels), and independent release approval.
- Synthetic endpoint tests confirm these controls in SQLite. Production database constraints/runtime and real private storage state have not been verified.
- Approved real release count: **Unknown** in the database; **Zero** locally observed manifest files. This report does not claim that the entire application has zero approved releases.

## Remaining risks and training feasibility

- Live PostgreSQL/PostGIS, schema status, database counts, and DB-to-file hash reconciliation remain unverified until a database is made safely available.
- The project has no inspected local authorized dataset or model artifact. Training is **not feasible based on the available evidence**; actual database-backed eligibility remains **Unknown**. No model training, PyTorch installation, inference evaluation, citizen-image export, or AI performance claim was made.
- Production still requires PostgreSQL/PostGIS runtime verification, secured private storage and backup/reconciliation, malware scanning, rights evidence review, and deployment/security controls. The full browser suite is a mock-API frontend suite, not a production integration test.

