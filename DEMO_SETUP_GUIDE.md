# JalRakshak AI Demo Setup Guide

This guide starts the **repository-root React/Vite app** with the existing FastAPI backend. It does not use the nested `frontend/` Next.js demo. A local demo must contain only synthetic, non-sensitive records and must not be exposed to the public internet.

## Prerequisites

- Windows PowerShell examples below (adjust paths for other operating systems).
- Node.js 20+ and npm. This workspace was checked with Node 24.14.1/npm 11.11.0.
- Python 3.11+; this workspace's backend virtual environment uses Python 3.14.3. Use the tested `backend/requirements.txt` and avoid unplanned package upgrades.
- For the preferred database path: Docker Engine/Desktop with Compose and PostgreSQL 16 + PostGIS 3.4. The configured service could not be started in the audited environment because Docker/Podman were unavailable.
- For a limited offline demo: SQLite is supported by the migration/API test setup. It does not verify PostGIS behavior and is not an operational production configuration.
- Chromium for Playwright; install it with the command below if not already installed.

## Choose one database mode

### Preferred: local PostgreSQL/PostGIS

From the repository root, create the local Compose environment file and set a unique local-only password. Do not overwrite an existing `compose.env`:

```powershell
if (Test-Path compose.env) { throw 'compose.env already exists; inspect it and keep its credentials private.' }
Copy-Item compose.env.example compose.env
# Edit compose.env and set POSTGRES_PASSWORD; keep this file private.
docker compose --env-file compose.env up -d postgres
docker compose --env-file compose.env ps
```

Set `backend/.env`'s `DATABASE_URL` to the same local development database, then verify the service with `pg_isready`/`SELECT PostGIS_Full_Version()` as described in [INSTALLATION.md](INSTALLATION.md). Never run `docker compose down -v` on a database you need to preserve. Do not use a production/staging database for this demonstration.

### Limited local SQLite demonstration

This is a **separate local demo database**, not evidence of PostgreSQL compatibility and not a mode switch for production. Never point the application at an existing SQLite or PostgreSQL database unless its owner has authorized the connection.

From the root, create or edit `backend/.env` (do not overwrite an existing file):

```powershell
if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
notepad backend/.env
```

Set `DATABASE_URL` to a **new, dedicated filename**, for example:

```text
DATABASE_URL=sqlite+pysqlite:///./jalrakshak-local-demo.sqlite3
```

Set `CORS_ORIGINS` to `["http://127.0.0.1:5173"]`, and set the root `.env` `VITE_API_BASE_URL` to `http://127.0.0.1:8000/api/v1` so browser origin, API host and CORS match. Set `JWT_SECRET_KEY` to a unique random value for this local demo. Set `DEFAULT_JURISDICTION` to the unique code of the Ward you create below. Keep `.env` private. If the proposed database file already exists, stop and inspect it; do not delete/reset it. With the default path, it is stored under `backend/` and is ignored by Git.

## Install dependencies

Frontend, repository root:

```powershell
npm ci
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Edit .env: set VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1.
npx playwright install chromium
```

Backend, from repository root:

```powershell
Set-Location backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The AI runtime is prediction-free by default. No PyTorch installation or model download is needed for this demo. Backend environment variables are in `backend/.env.example`; browser-safe API configuration is in root `.env.example` (`VITE_API_BASE_URL`, default `http://localhost:8000/api/v1`). Never place credentials in `VITE_*` variables.

## Migrate and provision a local administrator

Only do this for the new dedicated demo database above. Migration commands are not database reset commands; they apply pending Alembic revisions. For an existing database, first inspect `alembic current` and take an approved backup before applying changes.

From `backend/` with the configured environment loaded:

```powershell
python -m alembic heads
python -m alembic current
python -m alembic upgrade head
```

Current source history has one head, `0009_dataset_governance`. The live PostgreSQL/PostGIS runtime and schema have not been verified in this environment.

Bootstrap is a one-time local operation. Enter a unique local email and a private password (at least 16 characters); do not publish or reuse it. PowerShell prompts without echoing the password:

```powershell
$env:BOOTSTRAP_ADMIN_EMAIL = Read-Host 'Local super-admin email'
$securePassword = Read-Host 'One-time local super-admin password' -AsSecureString
$env:BOOTSTRAP_ADMIN_PASSWORD = [System.Net.NetworkCredential]::new('', $securePassword).Password
$env:BOOTSTRAP_ADMIN_NAME = 'Local Demo Administrator'
python -m app.bootstrap_admin
Remove-Item Env:\BOOTSTRAP_ADMIN_EMAIL,Env:\BOOTSTRAP_ADMIN_PASSWORD,Env:\BOOTSTRAP_ADMIN_NAME
```

The command refuses an existing account and does not reset a password. Do not bootstrap against a shared/production database.

## Start services

Backend, from `backend/`:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend, in another terminal from the repository root:

```powershell
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`. The Vite predev script copies only the existing avatar to the root public directory; original asset is `frontend/public/models/jalrakshak_avatar.glb`, served as `/models/jalrakshak_avatar.glb`. Its clips are Idle, Nod, and Talk.

## Option A: one-command local demo accounts (private local database only)

From `backend/`, after migrating (or creating tables for a throwaway SQLite demo) and with `ENVIRONMENT=development`:

```powershell
python -m app.seed_demo_users --local-demo
```

| Role | Email | Password |
|---|---|---|
| Citizen (Sachin Pundir) | `citizen.demo@example.com` | `JalRakshak-Demo-2026!` |
| Field worker | `worker.demo@example.com` | `JalRakshak-Demo-2026!` |
| Department admin | `admin.demo@example.com` | `JalRakshak-Demo-2026!` |

The script creates a demo ward and department and links every account to them. It **refuses** to run unless `ENVIRONMENT` is a development value and the database is SQLite or on localhost, it never changes an existing account, and it creates no super administrator. The password is public by design: do not reuse it. Add `DEFAULT_JURISDICTION=demo-ward` to `backend/.env` (then restart the API) so new citizen sign-ups attach to the demo ward. The department admin can open **AI research results**.

### Three-card demo sign-in page (optional)

After running the demo-account script, add these two lines to the repository-root `.env` and restart `npm run dev`:

```text
VITE_DEMO_LOGIN=true
VITE_DEMO_PASSWORD=JalRakshak-Demo-2026!
```

`/login` then shows three role cards (Citizen, Field worker, Department admin) with one-click sign-in through the real API. The cards exist only in the Vite dev server (never in a production build, so the Playwright suite is unaffected), the password is read from your own `.env` and not from source, and a link on the page returns to the normal email and password form. Sign-in is stored per browser profile, so use a separate private window (or a different browser) for each role; tabs in one window would sign each other out. Remove the two lines to switch it off.

## Create safe demo identities and scope

By default there are **no pre-created demo accounts or public demo passwords**. For a private local demo only, you can opt in to three throwaway accounts (see Option A); never use them on a shared or production database. Public registration always creates a Citizen; it cannot create privileged roles. Use synthetic identities and unique passwords, and do not use personal or production credentials.

1. Sign in to Swagger at `http://127.0.0.1:8000/docs` as the locally bootstrapped Super Administrator using the `/api/v1/auth/login` endpoint.
2. Using the authorized `/api/v1/admin/jurisdictions` endpoint, create State, District, Municipality, and Ward records in order, passing each parent's returned ID. Choose a unique Ward code and set it as `DEFAULT_JURISDICTION` in `backend/.env` before citizen registration; restart FastAPI after changing environment settings.
3. Create a demonstration department linked to the Ward using `/api/v1/admin/departments`.
4. Provision a Department Administrator only through `/api/v1/auth/provision-user?role=department_admin`, providing that department and its authorized jurisdiction membership. Do not make the Super Administrator a general demo login.
5. Sign in as the Department Administrator and create a Field Worker using `/api/v1/admin/field-workers`, assigning the demo Ward. Use a new local password and synthetic employee code.
6. Register a synthetic Citizen through `/api/v1/auth/register`, or through the frontend registration page after `DEFAULT_JURISDICTION` points to the demo Ward.

