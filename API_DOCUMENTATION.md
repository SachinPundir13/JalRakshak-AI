# JalRakshak AI API reference

The FastAPI service is versioned under `/api/v1`. Interactive Swagger UI at `/docs` and the OpenAPI JSON at `/openapi.json` are the machine-generated source of truth for request/response schemas. Configure the frontend API root with `VITE_API_BASE_URL` (default `http://localhost:8000/api/v1`). Except registration/login and health/docs, endpoints require `Authorization: Bearer <access_token>`.

## Roles

| Role | Access |
|---|---|
| Citizen | Register/login, create reports, see own complaints, upload images to own open complaints, request image analysis |
| Field worker | See assigned complaints, update assigned work to in-progress/resolved, create/list own maintenance and water quality records |
| Department administrator | Manage workers and assignments, view jurisdiction-scoped complaints, analytics, GIS, quality/maintenance records |
| Super administrator | Cross-jurisdiction operational administration, worker provisioning, assignment, analytics and GIS |

The authorization boundary is enforced by backend role and jurisdiction checks. Frontend route guards are presentation controls and are not a security boundary.

Effective scope comes from explicit user jurisdiction memberships and active descendants. Department Administrators are additionally bounded by the active department jurisdiction mandate. A missing department or scope fails closed. Citizens only see their own complaints; Field Workers only see complaints with a matching assignment. Image metadata and downloads authorize the parent complaint. See [SECURITY.md](SECURITY.md) and [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) for the backfill and scope model.

