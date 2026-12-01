# Installation and local development

## Requirements

- Node.js 20 LTS or newer and npm.
- Python 3.11 or newer (the backend dependencies should also be checked against the selected deployment runtime).
- PostgreSQL 16 with PostGIS 3.4 for the provided Docker Compose development service, or a compatible PostgreSQL/PostGIS deployment.
- Docker Engine/Desktop with the Compose plugin (optional; needed only for the local container setup below).
- A database role that can create the database schema and enable/use PostGIS during migrations.

The backend endpoint tests use SQLite and do not require PostgreSQL. SQLite does not validate PostGIS spatial SQL or GiST index behavior.

## 1. Frontend

From the repository root:

```powershell
npm ci
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm run dev
```

The canonical application is the root React/Vite app, served at `http://localhost:5173`. This root package manifest was reconstructed from the existing root source and configuration; it is not copied from the separate Next.js app in `frontend/`. Set `VITE_API_BASE_URL` in `.env` if the API is hosted somewhere else. Only non-secret browser configuration belongs in `VITE_*` variables. The `predev` and `prebuild` scripts copy only the existing `frontend/public/models/jalrakshak_avatar.glb` into the Vite public output path `public/models/jalrakshak_avatar.glb`; the original asset remains in place and unchanged. The generated copy is ignored by Git.

## 2. Backend and database

In a second PowerShell window:

```powershell
Set-Location backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

### Local PostgreSQL/PostGIS using Docker Compose

From the repository root:

```powershell
if (-not (Test-Path compose.env)) { Copy-Item compose.env.example compose.env }
# Edit compose.env and replace POSTGRES_PASSWORD with a local development secret.
docker compose --env-file compose.env up -d postgres
docker compose --env-file compose.env ps
docker compose --env-file compose.env exec postgres psql -U jalrakshak -d jalrakshak -c "SELECT PostGIS_Full_Version();"
```

The Compose service initializes PostGIS, binds only to localhost, checks readiness with `pg_isready`, and stores database files in the named volume `jalrakshak_postgres_data`. The SQL init script only runs when the data directory is first initialized. Keep `compose.env` private; it is not committed. `docker compose down` keeps the volume; `docker compose down -v` deletes the local database.

Set `DATABASE_URL` in `backend/.env` to the same credentials, for example `postgresql+psycopg://jalrakshak:replace-with-a-local-development-password@localhost:5432/jalrakshak`. For passwords containing URL-special characters, URL-encode the password portion. Generate a unique JWT secret (at least 32 random characters in production). Alternatively, create a PostgreSQL database and role manually and install PostGIS. Run from `backend/`:

```powershell
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

`0001_initial` eagerly imports GeoAlchemy2 only for PostgreSQL before creating ORM metadata tables. GeoAlchemy2 registers its SQLAlchemy table DDL listeners during package import; loading it before `create_all()` ensures the `before_create` listener saves the per-table state expected by `after_create`. `SpatialPoint` also handles GeoAlchemy2's dialect-free TypeDecorator probe and exposes the existing `spatial_index=False` setting on the wrapper. PostgreSQL compilation remains `Geometry(POINT,4326)`; SQLite remains `VARCHAR(80)`. The PostgreSQL integration test checks both geometry definitions and GiST indexes. Local regression tests pass, but PostgreSQL/PostGIS runtime verification remains pending until the opt-in test succeeds against its disposable database. Do not use the development database for migration experiments.

API liveness: `http://localhost:8000/health` (does not test dependencies). API readiness: `http://localhost:8000/health/ready` (read-only database `SELECT 1`; returns 503 with a generic response when the database is unavailable). Interactive API docs: `http://localhost:8000/docs`.

To bootstrap the first super administrator, temporarily set `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` (16+ characters), and optionally `BOOTSTRAP_ADMIN_NAME` in the backend environment, then run `python -m app.bootstrap_admin`. Remove these values after bootstrap. Public registration always creates a citizen. Super administrator accounts are not publicly self-registerable.

### One-time local interview-demo bootstrap

For a local portfolio demonstration, use `python -m app.demo_bootstrap`. It creates `DEMO State > DEMO District > DEMO Municipality > DEMO Ward`, the `DEMO Water Board`, and one super administrator, department administrator, field worker, and citizen. It also adds synthetic sample records for dashboards, GIS, assignments, maintenance, and water-quality views. Water-quality rows are labeled `synthetic_demo`; their notes state that they are illustrative, not sensor readings or a safety determination.

