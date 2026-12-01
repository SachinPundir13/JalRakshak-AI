# Database Schema: Jurisdictions and Tenant Ownership

## Phase 3D dataset management (revisions `0007_dataset_collections` and `0008_dataset_imports`)

`dataset_collections` is a metadata namespace owned by one active department and one active jurisdiction. It stores a unique name within `(department_id, jurisdiction_id)`, optional description, creator, active/archived status and timestamps. Foreign keys restrict deletion of referenced departments, jurisdictions and users. A composite FK to `department_jurisdictions(department_id, jurisdiction_id)` prevents even direct database writes from associating a collection with an unrelated department/jurisdiction pair. Each collection jurisdiction therefore needs an explicit department link; a parent mandate alone does not satisfy this collection-ownership FK. The database also enforces the allowed status set and indexes department, jurisdiction, creator, and scope/creation time. Application authorization additionally verifies the current user; FK validity alone does not imply authorization.

Revision `0007_dataset_collections` is additive and has no data backfill. Revision `0008_dataset_imports` adds `dataset_imports` and `dataset_images`, with no backfill. `dataset_imports` stores collection/scope/uploader, dataset version, state, counts, sanitized JSON summary, and timestamps. `dataset_images` stores import/collection/scope/uploader, generated private key, SHA-256/perceptual hashes, validated type/size/dimensions, quality assessment, source/rights/consent metadata, rights state, annotation state, and timestamp. No raw image bytes or public URL are stored in the database.

Composite FKs enforce import ownership matches its collection and image ownership matches both its import and collection. Restrictive FKs preserve parent metadata. Uniqueness protects generated storage keys and exact content hashes within a collection; a duplicate reference is constrained to an image in the same collection. Check constraints restrict import, rights, annotation, ingestion, count, and dimension values. Indexes support collection/import/scope/uploader listings. SQLite tests cover upgrade from 0007, indexes/FKs/constraints, downgrade and re-upgrade. PostgreSQL/PostGIS runtime remains unverified. Downgrade from 0008 drops image and import metadata and the composite collection index if created by the migration; it does not remove image files. Back up metadata and separately handle private files before downgrade. Downgrading 0007 then deletes collection metadata as well.

## Phase 3D governance (revision `0009_dataset_governance`)

`dataset_rights_reviews` is append-only per API and records image/collection scope, reviewer, from/to rights status, evidence and consent references, rationale, and decision time. `dataset_images.rights_status` remains the current state. Rights and annotation states are separate.

`dataset_annotation_tasks` binds one image to an assigned Field Worker and assigning administrator. `dataset_annotations` stores one submission per task with stable category ID, notes, annotator, current review state, and submission time. `dataset_annotation_reviews` appends submission, verification, rejection, disagreement, and adjudication events with the acting user's ID, category, rationale, and timestamp. Composite FKs ensure task/annotation/review scope matches the parent image and collection. Application authorization further requires a Field Worker assignment in the department/jurisdiction; reviewers and adjudicators must be authorized administrators and cannot self-review.

`dataset_releases` stores collection-scoped unique version, immutable JSON manifest snapshot, canonical SHA-256, creator, approval actor/time, status, and decision rationale. Checks forbid self-approval and require approval metadata when status is approved. `dataset_export_logs` records actor, release/scope, manifest and archive hashes, image count, and time. Readiness and manifest creation re-hash private image bytes against their ingest SHA-256; missing and changed files are counted separately and excluded from release eligibility. `0009_dataset_governance` is additive with no backfill. Its downgrade deletes rights/annotation histories, tasks, releases and export logs; back up first. The migration has special handling for fresh databases where legacy `0001_initial` may have created current metadata tables ahead of Alembic. SQLite upgrade/downgrade tests cover the chain. PostgreSQL runtime remains unverified.

## Jurisdiction hierarchy

`jurisdictions` stores administrative nodes. `parent_id` forms the tree and has a restrictive self-FK. Application validation enforces State → District → Municipality → Ward; database checks constrain the allowed level values, while `legacy` is reserved for backfill. Codes are unique and sibling names are unique. Deactivate children before deactivating a parent.

`departments` represents a government department. `department_jurisdictions` links a department to the nodes it administers. `users.department_id` links Department Administrators and Field Workers to their department where assigned.

