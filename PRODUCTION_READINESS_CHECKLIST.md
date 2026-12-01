# Production Readiness Checklist

**Date:** 2026-11-28 · **Overall verdict: NOT production-ready.** The application is a well-tested demo/pilot-grade codebase. The items marked **TODO** need infrastructure, people or decisions that code in this repository cannot supply.

Legend: **VERIFIED** = checked in this review with the evidence shown · **DONE** = implemented in code, covered by tests · **TODO** = not done.

## 1. Verified in this review (2026-11-28)

| Area | Status | Evidence |
|---|---|---|
| Backend tests | VERIFIED | 135 passed, 1 skipped (Python 3.12, SQLite in-memory) |
| PostgreSQL/PostGIS integration test | **TODO** | Skipped without `POSTGRES_TEST_DATABASE_URL`; run it against a disposable PostGIS (`docker compose --profile test up`) |
| Frontend typecheck + production build | VERIFIED | `npm run build` exits 0 |
| Backend dependency audit | VERIFIED | `pip-audit` on `backend/requirements.txt`: no known vulnerabilities after upgrades (FastAPI 0.165.0 / Starlette 1.10.0, Pillow 13, PyJWT 2.15.1, python-multipart 0.0.34) |
| Frontend dependency audit | VERIFIED | `npm audit --omit=dev`: 0 vulnerabilities after react-router-dom 7.18.7 |
| Secrets in repo | VERIFIED | No real `.env` in the shared source; only `.env.example` files. Re-check before any public push |
| Python-version compatibility | FIXED | `app/models/entities.py` only imported on Python 3.14; `from __future__ import annotations` makes it work on 3.12/3.13/3.14 |

Known, accepted finding: `npm audit` (including dev tools) reports esbuild/Vite 5 (moderate, dev-server only; not in the shipped bundle, `npm audit --omit=dev` shows 0). The only fix is a breaking Vite 8 upgrade; schedule it separately, and do not leave `npm run dev` running while browsing untrusted sites.

Re-run audits regularly: new advisories appear continuously.

## 2. Security controls already in the code

- **DONE** Production configuration validator rejects weak JWT secrets, non-HTTPS/wildcard CORS and relative storage paths.
- **DONE** Refresh-token rotation with token families; access tokens short-lived (30 min default).
- **DONE** Login/registration rate limiting stored in the shared database (safe across multiple API workers).
- **DONE** Image upload validation (decode, size, dimension and pixel limits), path-traversal guards on stored files.
- **DONE** Role- and jurisdiction-scoped access control with audit logging.
- **DONE (this review)** Security headers on all API responses (`nosniff`, frame deny, no-referrer, permissions policy); HSTS and a restrictive CSP in production only.
- **DONE (this review)** Interactive API docs and the OpenAPI schema are disabled when `ENVIRONMENT=production`.
- **DONE** AI inference is fail-closed: no model is enabled unless approved with a matching hash; demo mode is prediction-free.

## 3. Still TODO before any real deployment

| # | Item | Why it matters |
|---|---|---|
| 1 | TLS termination and reverse proxy (HTTPS everywhere, real certificates, trusted-proxy handling for client IPs) | HSTS/CSP headers assume HTTPS; the rate limiter needs correct client IPs |
| 2 | Backend (and frontend) container images or a deployment recipe, plus a process manager; `docker-compose.yml` currently only runs the database | Nothing in the repo currently builds or runs the app in production |
| 3 | `alembic upgrade head` rehearsed against a real PostGIS instance, with a rollback plan | Migrations 0001 to 0009 are only exercised by SQLite tests and the skipped PostGIS test |
| 4 | Backups and restore drills for PostgreSQL **and** the upload/dataset storage directories | Complaint photos are not in the database |
| 5 | Monitoring, structured log aggregation, alerting on `/health/ready`, error tracking | No observability exists beyond health endpoints |
| 6 | Malware scanning (or content-disarm) for uploaded files, plus object storage with private ACLs | Current checks validate images but are not antivirus |
| 7 | Secrets management (no secrets in env files on shared machines), key rotation procedure | |
| 8 | CI pipeline running backend tests, frontend typecheck/build, `pip-audit`, `npm audit`, on Python 3.12, 3.13 and 3.14 | Prevents regressions like the Python 3.14-only import |
| 9 | Playwright end-to-end suite kept green in CI (`npm run test:e2e`) | It caught a real regression from the react-router 7 upgrade (relative redirects inside the `/app/*` splat route resolved differently); fixed by using absolute `/app/dashboard` redirects. Keep e2e in CI for every dependency upgrade |
| 10 | Privacy and data-protection review (complaint photos, precise locations, citizen contact data; India's DPDP Act 2023), retention and deletion policy, consent text review | Needs legal/privacy input, not code |
| 11 | Load and abuse testing, independent security review/penetration test | |
| 12 | Accessibility review (WCAG) and mobile testing | |
| 13 | Operational runbook rehearsal (`OPERATIONS_RUNBOOK.md`), on-call and incident process | |
| 14 | Real, authorised water-infrastructure data sources and GIS licensing (the map and quality pages use demo data) | Demo data must not be presented as live |
| 15 | Frontend bundle size (two ~1 MB chunks): code-split three.js/avatar and assistant | Performance on slow networks |

## 4. AI-specific gates (all still closed)

- The only trained model is `det-sewer-001`: a sewer-CCTV research baseline (mAP50 0.599 on a leakage-checked test split). It is registered `UNAPPROVED_RESEARCH_CANDIDATE`, **not** connected to the app, and cannot support complaint triage or any operational decision.
- Rights: the training data is used under an owner risk-acceptance for a private, non-commercial academic experiment (not legal clearance). Do not publish images, labels, crops, screenshots or weights.
- Licensing: Ultralytics/YOLOv8 is AGPL-3.0. Serving it from the backend would put the combined service under AGPL network terms. Decide on licensing (or choose a permissively licensed detector) before any integration.
- Before any AI feature is enabled: a detection-aware inference path, drinking-water-domain data, human-reviewed labels, independent site-level validation, calibrated thresholds, bias/failure analysis and formal operator approval.

## 5. Recommended order of work

1. Items 8 and 3 (CI and a PostGIS migration rehearsal), then 9 (e2e).
2. Items 2, 1, 4 and 5 (deployment, TLS, backups, monitoring).
3. Items 6, 7 and 10 (upload scanning, secrets, privacy review).
4. Items 11 to 15, in parallel with pilot planning.