The command never runs at server startup. It refuses non-development environments, non-loopback PostgreSQL hosts, databases other than `jalrakshak_dev` or a local `*_demo` database, and migration state other than `0009_dataset_governance`. It does not reset records or update existing accounts. By default, new passwords are entered through hidden prompts, must be unique and at least 16 characters, and are never printed or saved. Stable sample identifiers make reruns additive and idempotent; conflicting accounts stop setup.

Set `DEFAULT_JURISDICTION=demo-ward` in `backend/.env` (the example file already uses this value), apply migrations if needed, then run from `backend/`:

```powershell
$env:JALRAKSHAK_LOCAL_DEMO_BOOTSTRAP = "true"
.\.venv\Scripts\python.exe -m app.demo_bootstrap
Remove-Item Env:\JALRAKSHAK_LOCAL_DEMO_BOOTSTRAP
```

The prompts default to `demo.superadmin@example.in`, `demo.admin@example.in`, `demo.worker@example.in`, and `demo.citizen@example.in`; choose other local addresses if needed. Keep passwords in a password manager. Citizen signup resolves to the active `demo-ward`; admin and worker access remains jurisdiction-scoped. Example records and coordinates are synthetic, not official infrastructure information.

For a newly created local database where you want random passwords available once on disk, use `python -m app.demo_bootstrap --generate-credentials-file .demo-credentials.txt` instead of the interactive prompt. It refuses to overwrite the file and refuses if the default accounts already exist. The file is Git-ignored and contains plaintext passwords; keep it private, optionally restrict it with your OS file permissions, move the passwords to a password manager, then remove the file yourself. The default hidden-prompt mode does not create this file.

AI inspection remains prediction-free unless a valid approved model is configured. Without one, the inspection stores image-quality results but returns no damage category or confidence. Upload a user-supplied image to a complaint to demonstrate that workflow. No AI prediction is seeded.

For the local interview demo provisioned above, the DEMO hierarchy, department, role accounts, and `DEFAULT_JURISDICTION=demo-ward` are already configured; public registration creates a citizen scoped to that ward. For a separate tenant or non-demo environment, an authorized administrator must create the State â†’ District â†’ Municipality â†’ Ward hierarchy, an active Department, and its jurisdiction links through the jurisdiction/department API, then configure `DEFAULT_JURISDICTION` to an active jurisdiction with a unique name or code. For an existing database, read [SECURITY.md](SECURITY.md) and [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) and reconcile unresolved historical rows using an authoritative mapping before granting department access.

## 3. Optional vision runtime

The default installation supports an explicitly labeled no-prediction demonstration mode. OpenCV is included in backend requirements for image readability checks; those checks report blur, brightness, contrast, dimensions and a configurable heuristic score, not infrastructure damage. If OpenCV assessment is unavailable, upload remains accepted and marks quality assessment unavailable.

To load a real classifier, install a compatible PyTorch/Torchvision pair from the approved package source and configure `VISION_MODEL_PATH` to a TorchScript model. The model must match an immutable candidate in `VISION_MODEL_REGISTRY_PATH` / `VISION_MODEL_REGISTRY_ID`; the latest registry snapshot must be `EVALUATED`, have `evaluation_status=EVALUATED`, and retain `approval_status=APPROVED_FOR_TESTING`. The registered artifact path, version, ordered category IDs, and SHA-256 must match `VISION_MODEL_PATH`, `VISION_MODEL_VERSION`, `VISION_MODEL_LABELS`, and `VISION_MODEL_APPROVED_SHA256`. Also set `VISION_MODEL_APPROVED=true` and a traceable `VISION_MODEL_APPROVAL_REFERENCE`. Any missing or mismatched evidence leaves inference unavailable in the explicit no-prediction demo mode. Registry approval for testing is not production certification. The runtime verifies the registered artifact hash before loading. Quality thresholds are `VISION_QUALITY_MIN_BLUR_SCORE`, `VISION_QUALITY_MIN_BRIGHTNESS`, `VISION_QUALITY_MAX_BRIGHTNESS`, `VISION_QUALITY_MIN_CONTRAST`, and `VISION_QUALITY_MIN_DIMENSION`. No model or dataset is bundled.