`user_jurisdictions` links a user to one or more jurisdiction nodes, records the assigning administrator, and marks a primary node. Active child nodes are included in the user's scope. For a Department Administrator, effective scope is the intersection of the user's membership descendants and the active Department's jurisdiction descendants. A missing department or either side of this scope returns no records.

## Ownership columns and relationships

The following tables have nullable `jurisdiction_id` foreign keys to `jurisdictions.id`, restrictive on delete, and indexed for scope queries:

- `users` (plus `department_id`)
- `complaints`
- `assignments`
- `infrastructure_assets`
- `water_quality_records`
- `maintenance_records`

Nullable ownership is deliberate for safe migration: historic records with blank, ambiguous, or unverified geography remain unmapped rather than being assigned arbitrarily. New complaint creation derives ownership from the citizen's primary membership. New assignments copy the complaint jurisdiction and require the worker to be authorized there. New maintenance and quality records derive or validate jurisdiction server-side; asset/complaint jurisdiction mismatches are rejected.

`complaint_images` inherits authorization from its parent `complaints` row; it stores no independent client-controlled jurisdiction. `notifications` remain user-owned. `audit_logs` record actor and scope-changing operations.

## Database-enforced integrity (revision 0004)

`complaints` and `infrastructure_assets` enforce paired latitude/longitude values and WGS84 latitude/longitude ranges with CHECK constraints. Both retain nullable coordinates for records without a location. A unique `(id, jurisdiction_id)` key supports composite foreign keys.

`assignments` has composite FKs enforcing that its jurisdiction matches the referenced complaint and that its field-worker ID matches the stored worker user ID. The worker user ID is backfilled from existing field-worker rows. Assignment authorization against a worker's memberships remains application-enforced because memberships on a parent jurisdiction authorize descendant assignments; a direct FK to an exact membership row would incorrectly reject that supported inheritance. The membership API rejects removing a worker scope while assignments reference it. `maintenance_records` and asset-linked `water_quality_records` have composite FKs requiring the record jurisdiction to match its asset. A migration preflight stops on detected cross-jurisdiction references rather than silently repairing them.

These ownership FKs remain nullable where needed for historical rows with unresolved jurisdiction. New API workflows require resolved active ownership. PostgreSQL constraints are enforced by the server; SQLite test connections explicitly enable `PRAGMA foreign_keys=ON`.

## Principal relations

```text
Jurisdiction 1 ── * Jurisdiction (parent / children)
Department * ── * Jurisdiction (department_jurisdictions)
User * ── * Jurisdiction (user_jurisdictions)
Department 1 ── * User (department_id)
Jurisdiction 1 ── * Complaint / Asset / Assignment / Quality / Maintenance
Complaint 1 ── * ComplaintImage / Assignment
FieldWorker 1 ── * Assignment
Asset 1 ── * MaintenanceRecord / WaterQualityRecord
```

## Migration and backfill

### AI inspection records (revision `0006_ai_inspections`)

`ai_inspections` stores each requested image analysis, including image/complaint IDs, jurisdiction, requesting user, model type/name/version, optional prediction/category/confidence, alternative model outputs, processing state, review state, safe explanatory payload and timestamp. Composite foreign keys bind `(complaint_id, jurisdiction_id)` to the complaint's scope and `(image_id, complaint_id)` to the same complaint's image. Revision `0006` creates a unique composite image key/index when an older schema lacks one. Indexes support jurisdiction/review queues and complaint history.

`ai_inspection_reviews` stores reviewer, decision, optional human-confirmed category, notes, and timestamp. Review decisions are created through an audited API. Demo inspections have no prediction and begin `not_applicable`; configured model records begin `pending`. Review data never changes the complaint status. The migration is additive and does not update existing complaint records. Downgrade removes these new inspection and review tables and therefore deletes their data; back up before using it. The migration is safe around the historical `0001_initial` metadata-based table creation by checking whether the new tables already exist.

`0003_jurisdiction_isolation` creates tenant tables, adds nullable FKs, and creates indexes. Existing normalized free-text jurisdiction labels are preserved as `legacy` nodes; matching uses a normalized label and does not infer an official administrative level. User membership is created from the user's own known label. Assignment ownership follows its complaint; maintenance ownership follows its asset. Records with missing or ambiguous source labels remain `NULL` and are preserved. `0004_spatial_integrity` adds coordinate checks and composite same-jurisdiction ownership FKs, backfills worker user IDs, repairs geometry points from coordinate columns on PostgreSQL, and checks for cross-scope mismatches before adding constraints.

