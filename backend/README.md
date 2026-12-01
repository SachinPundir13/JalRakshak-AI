# JalRakshak AI API

FastAPI + SQLAlchemy backend. The runtime database target is PostgreSQL; the test suite injects an in-memory SQLite database so endpoint checks do not need a local PostgreSQL service.

## Local setup

From `backend/` in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Create a PostgreSQL database and role with permission to enable PostGIS, then set `DATABASE_URL` and a random `JWT_SECRET_KEY` in `.env`. Apply migrations and run the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

Swagger UI: `http://localhost:8000/docs`; health: `/health`. API routes are under `/api/v1`.

Create the first super administrator once the migration is applied by setting temporary `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` (at least 16 characters), and optionally `BOOTSTRAP_ADMIN_NAME`, then run:

```powershell
python -m app.bootstrap_admin
```

Remove those bootstrap variables after the account is created. Public registration can only create a citizen account. Staff accounts require an authorized administrator; field workers are created with a profile using `POST /api/v1/admin/field-workers`.

## Main endpoints

- `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`
- `POST /auth/provision-user` and `POST /admin/field-workers` (staff administration)
- `POST/GET /complaints`, `GET /complaints/{id}`, `PATCH /complaints/{id}/status`
- `POST /complaints/{id}/assignments`
- `POST/GET /complaints/{id}/images`, authenticated image download endpoint
- `POST/GET /water-quality`
- `GET /admin/analytics/summary`
- `GET /vision/status`, `POST /vision/analyze`

All operational changes write audit events. Department administrators are scoped to their jurisdiction. Citizens can read their own reports. Field workers can access assigned reports and transition assigned work to in-progress/resolved. Resolution requires notes. Uploads accept JPEG, PNG, or WebP and enforce configured size and signature checks. Local disk storage is a development adapter; production should use private object storage and malware scanning.

## GIS monitoring

`GET /api/v1/gis/features` returns authorized complaint, infrastructure asset, and maintenance features with area and category statistics. Repeated `status`, `category`, and `layers` query parameters apply filters. Supply `west`, `south`, `east`, and `north` to request the current viewport. PostgreSQL uses PostGIS `ST_Intersects` against GiST-indexed WGS84 point columns; SQLite development tests use latitude/longitude bounding filters. Migration `0002_postgis_gis` adds the geometry columns and backfills existing coordinates.

Optional prototype locations are inserted only when `GIS_ALLOW_SYNTHETIC_SEED=true` is set in a non-production environment and `python -m app.seed_gis` is run. Records carry an `is_synthetic` flag and use no working credentials. The frontend labels synthetic records. A PostgreSQL/PostGIS instance is required to verify spatial SQL and GiST behavior in deployment.

## Computer vision module

The independent adapter is `app/services/vision/pipeline.py`. It validates JPEG/PNG/WebP signatures, decodes and bounds image dimensions with OpenCV, resizes to 224×224 RGB, and applies ImageNet normalization. Without `VISION_MODEL_PATH`, the API is explicitly in demonstration mode: it validates/preprocesses images and returns null category and confidence; it does not invent a mock result. Complaint uploads also receive best-effort OpenCV readability checks. Quality scores describe blur, brightness, contrast and dimensions, not damage; unavailable quality assessment does not block upload.

For real inference, install the optional runtime (`pip install -r requirements-vision.txt`) and configure `VISION_MODEL_PATH` to a reviewed TorchScript image classifier. The model must return a `[1, N]` logits tensor (or a dict with `logits`) matching stable `VISION_MODEL_LABELS` identifiers from `ai/inspection/taxonomy.py` in order. Set `VISION_MODEL_VERSION`, `VISION_MODEL_APPROVED=true`, the exact artifact `VISION_MODEL_APPROVED_SHA256`, and a traceable `VISION_MODEL_APPROVAL_REFERENCE`; otherwise inference stays in demo mode. The adapter verifies the artifact checksum before loading. The score is a softmax score and is not guaranteed calibrated. Scores below `VISION_CONFIDENCE_THRESHOLD` return `needs_review` and no asserted category. No suitable trained model or dataset is bundled. See repository `AI_INSPECTION_ARCHITECTURE.md`, `AI_DATASET_GUIDELINES.md`, and `AI_MODEL_EVALUATION.md`.

This feature classifies visible infrastructure appearance only. It cannot determine contamination, chemical composition, or potability from photographs. The `/app/vision` frontend page reports model status and explicitly distinguishes demo output from actual inference.

## Tests

```powershell
python -m pytest -q
```

Tests cover Swagger/health, registration/login, duplicate account validation, JWT-protected routes, role denial, complaint registration, GIS bounds/statistics, vision validation and no-model behavior, quality records, assignment, maintenance, resolution, and image upload/download/rejection. Tests use synthetic values only. The SQLite test suite does not validate PostGIS deployment behavior.

## Security configuration

Never commit `.env`. Replace the development JWT secret before deployment. Restrict CORS to the real frontend origin. Use HTTPS, rate limiting, email/phone verification, refresh-token revocation/rotation, secure HttpOnly cookies or an approved native session strategy, and object storage before production. The API currently uses scrypt password hashes via Python's standard library.