Revision `0006_ai_inspections` adds persistent model/demo inspection and human-review records. SQLite tests exercise the migration and API. Its downgrade drops the new tables and therefore deletes their inspection/review data. PostgreSQL/PostGIS was unverified at that phase; the Phase 6 project context later reports a full controlled migration integration run, as noted in the production checklist below.

## 4. Optional synthetic GIS seed

After migrations, you can seed synthetic prototype locations in a non-production environment:

```powershell
$env:GIS_ALLOW_SYNTHETIC_SEED = "true"
python -m app.seed_gis
Remove-Item Env:\GIS_ALLOW_SYNTHETIC_SEED
```

The seeder refuses production and refuses to seed a second time once synthetic complaints exist. Records are flagged synthetic. Do not treat them as public infrastructure reports.

## 5. JalSaathi avatar

The supplied model is stored at `frontend/public/models/jalrakshak_avatar.glb` and is served by the root Vite application at `/models/jalrakshak_avatar.glb`. Keep the source asset at that location; Vite's root predev/prebuild copy script copies only that named file. The model includes `Idle`, `Nod`, and `Talk` clips. The assistant plays Idle while waiting, Nod to acknowledge a submitted help request, and Talk during browser speech synthesis, then returns to Idle. Talk animation is not lip-synchronized. Text-to-speech and speech recognition are browser/OS features; recognition availability and installed Hindi voices vary by browser and device. If the asset is missing or a required animation clip cannot be loaded, the assistant reports the issue and retains its visual fallback.

## Verification

From the repository root:

```powershell
npm run build
```

### Browser journeys (Playwright)

Install the pinned project dependencies and Chromium once, then run the browser journeys from the repository root:

```powershell
npm ci
npx playwright install chromium
npm run test:e2e
```

Playwright builds and serves the production frontend bundle. The tests use isolated synthetic accounts and intercept API responses; they do not connect to the configured backend or any production database. OpenStreetMap tile requests are blocked. Browser geolocation/permission behavior is mocked. The suite verifies citizen complaint journeys with/without coordinates, manual map selection and denial handling, field-worker status flow, admin dashboard/quality/GIS access, loading/API-error/empty states, a citizen route guard, and a narrow mobile dashboard overflow smoke check. These tests validate browser behavior against fixtures, not live backend integration. `npm run test:e2e:ui` opens the interactive runner.

The preview server closes normally without forced process exit, and Playwright retries are disabled so a flaky first attempt cannot be reported as passing after a retry. The Phase 4 local demonstration verification on 2026-11-25 completed normally: **17 passed, 0 failed**, with a final summary and exit code 0. Browser journeys use isolated synthetic API fixtures; this is not a live-backend browser integration run.

From `backend/` with the virtual environment active:

```powershell
python -m pytest -q
```

The backend suite keeps in-memory SQLite coverage and enables SQLite foreign-key enforcement. The migration suite tests an empty SQLite upgrade, a downgrade/re-upgrade with legacy-style rows, data preservation, integrity constraints, and spatial-index metadata. A successful SQLite run does not verify PostGIS execution plans or PostgreSQL DDL. Before deployment, run the same checks and GIS radius/viewport queries against a staging PostgreSQL/PostGIS instance.

### Dedicated disposable PostgreSQL/PostGIS test service

The `postgres-test` Compose profile uses PostGIS 16/3.4, a loopback-only port (55432 by default), a dedicated database/user, and a container-local `tmpfs` data directory. It does not share the development database's persistent volume. The container data disappears when the test container is removed. From the repository root:

```powershell
if (-not (Test-Path compose.env)) { Copy-Item compose.env.example compose.env }
# Edit the two local passwords; keep compose.env private.
docker compose --env-file compose.env --profile test up -d postgres-test
docker compose --env-file compose.env --profile test ps
docker compose --env-file compose.env --profile test exec postgres-test psql -U jalrakshak_test -d jalrakshak_phase2e_test -c "SELECT PostGIS_Full_Version();"

$env:POSTGRES_TEST_DATABASE_URL = "postgresql+psycopg://jalrakshak_test:replace-with-a-separate-local-test-password@127.0.0.1:55432/jalrakshak_phase2e_test"
$env:POSTGRES_TEST_CONFIRM_DATABASE = "jalrakshak_phase2e_test"
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_postgres_integration.py
# The integration test performs empty base-to-head migrations, spatial/ownership checks,
# API jurisdiction checks, and a supported downgrade/re-upgrade data-preservation check.
$env:DATABASE_URL = $env:POSTGRES_TEST_DATABASE_URL
.\.venv\Scripts\python.exe -m alembic current
Remove-Item Env:\DATABASE_URL
Remove-Item Env:\POSTGRES_TEST_DATABASE_URL
Remove-Item Env:\POSTGRES_TEST_CONFIRM_DATABASE
Set-Location ..
```