Before upgrading a production database, take a backup and inventory legacy `jurisdiction` strings. After upgrade, explicitly reconcile `NULL` ownerships using an authoritative department-approved mapping. Verify Department Administrator `department_id`, department jurisdiction links, and user memberships before enabling those accounts. Never backfill unknown records to a default jurisdiction. SQLite migration preservation is covered by tests; PostgreSQL/PostGIS must be validated on a staging copy before deployment. Downgrading revision 0003 removes new normalized ownership and membership data, so restore from backup if that metadata must be retained.

## Indexes and spatial storage

Jurisdiction FK columns and membership lookup columns have B-tree indexes. `complaints.location_geom` and `infrastructure_assets.location_geom` are PostGIS `geometry(Point,4326)` columns with GiST indexes. API writes use longitude/latitude order in WKT; migration `0004` repairs stored geometry from coordinates and adds PostgreSQL triggers so later inserts/updates keep geometry derived from the coordinate columns. Viewport filtering uses an indexable geometry envelope. `/gis/nearby` uses an indexable geometry envelope as a candidate filter and `ST_DWithin` on a cast to `geography(Point,4326)` for exact metre distance. SQLite uses a coordinate bounding box and a Haversine calculation as a test/development fallback.

The schema has no jurisdiction polygon/boundary column or authoritative boundary dataset. Boundary containment queries are not supported; they should be added only with validated polygon ownership and an indexed PostGIS geometry column.

## Migration audit note

The inspected chain is `0001_initial` → `0002_postgis_gis` → `0003_jurisdiction_isolation` → `0004_spatial_integrity`. `0001_initial` still calls `Base.metadata.create_all`, so its result depends on the ORM metadata version imported when an empty database is migrated.

### Initial migration decision

Do not replace the body of `0001_initial` in place without an inventory of every database that may have applied it. Alembic will not rerun a changed revision on databases already stamped `0001`, while fresh or unstamped databases would receive a different schema. That creates two histories under the same revision ID. The safest long-term approach is a separate, checked-in frozen schema baseline for *new databases*, plus an explicit bootstrap/stamp procedure that brings the database to the existing `0004` head; existing databases continue through the current chain. The frozen baseline should be generated from an approved schema snapshot, reviewed for both SQLite and PostgreSQL, and tested against a restored production-like backup before changing installation instructions. That baseline/bootstrap is not implemented in this change because the historical `0001` snapshot and deployed database inventory are not available to establish equivalence safely.

### Supported upgrade and downgrade paths

- New or existing compatible databases upgrade with `alembic upgrade head`. Revision `0004` aborts on invalid coordinate pairs/ranges or cross-jurisdiction assignment/asset relationships; reconcile from an authoritative source and retry.
- Tested SQLite paths include an empty upgrade to head, downgrade from `0004` to `0003`, downgrade from `0003` to `0002`, and a legacy-style re-upgrade to head. A gated PostgreSQL/PostGIS integration test performs the same upgrade/legacy path when explicitly configured.
- Downgrade from `0004` to `0003` removes the new composite constraints, triggers, and the redundant assignment worker-user column.
- Downgrade from `0003` to `0002` removes normalized jurisdiction FKs, departments, jurisdiction rows, and user memberships. This is data-destructive; restore from backup if this metadata matters. Legacy text labels remain on operational records. A later re-upgrade reconstructs `legacy` nodes and relationships from unambiguous normalized labels, but the former jurisdiction UUID identity and hierarchy/membership metadata are not preserved; new UUIDs may be generated.
- Downgrade through `0002` is intentionally unsupported because that revision conditionally adds GIS columns and has no per-database record of which columns it owned. Its downgrade fails closed.
- Downgrade from `0001` drops the application tables and all their records. The PostGIS extension is left installed because extensions may be shared.

Before production rollout, take a consistent backup and test restore; confirm the database is at the expected Alembic revision; inspect the 0004 preflight queries; run migrations during a controlled release window with a role that has required DDL/PostGIS privileges; and retain logs plus a tested rollback/restore plan. Do not treat schema downgrade as the normal rollback mechanism for destructive data migrations.

`backend/tests/test_postgres_integration.py` is an opt-in runtime check for an empty disposable PostgreSQL/PostGIS database. It is skipped unless `POSTGRES_TEST_DATABASE_URL` is set; the exact command and database safeguards are documented in `INSTALLATION.md`. PostgreSQL/PostGIS runtime remains unverified until that test is run successfully against a real server.