The Super Administrator is for setup and its existing authorized management functions only. It is never exposed to ordinary demo users. All role and jurisdiction checks remain active on backend endpoints.

## Demonstration data policy

- Use synthetic names, complaint descriptions, coordinates and photographs in this dedicated local database only. Clearly label any generated material as synthetic before importing it.
- No preloaded/seeded complaint, worker, quality, or dataset records are provided. Do not describe empty states as municipal statistics.
- Optional GIS seeding is an explicit development-only command guarded by `GIS_ALLOW_SYNTHETIC_SEED=true`; inspect the seeder first and label its data. Do not run it against a real authority database.
- Dataset governance starts empty. Do not invent permission, license, or citizen-consent evidence; without authentic evidence, images must remain ineligible for release. Prefer demonstrating empty/pending states.
- Complaint uploads are validated and privately stored under `UPLOAD_DIR`; dataset images use `DATASET_STORAGE_DIR`. For this demo keep both outside the Vite public root and use synthetic images only.

## Health checks

- API process: `http://127.0.0.1:8000/health`.
- Swagger/OpenAPI: `http://127.0.0.1:8000/docs` and `/openapi.json`.
- A successful `/health` response only proves that the API process responds; it does **not** check database connectivity. Sign in and call authenticated `/api/v1/auth/me` or another DB-backed endpoint to check the configured database path.
- Frontend: `http://127.0.0.1:5173`.
- Avatar asset: `http://127.0.0.1:5173/models/jalrakshak_avatar.glb` should return HTTP 200. Browser test verifies the 3D scene and Idle/Nod/Talk transitions; visual rendering depends on browser/GPU support.
- GIS uses OpenStreetMap tiles and therefore needs browser network access for the basemap. API tests block external tiles; that does not verify live tile availability.

## Verification commands

From repository root:

```powershell
npm run typecheck
npm run build
npm run test:e2e
```

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic history
```

The E2E suite intercepts API calls with synthetic browser fixtures and is not live-backend integration. The backend suite uses isolated SQLite fixtures; the PostgreSQL/PostGIS test is opt-in and must target a disposable database. See [INSTALLATION.md](INSTALLATION.md) for its safety constraints and command.

## Troubleshooting and shutdown

- **Citizen registration reports missing/ambiguous jurisdiction:** create an active Ward and set `DEFAULT_JURISDICTION` to its unique code/name; restart the backend.
- **Database connection refused:** check the selected `DATABASE_URL`. For PostgreSQL, confirm Docker service and health; this environment did not have Docker/PostgreSQL available. SQLite demo mode is only the new explicitly named local file above.
- **CORS error:** add the exact frontend origin (for example `http://127.0.0.1:5173`) to backend `CORS_ORIGINS`, then restart the backend. Do not use wildcard origins with credentials.
- **Avatar unavailable:** confirm the original GLB exists and rerun `npm run build` or restart `npm run dev`; the copy script reports a missing source file.
- **Map has no basemap:** check browser access to OpenStreetMap tile service; application feature records may still be empty.
- **AI inspection says no model:** expected. Image readability checks are not damage detection; no trained model is supplied or available by default.
- Stop each foreground server with `Ctrl+C`. Do not delete the SQLite file or Compose volume as routine cleanup. Preserve or archive demo records according to the demo owner's retention decision. `docker compose down` stops the development service but keeps its persistent volume; `docker compose down -v` deletes data and is intentionally not part of routine instructions.

## Controlled-demo decision

The application is suitable for a **controlled local demonstration** only after an operator configures an isolated database and demo jurisdictions/accounts. The audited workspace had no running PostgreSQL/PostGIS, credentials/accounts, or operational data. The SQLite path can demonstrate API workflows with synthetic records but cannot establish production database, spatial, scale, or security readiness. It is not production-certified.