## Endpoint index

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Service health (outside `/api/v1`) |
| `GET` | `/health/ready` | Public | Readiness probe; performs a read-only `SELECT 1` against the configured database and returns 503 if unavailable |
| `POST` | `/auth/register` | Public | Create a citizen account; cannot choose a privileged role |
| `POST` | `/auth/login` | Public | Email/password login; returns access and refresh JWTs |
| `POST` | `/auth/refresh` | Public with refresh token | Issue a new token pair |
| `POST` | `/auth/logout` | Public with refresh token | Revoke that login's refresh-token family and invalidate its session-bound access tokens; idempotent response |
| `GET` | `/auth/me` | Authenticated | Current account and role |
| `POST` | `/auth/provision-user?role=department_admin` | Super administrator | Provision a department administrator |
| `GET` | `/admin/jurisdictions` | Authenticated, scoped | List active jurisdictions visible to the caller |
| `POST` | `/admin/jurisdictions` | Super administrator | Create a State/District/Municipality/Ward node with a valid parent |
| `PATCH` | `/admin/jurisdictions/{id}` | Super administrator | Rename, reparent, or deactivate a jurisdiction (parent-child safeguards apply) |
| `GET` | `/admin/departments` | Authenticated, scoped | List departments visible to the caller |
| `POST` | `/admin/departments` | Super administrator | Create a department and link authorized jurisdictions |
| `PATCH` | `/admin/departments/{id}` | Super administrator | Update a department and its jurisdiction links |
| `PUT` | `/admin/users/{id}/jurisdictions` | Super administrator | Replace Field Worker/Department Administrator memberships and primary jurisdiction |
| `GET` | `/admin/assets` | Department/super administrator | List assets within effective scope; optional `jurisdiction_id`, `limit`, `offset` |
| `POST` | `/admin/assets` | Department/super administrator | Create an asset in an authorized active jurisdiction |
| `PATCH` | `/admin/assets/{id}` | Department/super administrator | Update an authorized asset; moving assets with history is rejected |
| `POST` | `/complaints` | Citizen | Register a complaint; coordinates are optional but must be supplied as a pair |
| `GET` | `/complaints` | Authenticated | List visible complaints with `status`, `category`, `search`, `limit`, `offset` filters |
| `GET` | `/complaints/{id}` | Authorized owner/assigned staff/admin | Complaint detail |
| `POST` | `/complaints/{id}/images` | Authorized owner/assigned staff | Upload validated image and return best-effort OpenCV readability assessment; unavailable assessment does not block upload |
| `GET` | `/complaints/{id}/images` | Complaint reader | List image metadata |
| `GET` | `/complaints/{id}/images/{image_id}/file` | Complaint reader | Authenticated image download |
| `POST` | `/complaints/{id}/assignments` | Department/super administrator | Assign a field-worker profile; sets complaint to assigned and notifies worker/reporter |
| `PATCH` | `/complaints/{id}/status` | Authorized staff | Transition complaint status; resolution requires notes |
| `POST` | `/admin/field-workers` | Department/super administrator | Provision a field-worker user and profile |
| `GET` | `/admin/field-workers` | Department/super administrator | List workers, optionally filter by `zone` |
| `GET` | `/admin/analytics/summary` | Department/super administrator | Scoped SQL aggregates for complaints, resolution duration/trends, priority, assignments/workers, assets, and quality record counts |
| `POST` | `/water-quality` | Field worker/admin | Create validated water-quality sample record |
| `GET` | `/water-quality` | Field worker/admin, jurisdiction-scoped | List quality records (`jurisdiction`, `limit`, `offset`); field workers see only their own records |
| `POST` | `/maintenance-records` | Field worker/admin | Create maintenance record against an authorized asset/complaint |
| `GET` | `/maintenance-records` | Field worker/admin | List authorized maintenance records (`asset_id`, `limit`) |
| `GET` | `/notifications` | Authenticated | List current user's notifications |
| `PATCH` | `/notifications/{id}/read` | Notification owner | Mark a notification read |
| `GET` | `/gis/features` | Authenticated, jurisdiction-scoped | Return complaint, asset, and maintenance map features and statistics; complaint narratives are omitted |
| `GET` | `/gis/nearby` | Authenticated, jurisdiction-scoped | Return nearby visible complaints/assets ordered by geodesic distance (`latitude`, `longitude`, `radius_m`, `limit`) |
| `GET` | `/vision/status` | Authenticated | Report configured/available model status |
| `POST` | `/vision/analyze` | Authenticated | Validate/preprocess image and run configured model or explicitly return no-prediction demo result |
| `POST` | `/vision/complaints/{complaint_id}/images/{image_id}/inspections` | Authorized complaint reader | Persist a model or explicit demo inspection for a complaint image |
| `GET` | `/vision/complaints/{complaint_id}/inspections` | Authorized complaint reader | Read inspection history with bounded `limit` (1–100) and `offset`; reviewer notes are limited to administrators |
| `GET` | `/vision/inspections/{inspection_id}` | Authorized complaint reader | Read inspection detail; reviewer notes are limited to administrators |
| `GET` | `/vision/reviews` | Department/super administrator | Paginated, jurisdiction-scoped human-review queue (`limit` 1–100); defaults to `pending` |
| `POST` | `/vision/inspections/{inspection_id}/reviews` | Department/super administrator | Record an audited `confirmed`, `rejected`, or `uncertain` human review |
| `GET` | `/vision/analytics` | Department/super administrator | Database-backed scoped inspection and review counts, separated by demo/model source |
| `GET` | `/datasets` | Department/super administrator | List database-backed collection metadata within the caller's department/jurisdiction scope (`limit` 1–100, `offset`) |
| `POST` | `/datasets` | Department/super administrator | Create a collection in an active, authorized department and jurisdiction; creator is derived from JWT |
| `GET` | `/datasets/{collection_id}` | Department/super administrator | Read a scoped collection; out-of-scope IDs return 404 |
| `PATCH` | `/datasets/{collection_id}` | Department/super administrator | Update name/description or archive status; ownership is immutable |
| `POST` | `/datasets/{collection_id}/imports` | Department/super administrator | Multipart `archive` ZIP upload; collection must be active; bounded synchronous validation |
| `GET` | `/datasets/{collection_id}/imports?limit=50&offset=0` | Department/super administrator | List collection-scoped import status and summaries |
| `GET` | `/datasets/{collection_id}/imports/{import_id}` | Department/super administrator | Read import only when it belongs to the authorized collection |
| `GET` | `/datasets/{collection_id}/images?limit=50&offset=0&import_id=...` | Department/super administrator | Paginated image metadata scoped to collection and optional import |
| `GET` | `/datasets/{collection_id}/images/{image_id}` | Department/super administrator | Read metadata only when image belongs to authorized collection |
| `GET` | `/datasets/{collection_id}/images/{image_id}/download` | Department/super administrator | Private attachment; rechecks collection and jurisdiction authorization |
| `GET` | `/datasets/{collection_id}/annotators` | Department/super administrator | Active field workers in the collection department and effective jurisdiction |
| `GET` | `/datasets/{collection_id}/rights-queue?status=PENDING_VERIFICATION` | Department/super administrator | Paginated rights review queue, scoped to one authorized collection |
| `POST` | `/datasets/{collection_id}/images/{image_id}/rights` | Department/super administrator | Append an evidence-backed verify/reject/expire/revoke decision |
| `GET` | `/datasets/{collection_id}/images/{image_id}/rights-history` | Department/super administrator | Read append-only reviewer, timestamp, state, evidence, and rationale history |
| `POST` | `/datasets/{collection_id}/annotation-tasks` | Department/super administrator | Assign one rights-verified image to a same-department, jurisdiction-authorized Field Worker |
| `GET` | `/datasets/{collection_id}/annotation-tasks` | Department/super administrator | Scoped tasks and annotation review history |
| `GET` | `/datasets/annotation-tasks/mine` | Assigned Field Worker | Read only the caller's assigned tasks |
| `GET` | `/datasets/annotation-tasks/{task_id}/image` | Assigned Field Worker | Private inline image access after checking task ownership and scope |
| `POST` | `/datasets/annotation-tasks/{task_id}/submission` | Assigned Field Worker | Submit a taxonomy label and evidence notes |
| `POST` | `/datasets/{collection_id}/annotations/{annotation_id}/review` | Department/super administrator | Independently verify, reject, or record a category disagreement |
| `POST` | `/datasets/{collection_id}/annotations/{annotation_id}/adjudicate` | Department/super administrator | Resolve a disagreement; original annotator and dissenting reviewer are excluded |
| `GET` | `/datasets/{collection_id}/readiness` | Department/super administrator | Database-backed image, rights, annotation, category, and release-eligibility counts |
| `GET` | `/datasets/{collection_id}/releases` | Department/super administrator | Read versioned release registry and approval state |
| `POST` | `/datasets/{collection_id}/releases` | Department/super administrator | Create an immutable pending manifest from currently eligible images |
| `GET` | `/datasets/{collection_id}/releases/{release_id}` | Department/super administrator | Read manifest snapshot and its canonical SHA-256 |
| `POST` | `/datasets/{collection_id}/releases/{release_id}/decision` | Department/super administrator | Approve/reject; creator cannot approve; approval rechecks manifest eligibility |
| `POST` | `/datasets/{collection_id}/releases/{release_id}/export` | Department/super administrator | Export approved, still eligible images; hashes are checked and export audited |