## Phase 2C data use (no schema migration)

Phase 2C reuses the existing schema. `/admin/analytics/summary` applies the authenticated principal's allowed jurisdiction IDs in SQL aggregate queries. It returns complaint status/category counts, six recent calendar months of received and resolved counts (received is grouped by `created_at`; resolved is grouped by `resolved_at`), unresolved high/critical counts, average hours for resolved rows with non-null timestamps, assets, quality record count, active assignments, and distinct field workers with active assignments. Unresolved complaints do not enter the resolution-time average. Department Administrator scope remains the intersection of user membership descendants and department mandate descendants. Field Workers and Citizens receive 403 for this endpoint; Super Administrators may query system-wide or request a permitted explicit jurisdiction.

The water-quality dashboard reads existing `water_quality_records` through the role- and jurisdiction-scoped list API. The record stores pH, TDS, turbidity, residual chlorine, `sampled_at`, and a free-text `source` label. It has no temperature column, no `is_synthetic` or independently verified provenance flag, and no documented project standard for declaring a sample safe. UI therefore preserves null values, shows the recorded source label as unverified metadata, marks the newest returned sample stale after 24 hours, and does not assign safety status. The dashboard loads at most the 100 newest records per request.

Citizen complaint coordinates continue to use the existing nullable latitude/longitude pair and `location_geom` point (WGS84, longitude/latitude order). The client sends coordinates only after explicit geolocation consent or manual map selection; backend Pydantic and database coordinate checks validate ranges and paired values. The server derives jurisdiction from the citizen's authorized primary membership. Since no authoritative boundary polygon dataset exists, a pin is not used to infer jurisdiction and the UI explains this routing limitation. Existing records without coordinates remain valid and are not given fabricated locations.

GIS responses are still scoped by role and jurisdiction and limited to 1,000 results per layer. Complaint description text is omitted from map feature details; the GIS popup uses operational fields and public complaint reference. There are no district/ward polygon layers or density aggregates, and feature-cap truncation can affect displayed area/category counts for large viewports.

Phase 2C verification used SQLite. PostgreSQL/PostGIS runtime, query plans, and geography trigger behavior remain **unverified**; no migration or schema change was applied in this phase.

## Phase 2E authentication persistence (revision 0005)

`refresh_token_sessions` stores the refresh token identifier, login-family UUID, owning user, SHA-256 digest of the high-entropy signed token, expiry, revocation timestamp, replacement identifier, and creation time. Raw bearer tokens are never stored. The user FK cascades on user deletion. A session family is revoked on logout and on replay of a correctly signed, already-consumed refresh token; session-bound access JWTs are rejected when no unrevoked, unexpired family row remains. Expired session rows are removed when a new token pair is issued. Access tokens created before this revision lack a session identifier and are bounded only by their JWT expiry.

`auth_rate_limit_buckets` stores fixed-window counters keyed by HMAC-SHA256 values derived from the endpoint, client-IP/email dimension, and window. It does not store raw IP addresses or email addresses. PostgreSQL `INSERT .. ON CONFLICT DO UPDATE` and SQLite's equivalent increment counters atomically across concurrent workers that share the same database. Expired buckets are pruned on authentication requests. Production deployments need all API instances on the same PostgreSQL database and should also use edge abuse protections; configure trusted proxy handling so spoofed forwarded headers are not accepted.

Revision `0005_auth_security` adds these two tables and supporting indexes. Existing user, complaint, and jurisdiction records are not rewritten. Its upgrade checks for tables/indexes created by the historically metadata-dependent `0001_initial` and creates missing objects, so an existing database at `0004` and a new database both reach the same logical table definitions. As with prior revisions, production should be backed up and tested against a restored staging copy. The downgrade deletes refresh-session and rate-limit state; do not downgrade while relying on those records.

Citizen registration currently leaves `users.is_verified` false by default, but login does not enforce verification. No email/identity verification channel or approved account-verification policy exists, so verification remains a documented product/security decision rather than a fabricated email workflow.

Phase 2E SQLite migration/API tests cover token rotation/replay/logout, expiry, invalid tokens, rate limits, and upload normalization. PostgreSQL/PostGIS runtime remains unverified until the dedicated opt-in integration suite runs against the disposable local service documented in `INSTALLATION.md`.
