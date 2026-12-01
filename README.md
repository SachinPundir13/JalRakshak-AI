# JalRakshak AI

JalRakshak AI is a resume-ready AI/ML and full-stack project built around water-infrastructure reporting and inspection. It contains a React/Vite/TypeScript frontend and a FastAPI service backed by SQLAlchemy and PostgreSQL/PostGIS. The goal is a genuinely working portfolio demonstration, not a government production deployment.

## Start here

- [Installation and local setup](INSTALLATION.md)
- [Controlled demo setup](DEMO_SETUP_GUIDE.md)
- [Demo walkthrough](DEMO_WALKTHROUGH.md)
- [Final project status and verification limits](FINAL_PROJECT_STATUS.md)
- [API reference and role access](API_DOCUMENTATION.md)
- [Current implementation status and known limitations](PROJECT_STATUS.md)
- [Final release readiness audit](FINAL_RELEASE_READINESS_REPORT.md)
- [Multi-tenant security and authorization rules](SECURITY.md)
- [Database schema and jurisdiction backfill strategy](DATABASE_SCHEMA.md)
- [AI dataset management status and workflow](AI_DATASET_MANAGEMENT.md)
- [Docker Compose development database](docker-compose.yml) and [local Compose variables](compose.env.example)
- Backend generated API docs after startup: `/docs` (Swagger UI), `/redoc`, `/openapi.json`

## Modules and readiness

| Module | Current implementation | Readiness |
|---|---|---|
| Authentication | Citizen registration, JWT login/refresh, role and jurisdiction guards | Implemented; production session hardening and verification remain |
| Complaints and tracking | Registration, status workflow, image upload, field-worker assignment APIs | Backend flows implemented; browser registration/tracking connected; assignment admin UI remains limited |
| AI-assisted inspection | Damage taxonomy, rights and independent annotation review, group-aware split/leakage validation, gated MobileNetV3-Small trainer and held-out evaluator, OpenCV readability checks, complaint-linked inspection history, human review and scoped metrics | No authorized dataset or trained model is included; training/evaluation were not run. Demo responses make no category or confidence claim and never change complaint status. See [architecture](AI_INSPECTION_ARCHITECTURE.md), [dataset acquisition](AI_DATASET_ACQUISITION.md), [annotation guide](AI_ANNOTATION_GUIDE.md), [training guide](AI_TRAINING_GUIDE.md), [dataset source review](PHASE_7B_DATA_SOURCE_REVIEW.md), [readiness report](AI_DATASET_READINESS_REPORT.md), and [experiment report](AI_MODEL_EXPERIMENT_REPORT.md). |
| GIS | React Leaflet/OpenStreetMap, GIS API, PostGIS point columns and indexes | Implemented; uses synthetic seed data until operational data is onboarded; verify on deployment PostGIS |
| Water quality | Validated record APIs and jurisdiction-scoped history/monitoring | Database-backed records; free-text provenance is not sensor/lab verified and no safety classification is made |
| Government dashboards and reports | Jurisdiction-scoped database aggregates and role-protected views | Complaint and inspection metrics use stored records; operational data still depends on department onboarding |
| AI insights | Insight interface and explanatory cards | Illustrative synthetic content; no AI analysis or prediction is performed |
| JalSaathi | Bilingual curated help, browser speech APIs, lazy-loaded Three.js scene with Idle/Nod/Talk avatar | Functional guidance prototype; no live AI conversation or lip synchronization. Original model is `frontend/public/models/jalrakshak_avatar.glb`; root Vite serves a generated copy at `/models/jalrakshak_avatar.glb`. |

Authenticated dataset governance supports scoped rights review and audit history, field-worker annotation with independent verification/adjudication, database-backed readiness, and immutable versioned dataset manifests with separate approval and audited export. Citizen complaint images require purpose-specific consent; image viewing is not training consent. Release approval does not start training. Apply Alembic through `0009_dataset_governance`; details are in [AI_DATASET_MANAGEMENT.md](AI_DATASET_MANAGEMENT.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md), and [SECURITY.md](SECURITY.md).

No water quality sensor, laboratory, department identity provider, SMS/email service, OpenAI API, or government data feed is configured. Image analysis cannot infer contamination or potability from photographs. Synthetic records and charts are labeled in the interface where they appear.

## Technology

- Frontend: React, Vite, TypeScript, Tailwind CSS, Leaflet/React Leaflet, Recharts, Three.js/React Three Fiber
- Backend: Python, FastAPI, SQLAlchemy, Pydantic, Alembic
- Data: PostgreSQL with PostGIS; SQLite is used for API tests and spatial query fallback
- Vision: OpenCV and an optional TorchScript model

## AI/ML demonstration status