Phase 3D Increment 2 APIs provide imports and private image access; Increment 3 adds governance and release workflows. Newly imported images remain `PENDING_VERIFICATION` and are never training-eligible automatically. Rights decisions append an evidence reference, optional purpose-specific consent reference, rationale, reviewer ID, timestamp, and from/to state. Citizen-source images cannot be verified without documented purpose-specific consent. Rights review never modifies annotation review state.

Annotation tasks can only be assigned to active field workers in the collection department and authorized jurisdiction. Field workers can read and submit only their own assigned tasks. Review and adjudication require an authorized administrator; annotators cannot verify themselves, and a dissenting reviewer cannot adjudicate their own disagreement. Labels use the dataset taxonomy IDs and include `UNCERTAIN`. Release eligibility requires currently verified rights, a verified/adjudicated non-`UNCERTAIN` annotation, available private file storage, and required consent metadata. Release manifests are canonicalized and SHA-256 hashed; the creator cannot approve their release. Export rechecks current rights/annotation states and the content hash of each private image, then records export and audit-log hashes. Training is not activated. These routes use the same department/jurisdiction authorization and never provide public image URLs.

## GIS query parameters

`/gis/features` accepts repeated parameters: `status=submitted&status=assigned`, `category=leakage`, and `layers=incidents&layers=assets`. `search` matches report/asset/maintenance text. Supply all of `west`, `south`, `east`, and `north` for viewport filtering (WGS84 longitude/latitude). PostgreSQL uses PostGIS `ST_Intersects`; SQLite tests use numeric coordinate bounds. Viewports are limited to 20° longitude by 15° latitude. `limit` is per layer (default 500, maximum 500); the response's `truncated` flag means at least one layer had more matching records and the map should be zoomed further. The frontend requests features only after map bounds are available. Omitting bounds remains supported for compatibility but returns only the first limited records per layer; it is not a complete inventory export. No jurisdiction boundary polygons or density surface are available.

## Workflow and status values

Complaint status values: `submitted`, `under_review`, `assigned`, `in_progress`, `resolved`, `rejected`. The API enforces allowed transitions; assigned field workers can start or resolve their assigned work, and a resolution note of at least 10 characters is required. Uploads are rejected for closed complaints.

Complaint registration JSON fields: `title` (5–180 characters), `description` (10–10,000), `category` (2–50), `priority` (`low`, `medium`, `high`), `address` (4–300), optional `area`, and optional paired `latitude`/`longitude` in valid geographic ranges.

The citizen client may supply WGS84 coordinates following explicit browser geolocation permission or manual map selection. The server does not accept a jurisdiction identifier from the citizen; it derives ownership from the account's primary authorized jurisdiction. Coordinates provide field guidance and do not trigger boundary-based jurisdiction routing because boundary polygon data is unavailable.

Water quality creation accepts `jurisdiction`, `location`, optional `asset_id`, `ph`, `turbidity_ntu`, `chlorine_mg_l`, `tds_mg_l`, `source`, and `notes`; ranges are defined by the request schema. These are stored observations, not automated potability certification. `source` is free text and unverified; it does not establish sensor or laboratory provenance. Missing measurements remain null. The schema has no temperature field.

