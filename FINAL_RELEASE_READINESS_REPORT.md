# JalRakshak AI — Final Release Readiness Audit

**Audit date:** 2026-12-01  
**Purpose:** Resume/GitHub portfolio demonstration, not production or government deployment.

## Decision

**READY WITH DOCUMENTED LIMITATIONS** for a portfolio demonstration using the production build and the configured local development database. Do not describe the leakage model as an operational predictor. Before publishing from this workspace, verify the actual Git working tree: this copy has no `.git` directory, so tracked/staged files and prior history could not be audited. The Vite development server also announced readiness but did not consistently return its HTTP root in this execution environment; the production preview used for browser testing worked.

## ML experiment freeze

The leakage-model iteration cycle is closed. LeakDB V3 is retained as the best research candidate because its causal three-consecutive-positive alarm policy reduced false-alarm episodes compared with the V2 score threshold while preserving 29/30 event detections on its fresh scenario holdout. It achieved 71.50% row recall, 96.15% precision, and F1 0.820 on that holdout.

These results still have material limitations: 17/30 normal scenarios produced at least one alarm, and V3 missed the incipient-small `Hanoi:701` event. V4 was rejected: its best constrained validation candidate had slightly lower incipient row recall than V3 (30.25% vs 30.34%) and more false episodes per normal scenario (2.70 vs 2.20). The more aggressive validation candidate had unacceptable false alarms. No V4 model was selected, approved, or integrated. No V5 or later experiment, dataset acquisition, model approval, or integration is planned.

LeakDB is **simulated benchmark data**. It does not establish accuracy on real utility telemetry. The application remains prediction-free; the V3/V4 research outputs do not affect complaint status, assignments, or image-analysis results.

## Application audit findings

| Area | Evidence and result |
|---|---|
| Authentication | Backend tests cover registration, JWT/refresh behavior, rate limits, and authorization. Live citizen, field-worker, and department-admin demo logins and `/auth/me` checks succeeded; each temporary refresh session was logged out/revoked. No passwords or tokens were printed. |
| Role and jurisdiction access | Backend security tests and browser journeys cover citizen restrictions, assigned-worker actions, and scoped admin views. A live citizen read of water-quality returned the expected 403 under the existing staff-only API policy. The UI had shown that link to citizens; the menu now hides it and direct navigation redirects to the dashboard. A browser regression test covers the correction. |
| Complaints | Backend suite and browser fixtures cover complaint submission with and without coordinates, manual location selection, tracking, and permitted status transitions. No complaint was inserted into `jalrakshak_dev` during this audit. |
| Field work, assets, maintenance | Existing APIs and database-backed models were left unchanged; backend tests cover assignment, assigned complaint access, status transitions, and maintenance ownership/integrity paths. |
| Water quality and analytics | Live department-admin reads returned HTTP 200; backend tests cover jurisdiction scoping and stored readings. Citizen access remains denied by design. Synthetic demo readings are identified as synthetic and do not produce safety classifications. |
| GIS | Live citizen and department-admin feature reads returned HTTP 200. Browser journeys exercise the map without requiring external tile availability. The app has no authoritative jurisdiction-boundary dataset; do not imply boundary analytics. |
| Vision and complaint images | Existing validation, authorization, prediction-free demo, inspection history, and human-review behavior remain intact. Browser and backend tests cover these paths. No trained image model is configured or claimed. |
| JalSaathi/avatar | The original `frontend/public/models/jalrakshak_avatar.glb` remains unchanged. Its generated Vite public copy has the same SHA-256. Playwright verified the GLB request and repeated Idle/Nod/Talk transitions in English and Hindi with speech fixtures. This does not prove a locally installed Hindi/English male voice exists; browser voice availability is platform-dependent. No lip synchronization claim is made. |
| Database/migrations | Readiness returned HTTP 200 via a read-only `SELECT 1`. The configured database was confirmed as `jalrakshak_dev`, PostgreSQL 19.0, PostGIS 3.7.0. `alembic current` is `0009_dataset_governance`; source history has one head. No migration, DDL, reset, or business-record write was run. |

The live demo-role API check made only authentication session writes which were then revoked; it created no complaint, asset, maintenance, water-quality, or dataset records. The live API requests did not exercise a live complaint POST. Complaint creation was verified using isolated backend SQLite tests and browser fixtures instead.

## Verification results

### Backend