The exact confirmation name, `_test` suffix, explicit loopback host, no URL query string, and empty-schema checks are mandatory. The integration test migrates and writes synthetic test rows, downgrades to the supported historical boundary, then re-upgrades; it leaves the service database at Alembic head. Do not point these variables at production or any database with operational records. To reset only this ephemeral test container between runs:

```powershell
docker compose --env-file compose.env --profile test stop postgres-test
docker compose --env-file compose.env --profile test rm -f postgres-test
docker compose --env-file compose.env --profile test up -d postgres-test
```

This removes the dedicated test container and its tmpfs data; it does not remove the normal PostgreSQL service or persistent development volume. Runtime verification was unavailable in the current environment because Docker, `psql`, and a local PostgreSQL listener were absent.

The migration test itself ensures Alembic starts at base and upgrades to head. Do not run `alembic upgrade head` on the empty database before pytest: the integration test intentionally refuses a non-empty schema. If separately validating migrations, use a separate disposable database and do not reuse the integration-test variables.

## Phase 3D dataset imports

Apply `alembic upgrade head` from `backend/` to apply revisions `0007_dataset_collections`, `0008_dataset_imports`, and `0009_dataset_governance`. These additive revisions do not import Phase 3C offline ledgers or image files. Configure `DATASET_STORAGE_DIR` in `backend/.env` to a private absolute path outside the web root for staging/production. Set the `DATASET_IMPORT_*` values to the deployment's approved upload, archive, image, decompression and rate limits; defaults are shown in `backend/.env.example`. Configure the reverse proxy/web server request-body cap to at most the chosen archive limit plus reasonable multipart overhead, and keep the API-side bound enabled.

Phase 3D Increment 3 provides the authenticated admin workspace at `/app/datasets` and the field-worker annotation queue at `/app/dataset-tasks`. It supports rights evidence review, separate annotation review/adjudication, database-backed readiness, independent release approval, and audited ZIP export. Citizen-source images remain ineligible without documented purpose-specific consent. These endpoints do not start model training. Back up the database before applying or downgrading migrations; downgrading `0009_dataset_governance` deletes rights/annotation histories, release manifests, and export logs. Run `backend/.venv/Scripts/python.exe -m pytest -q` from `backend/` for SQLite-backed API and migration tests. PostgreSQL/PostGIS verification status was pending at this phase; see the later Phase 6 controlled-run note above.

Downgrade from 0008 deletes import/image metadata and its created index, but not private files. Back up the database and independently preserve or remove private files under an approved retention procedure. Downgrade from 0007 also deletes collection metadata. Do not perform either downgrade as routine rollback without reviewing those data implications. ZIP imports are synchronous; no worker queue is required. The local filesystem backend is not production object storage. PostgreSQL/PostGIS runtime and production storage behavior remain unverified.

## Offline dataset curation and model experiments

Phase 3C dataset commands run from `backend/` in a separately controlled workstation environment. They do not require PostgreSQL and do not add database tables or application routes. Follow [AI_DATASET_ACQUISITION.md](AI_DATASET_ACQUISITION.md) and [AI_ANNOTATION_GUIDE.md](AI_ANNOTATION_GUIDE.md) for private storage, OS operator-policy setup, import, rights review, annotations, candidate release, and group-aware split creation. Keep all image data, ledgers, local reports, manifests, checkpoints, and experiment artifacts outside source control/web roots with IT-managed ACLs. No production complaint image is exported by the workflow.