The admin analytics response includes complaint counts by status and category, six calendar months (including the current month) of received counts (by `created_at`) and resolved counts (by `resolved_at`), unresolved high/critical counts, average hours among resolved records with valid timestamps, and jurisdiction-scoped asset, quality-record, active-assignment, and active workers with active assignments counts. Month boundaries and grouping use Asia/Kolkata; empty months return zero. Unresolved cases are excluded from average resolution time. Super Administrators may omit jurisdiction filters for system-wide summaries; Department Administrators are constrained to their effective authorized scope. Citizens and Field Workers are denied access.

## Errors and audit

Validation errors return `422`; missing/invalid credentials return `401`; role/jurisdiction denials return `403`; missing resources return `404`; invalid workflow transitions and duplicate accounts return `409`; rate limits return `429` with `Retry-After`; unsupported image types return `415`; oversized uploads return `413`. Error response JSON uses FastAPI's `detail` field. Auth, complaint, assignment, quality, maintenance, image-analysis, and notification changes create audit events where implemented.

Login and registration are limited by keyed IP and email counters in the shared application database. A `429` response includes `Retry-After`; login errors do not distinguish unknown accounts from incorrect passwords or inactive accounts, and duplicate registration uses a generic conflict message. Configure the proxy trust boundary so the application receives the real client address only from trusted reverse proxies.

Complaint image upload returns an `ImageQualityRead` assessment (`quality_score`, component scores, dimensions, warnings and an action) when OpenCV is available. The combined score is a configurable readability heuristic and has no relationship to damage confidence. If assessment cannot run, `assessment_available=false`; the validated image upload still succeeds.

Persisted inspection responses identify `model_type` as `demo` or `torchscript_classifier`. Demo records always have null category/confidence and `not_applicable` review state. Model scores are not calibrated probabilities. `confirmed_category` in a review is a human observation, not a new AI prediction. The review endpoint never updates complaint status. Review queue and analytics queries apply the caller's authorized jurisdiction filters server-side.

Registration currently does not verify email/identity and login does not require `is_verified`; no delivery provider or approved verification flow is configured. Do not assume that the stored boolean constitutes account verification.

Refresh tokens have JWT expiration and a server-side hashed session record. A successful refresh consumes the previous token and returns a replacement. Reuse of a consumed valid token revokes the login session family. `POST /auth/logout` revokes the family; existing access tokens from that family are rejected. Invalid logout tokens return an idempotent `204` and do not reveal session state. Access tokens created before this migration have no session identifier and remain valid until their short JWT expiry. Browser tokens remain in local storage; this is not a hardened browser session design.

AI inspection access is authorized through the parent complaint and jurisdiction. Citizens see only their own records, Field Workers require a matching assignment, and Department Administrators are scoped by their effective jurisdiction. Review and aggregate endpoints require an administrator. Private image paths are never returned. Human reviews create a review row and audit event; they do not modify complaint status. Dataset validation rejects citizen-source images unless documented consent and usage rights are approved. Phase 3D supports explicitly approved, audited dataset export; it never triggers model training. Offline Phase 3C curation tools remain separate from the authenticated API.

`POST /vision/analyze` returns `image_quality`, UTC `inference_timestamp`, and `human_review_required` in addition to model result metadata. Readability scores are heuristics, not damage confidence. Demo responses assert no category/confidence and have no model prediction to review. A real model result always requires human review before action. Runtime activation requires an explicitly configured candidate ID/path whose latest JSONL registry snapshot is EVALUATED, has `APPROVED_FOR_TESTING` review evidence, and matches configured artifact path, checksum, version, and ordered categories. This testing gate is not production approval. Current environment has no configured candidate, so API analysis remains demo-only.

Complaint image uploads accept JPEG, PNG, and WebP only after signature and full decoder validation. Images are normalized/re-encoded, size and decoded dimensions are bounded, generated storage keys are independent of the supplied filename, and downloads authorize against the parent complaint with private/no-store and `nosniff` headers. Local filesystem storage is not malware-scanned and is not production object storage; no antivirus scanning is active.

## Feature boundaries

The image-analysis endpoint returns `demo_mode` with null `predicted_category` and `confidence` unless a trained compatible TorchScript model is configured. A configured model's score is not necessarily calibrated. AI insights UI remains illustrative and has no AI endpoint. Admin/citizen/field dashboards and reports use scoped complaint/analytics APIs. Water-quality charts use stored readings only; the free-text source label is not independently verified, and the UI produces no safety or potability verdict. JalSaathi uses curated bilingual answers and Web Speech APIs rather than a backend conversational model.