The application accepts a photograph and runs image-readability checks. Category and confidence are displayed only when an evaluated, approved TorchScript candidate is configured. Complaint-linked image analyses are now stored in an authorized inspection history. With the current configuration, `/app/vision` remains in prediction-free demo mode: it does **not** claim a category, confidence, or trained-model result. No model, dataset, or metrics have been fabricated.

The first planned baseline is the existing CPU MobileNetV3-Small transfer-learning workflow. It needs at least two independently ready categories including `LEAKAGE`, a rights-approved and human-verified release, verified image/hash integrity, group-disjoint train/validation/test splits, and a locally supplied licensed pretrained checkpoint. Training uses the training split to fit, validation macro-F1 for model selection, and a locked testing split for final precision, recall, F1 and confusion matrix. Results are currently **not measured**. No dataset source reviewed so far is approved: Sewer-ML concerns sewer-inspection videos and its non-commercial/share-alike terms need project-specific review; public “pipe leak” listings do not establish image provenance, capture groups or annotation quality. The current approved acquisition route is source-authorized images with written usage terms and capture-group metadata. See [the source review and dataset attribution](PHASE_7B_DATA_SOURCE_REVIEW.md).

### Leakage-detection research is frozen and separate from the application

The retained research candidate is the **LeakDB V3 alarm policy**: a frozen V2 Logistic Regression scorer with a causal three-consecutive-positive episode rule. On its fresh, scenario-disjoint LeakDB holdout it achieved 71.50% row recall, 96.15% precision, 0.820 F1, and detected 29/30 leak events. It reduced false-alarm episodes substantially versus the V2 threshold baseline, but **17/30 normal scenarios still had at least one alarm**, and it missed one incipient-small leak (`Hanoi:701`).

V4 was rejected: its best constrained validation candidate had slightly lower incipient row recall than V3 (30.25% vs 30.34%) and more false episodes per normal scenario (2.70 vs 2.20); no V4 model was selected. The research cycle is closed: no V5 or further model experiment is planned. LeakDB is **simulated benchmark data**; these results do not establish performance on real utility telemetry. V3 is research-only, is not approved or integrated, and does not change the application's prediction-free inspection workflow. See [V3 results](LEAKDB_V3_RESULTS.json), [V3 report](LEAKDB_V3_ALARM_POLICY_REPORT.md), and [V4 comparison](LEAKDB_V4_MODEL_COMPARISON.md).

No screenshots of a trained model or evaluation are present because neither exists. Add screenshots after an authorized dataset has passed review and the real model workflow has been evaluated. Do not use a demo-mode screen as evidence of model performance.

Current screenshots document only the prediction-free UI. They were captured in Playwright with isolated test API fixtures, not from a trained model or real citizen/municipal records:

| Desktop | Mobile |
|---|---|
| ![Prediction-free AI inspection interface, desktop](docs/screenshots/ai-inspection-demo-no-model.png) | ![Prediction-free AI inspection interface, mobile](docs/screenshots/ai-inspection-demo-no-model-mobile.png) |

## Development commands

From the repository root, install the locked frontend dependencies with `npm ci`, start Vite with `npm run dev`, and build with `npm run build`. The root package manifest was reconstructed from the Vite app source/configuration because this checkout has no root Git history or prior root lockfile to restore. The separate `frontend/` Next.js demo was left unchanged. From `backend/`, run the API with `uvicorn app.main:app --reload`, apply migrations with `alembic upgrade head`, and run tests with `python -m pytest -q`. Full setup and environment configuration are in [INSTALLATION.md](INSTALLATION.md).

For demo accounts, follow [DEMO_SETUP_GUIDE.md](DEMO_SETUP_GUIDE.md) and [DEMO_WALKTHROUGH.md](DEMO_WALKTHROUGH.md). Credentials are provisioned locally and must stay in a password manager or ignored local file; do not copy demo passwords into this README, screenshots, or GitHub issues. The LeakDB adapter test requires research-only `pandas`, which is not part of the backend runtime requirements; without it, full pytest collection stops on that test module's import error.

For local PostgreSQL/PostGIS, copy `compose.env.example` to `compose.env`, set a local password, and run `docker compose --env-file compose.env up -d postgres`. Configure `backend/.env` to point at that service before running Alembic. The backend API test suite continues to use SQLite with foreign-key enforcement.

For the optional ML environment and training procedure, use the pinned CPU package pair and commands in [AI_TRAINING_GUIDE.md](AI_TRAINING_GUIDE.md). Do not install those optional wheels solely to make readiness appear complete: real verified data and a licensed checkpoint are also required.

## Demonstration boundary

This application is not production-certified and is not intended for government deployment. Use isolated demo data and keep credentials out of frontend `VITE_*` variables and version control. Actual damage predictions remain disabled until a real dataset has passed rights/quality review and a candidate has completed held-out evaluation and approval.