- `backend\.venv\Scripts\python.exe -m pytest -q`: **collection failed** because `tests/test_leakdb_adapter.py` imports `pandas`, which is absent from the application virtual environment. Pytest reported 4 skipped tests and one collection error. No packages were installed.
- `backend\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --ignore=tests/test_leakdb_adapter.py`: **165 passed, 5 skipped**, exit 0. This is not the complete suite; the LeakDB adapter test module was omitted. One existing Starlette/httpx deprecation warning was reported.
- Focused opt-in PostgreSQL integration test: **1 skipped** because `POSTGRES_TEST_DATABASE_URL` was not set. This audit did not run migrations against PostgreSQL. The live database check was read-only.
- `alembic heads` / `alembic history`: one source head, `0009_dataset_governance`; `alembic current`: `0009_dataset_governance`.

### Frontend and browser

- `npm.cmd run build`: **passed**. Its `typecheck` step passed. Vite emitted non-fatal dependency `"use client"` directive warnings and a chunk-size warning: the assistant bundle is about 1.04 MB and the main bundle about 1.09 MB minified.
- `npm.cmd run test:e2e -- --workers=1`: **20 passed**, exit 0, using the built Vite preview and isolated API fixtures. Coverage includes citizen complaint/location journeys, role restrictions, worker status transitions, admin dashboards/quality/GIS, loading/error states, inspection review, and avatar animation behavior.
- A test-only speech-synthesis mock correction was made after the first run: the mock lacked `addEventListener`/`removeEventListener` and English/Hindi voices. The application correctly requires these browser APIs and configured male voices. The corrected complete suite passed.
- Live `OPTIONS /api/v1/auth/register` from origin `http://localhost:5173`: HTTP 200 with the explicit matching `Access-Control-Allow-Origin` and credentials enabled.
- FastAPI `/health` and `/health/ready`: HTTP 200. The latter checks database connectivity only; it does not validate every workflow.
- `npm run dev` printed the Vite ready banner, but direct requests to its root timed out repeatedly in this execution environment. The Playwright production preview responded and all browser tests passed. Recheck the dev command in a normal local terminal before relying on this workspace's live-dev result.

## Security and repository hygiene

- Root and backend `.gitignore` rules cover `.env` files (except `.env.example`), the private dataset staging directory, backend demo credentials, and local generated/model files. Additional rules now ignore Playwright output and LeakDB `.joblib` experiment binaries. The root avatar copy is ignored; the source model remains in its original location.
- `backend/.demo-credentials.txt` exists locally and matches an ignore rule. It was read only by a process that kept values in memory; credentials were not displayed or included in this report. README instructions do not publish demo passwords.
- No `.git` metadata is present in this workspace. Therefore `git status`, staged/tracked-file review, secret history scan, and confirmation that private datasets/model outputs were never committed are **not possible here**. Before GitHub publication, inspect the actual clone and history with Git tooling; ignore rules alone do not remove files already tracked.
- No fresh npm or Python vulnerability audit was performed. The existing dependency versions were not upgraded. This is a portfolio demo and has not received a formal penetration test.

## Remaining limitations and blockers

1. Verify `npm run dev` from the user's normal local terminal; it did not reliably answer HTTP requests in this agent environment. The built preview was browser-tested.
2. Install the optional research dependency `pandas` only if the `test_leakdb_adapter.py` tests are expected to run in the application virtual environment; do not add it to runtime dependencies solely for this report.
3. Run the opt-in PostgreSQL/PostGIS integration test only against a fresh disposable `_test` database when a new migration/runtime verification is required. This audit intentionally skipped it.
4. Before public GitHub release, inspect the real repository's staged/tracked files and history because Git metadata was unavailable here.
5. Bundle splitting and dependency audit remain follow-up maintenance. Current production build passes despite the chunk warning.
6. No real, rights-cleared image dataset or trained, independently validated infrastructure-damage model is available. Leakage predictions remain research-only; image analysis remains prediction-free.

## Files changed in this finalization pass

- `.gitignore` — exclude generated Playwright results and local LeakDB model binaries.
- `README.md` — add the frozen V3/V4 research status and final audit link.
- `PROJECT_STATUS.md` — record the freeze and actual verification limitations.
- `src/components/layout.tsx`, `src/App.tsx` — align Water Quality navigation and route access with the existing backend role policy.
- `e2e/operational-journeys.spec.ts` — repair the speech API test mock and add the citizen water-quality access regression.
- `FINAL_RELEASE_READINESS_REPORT.md` — this report.

No database schema, migration, model result, prior experiment artifact, avatar source, or application prediction behavior was changed.