Run `python -m ai.inspection.run_experiment readiness --manifest <release> --categories LEAKAGE,PIPE_DAMAGE` after `prepare.py`; the preparation step now writes both split JSONL files and the consolidated release `manifest.json`. Training requires a locally supplied, authorized MobileNetV3-Small-compatible checkpoint and a compatible PyTorch/torchvision pair. Select and install the pair for the approved Python and CPU/CUDA platform using the official PyTorch installation instructions; the repository intentionally does not pin one platform-dependent wheel pair. The current verified environment does not have torch or torchvision. Training and evaluation have not been run; see [AI_DATASET_READINESS_REPORT.md](AI_DATASET_READINESS_REPORT.md) and [AI_MODEL_EXPERIMENT_REPORT.md](AI_MODEL_EXPERIMENT_REPORT.md).

Auth security settings are configurable in `backend/.env`: login and registration IP/email limits and windows, upload byte and decoded-image dimension/pixel caps. The default limiter stores keyed counters in PostgreSQL/SQLite, so all production API workers must share the same database. The application uses Uvicorn's `request.client.host` and does not parse forwarding headers itself. Behind a reverse proxy, start Uvicorn with `--proxy-headers --forwarded-allow-ips=<exact-proxy-addresses>` (for example, `--forwarded-allow-ips=10.20.0.10,10.20.0.11`, replaced with the actual proxy source IPs). Do not use `*`; verify the proxy source and client-IP behavior in the deployment network before enabling it. Account verification remains a product decision because there is no approved email-delivery service or verification UX.

The integration suite command above does not connect to the regular development service. If Docker is not available, keep the test skipped; SQLite migration tests and SQL compilation are not PostgreSQL runtime evidence.

The GIS client uses viewport queries. `/gis/features` requires all four WGS84 bounds together, rejects viewports wider than 20Â° longitude or 15Â° latitude, caps each requested layer at 500 records, and reports `truncated=true` when additional matches exist. Zoom further to inspect a dense area. An omitted-bounds request remains available for API compatibility and is also capped, so it is not a complete export. There are no authoritative ward/district polygons or density surfaces.

## Offline AI dataset preparation

No authorized training dataset is included. Do not copy complaint upload storage into the dataset directory. After rights approval and independent annotation, keep source images in access-controlled storage and prepare a reviewed manifest that follows `backend/ai/inspection/dataset/manifest_schema.json`. Then from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m ai.inspection.dataset.prepare --manifest path\to\manifest.json --images-root path\to\controlled\images --output path\to\dataset-releases --seed 2026
```

The command creates a new `<dataset_version>` directory with a governance/quality report, train/validation/testing JSONL files, and consolidated `manifest.json` for readiness/training. It refuses to replace an existing version and never deletes source images. Give related images the same `group_id`; review all duplicate, quality and exclusion findings before using any output. Outputs may contain protected source references and must be access-controlled; do not commit actual manifests, images, releases or model artifacts. See `AI_DATASET_GUIDELINES.md`, `AI_DATASET_ACQUISITION.md`, `AI_MODEL_EVALUATION.md`, and the observed availability report `AI_DATASET_REPORT.md`.

## Production deployment checklist

Use [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md) for the controlled release, PostgreSQL backup/restore drill, health checks, logging, and network-security procedures. It is a baseline runbook; it does not provision production infrastructure.

- Configure HTTPS, production CORS origins, a unique `JWT_SECRET_KEY`, and secrets storage; do not expose backend settings through the frontend build.
- Use a supported PostgreSQL/PostGIS deployment and apply migrations in a controlled release job.
- Replace local upload storage with private object storage, access controls, malware scanning, limits, and retention/deletion policies.
- Decide and implement account verification with an approved email/identity channel and user flow; the current application has no delivery provider and does not enforce verification.
- Configure production auth rate limits, trusted proxy addresses, and shared-database capacity; the built-in counters are shared among workers using the same database but are not a substitute for edge/WAF controls.
- Review browser token storage and adopt an approved secure session strategy; refresh tokens rotate and can be revoked, but access/refresh JWTs are still held in browser local storage.
- Train/evaluate the vision model before enabling operational inference; route uncertain classifications for human review.
- Connect dashboards, quality visualizations, and insights to verified department systems and document data provenance.
- Set up monitoring, alerting, backups, restoration drills, audit log retention, incident response, accessibility, and security/privacy review.

The Phase 6 project context reports a successful controlled PostgreSQL 19/PostGIS 3.7 migration integration run on the disposable `jalrakshak_integration7_test`, including upgrade, downgrade to 0002, data-preservation assertions, and re-upgrade. This hardening pass did not rerun that database test. Earlier phase entries below are historical records and may describe the verification status at their date.



