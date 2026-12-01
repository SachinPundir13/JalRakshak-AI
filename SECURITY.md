# Security Model

## Phase 3D dataset collection API foundation

Dataset collection routes use the existing JWT principal and actual `UserRole` values. This increment permits only `department_admin` and `super_admin`; citizens and field workers are denied. A Department Administrator must have an active assigned department, the requested department must equal that assignment, the jurisdiction must be within `accessible_jurisdiction_ids`, and the department must have an active explicit link to that exact collection jurisdiction. Super Administrators may act across collections only when the department is active and explicitly linked to the active jurisdiction. Collection ownership fields are derived from validated server-side IDs at create and are not patchable. Out-of-scope reads return 404 to avoid disclosing collection existence. These controls are backend authorization; frontend visibility is not relied on.

The application currently has no State Admin, District Admin, or Municipal Admin role values. The first Phase 3D increment does not invent these roles or imply their permissions. Collection metadata creation/update is audited using the existing `audit_logs` service. Database audit records are not tamper-proof: production needs restricted DB privileges, retention controls, protected signing keys if tamper evidence is required, and independent backups.

## Authentication and roles

API requests use signed JWT bearer access tokens. The API loads the active user for each request and enforces role checks on server routes. Public registration always creates a Citizen. Super Administrator provisioning is required for Department Administrators; Field Workers are provisioned by authorized operational administrators. The frontend is not an authorization boundary.

Roles are `citizen`, `field_worker`, `department_admin`, and `super_admin`.

| Role | Complaint access | Operational access |
|---|---|---|
| Citizen | Create complaints; read, track, and upload/view images for their own complaints | No operational records or analytics |
| Field Worker | Read and update only complaints with a matching assignment; submit inspections for assigned complaints | Read own maintenance/quality records within assigned jurisdictions |
| Department Administrator | Read complaints within the intersection of explicit memberships and the active department's jurisdiction mandate; assign only in-scope workers | Manage in-scope assets; view in-scope records and analytics |
| Super Administrator | System-wide complaint and operational access | Manage jurisdiction/department assignments and users; system-wide analytics |

Complaint image listing, upload, and download first authorize access to the parent complaint. A file identifier alone does not grant access. Citizen complaint lists are filtered by `reporter_id`; Field Worker lists use assignment joins; staff queries apply jurisdiction scopes in SQL.

## Jurisdiction rules

The hierarchy is State → District → Municipality → Ward. `legacy` nodes are migration-only scopes for historical free-text labels; they do not imply a verified geographic level. User memberships grant a jurisdiction and its active descendants. For Department Administrators, access is additionally intersected with the descendants of jurisdiction nodes linked to their active Department. Missing department, membership, or department mandate fails closed. Super Administrators are global, but writes still require an existing active jurisdiction.

Jurisdiction scope is enforced in the backend on complaint, asset, assignment, maintenance, water-quality, GIS, and analytics routes. Client filters are usability controls only. Analytics count only records in the caller's authorized scope (or all records for a Super Administrator).

Database constraints also enforce coordinate ranges/pairing, same-jurisdiction complaint/asset references, and the identity pairing between an assignment's field-worker profile and user. Assignment authorization against worker memberships (including inherited child scopes), complaint reporter membership, and Department Administrator mandate intersection remain enforced in the application layer; keep direct database write access restricted to trusted migration/application roles.

## Administrative setup

1. Configure a non-default `DATABASE_URL` and a unique `JWT_SECRET_KEY` (at least 32 characters in production).
2. Apply migrations with `alembic upgrade head`.
3. Create the first Super Administrator using the documented bootstrap command/workflow.
4. As Super Administrator, create State/District/Municipality/Ward nodes through `POST /api/v1/admin/jurisdictions` in parent-first order.
5. Create an active Department linked to its authorized jurisdictions through `POST /api/v1/admin/departments`.
6. Provision a Department Administrator with a department and memberships through `POST /api/v1/auth/provision-user?role=department_admin`.
7. Provision Field Workers and assign their jurisdiction memberships. Citizen signup is enabled only after `DEFAULT_JURISDICTION` resolves to exactly one active jurisdiction by name or code; use a unique code if names repeat.

Do not reuse shared administrator accounts. Review and audit scope changes; membership replacement is recorded in `audit_logs`.

## Migration/backfill policy

Alembic revision `0003_jurisdiction_isolation` adds nullable jurisdiction FKs to preserve rows that cannot be mapped safely. A non-empty legacy text label maps to a `legacy` jurisdiction keyed by its normalized label. Existing `legacy` nodes are reused only when the normalized name has exactly one match. The migration never chooses a State/District/Municipality/Ward just because its name happens to match a historical text label. Blank labels and ambiguous legacy matches remain `NULL`; assignments inherit the complaint's resolved scope and maintenance records inherit the asset scope. User memberships are created only for unambiguous mapped user labels.

Before production migration, back up the database and review the distribution of legacy labels. After migration, review all remaining `NULL` `jurisdiction_id` values and ambiguous labels, create/verify the official hierarchy, and explicitly map unresolved users and records using a department-approved mapping. Do not grant access to unresolved records by broadening a user's scope. Backfill does not infer missing historical geography or department ownership. Existing Department Administrator records with no `department_id` fail closed until explicitly mapped.

The migration and backfill were exercised against SQLite in the earlier phase. PostgreSQL/PostGIS was unverified at that time; the later Phase 6 project context reports a controlled PostgreSQL 19/PostGIS 3.7 integration run. That database was not accessed during the current hardening pass.

## Remaining security work

- Refresh JWTs expire and are rotated through hashed server-side session records. Replay of a consumed signed token revokes that login family; logout revokes the family and session-bound access JWTs. Browser tokens are still stored in localStorage, and pre-Phase 2E access tokens without a session identifier remain valid until their short JWT expiry.
- Refresh-token regression tests cover stored session/hash ownership, cross-user rebinding rejection, expired JWTs, token rotation, replay, logout, and concurrent reuse against SQLite. PostgreSQL row-lock/concurrency behavior has not been runtime-verified; run the explicitly opt-in disposable PostgreSQL/PostGIS suite before production.
- Login and registration use configurable IP/email fixed-window limits, backed by HMAC-keyed counters in the shared application database. The application reads `request.client.host`; it does not parse `X-Forwarded-For` itself. A direct client-supplied forwarding header therefore cannot change the rate-limit identity. When deployed behind a reverse proxy, configure Uvicorn with `--proxy-headers --forwarded-allow-ips=<exact-proxy-addresses>` (for example, `--forwarded-allow-ips=10.20.0.10,10.20.0.11`) using the actual proxy source addresses from the deployment network. Never use `*` or trust public client ranges. Verify from an application request that a trusted proxy supplies the expected client address and that an untrusted peer cannot override it. All app instances must share the same database. These limits do not replace edge/WAF controls.
- `is_verified` is not enforced at login. Public signup currently has no verification UX/provider; agree an identity/email policy and delivery mechanism before enabling it as a production control.
- Complaint upload MIME/signature and decoded image format are validated; the full image is decoded, dimension-limited, and normalized/re-encoded. Generated storage keys do not use submitted filenames, and the displayed attachment filename uses a sanitized stem plus the decoder-derived canonical extension. Re-encoding strips untrusted image metadata. Local files are stored outside app static routes with restrictive filesystem modes where supported, and authorized downloads include `nosniff` and `private, no-store`. Malware scanning is not active, and local filesystem storage is not approved production object storage.
- Production/staging settings reject weak/low-diversity JWT secrets, non-HTTPS or wildcard CORS origins, and relative upload paths. Operators must still keep the absolute upload directory outside any public web root and protect it with filesystem/object-store permissions.
- Audit log retention, tamper resistance, alerting, backup controls, and a formal security review remain deployment work.
- The dedicated PostgreSQL/PostGIS integration service/test is documented but runtime remains unverified in this environment. The historical `0001_initial` migration uses current SQLAlchemy metadata. Validate the complete migration path against a production-like PostgreSQL snapshot before rollout.
- AI inspection rows are authorized through their complaint and jurisdiction. Citizens can inspect only their own reports; field workers need an assignment; Department Administrators use effective department scopes; review and aggregate endpoints require an administrator role. Image files are served only by the existing authorized complaint image endpoint. Human review writes an audit event and review record and does not change complaint status. Complaint images are not automatically used for training; dataset manifests reject citizen-source images unless explicit consent and usage rights are documented and approved. Apply access controls and retention review before any future export.

## Dataset and model artifact handling

### Authenticated dataset ZIP imports (Phase 3D Increment 2)

Only existing Department Administrators and Super Administrators can import, inspect metadata, or download images. Each request resolves an active collection and rechecks its department/jurisdiction ownership; Department Admin access also requires the existing effective jurisdiction scope, and Super Admin access requires the collection's explicit active department/jurisdiction link. Citizens and Field Workers are denied. Import, image, collection, owner, jurisdiction, and storage identifiers are derived or validated server-side. Status and download lookups bind all IDs to the authorized collection and return 404 for inaccessible resources.

The authenticated API reuses `ai.inspection.dataset.acquisition.import_zip`, which validates bounded ZIP members without extracting archive paths, checks entry/type/size/ratio constraints, decodes permitted image formats, computes hashes, detects collection-local duplicates, and assesses quality. Generated filenames are used. New image records remain `PENDING_VERIFICATION`; consent references and source claims are unverified metadata, not rights approval. Complaint storage is not read or copied. Image downloads check parent collection authorization on every request and send validated media type, attachment disposition, `X-Content-Type-Options: nosniff`, and `Cache-Control: private, no-store`.

Local private filesystem storage is an interim implementation, not production object storage. Use a private absolute directory outside the web root, restrictive ACLs, backups, retention/deletion controls, and storage monitoring. Enforce request-body size at the reverse proxy/web server because multipart parsing may spool content before application-level byte checks. The API's database-backed user rate limit does not replace edge request/concurrency limits. Import and accepted/rejected/duplicate/download events are written to `audit_logs`; those ordinary database rows are not tamper-proof. File and database state are coordinated with staging and cleanup, but a host crash between filesystem promotion and database commit can still leave orphan files; schedule a reconciliation/retention process before production.

### Dataset rights, annotation, and release controls (Phase 3D Increment 3)

Rights verification is a separate append-only decision history; it does not approve annotations. An administrator must record a specific evidence reference and rationale. Citizen-source media must have documented, purpose-specific consent before rights verification. An import declaration or image view does not grant permission. Rights state transitions are constrained; verified rights can later expire or be revoked, and readiness/export immediately stop counting/serving the image as eligible.

Field-worker private task image access and submission recheck the image's current rights state; an already assigned task cannot continue once rights are no longer verified.

Annotation assignment requires a rights-verified image and an active field worker in the collection's department and jurisdiction. A field worker can read and submit only their assigned task. Administrators review independently; the assigned annotator cannot verify their own annotation, and a dissenting reviewer cannot adjudicate their disagreement. Submission, review, rejection, disagreement, and adjudication histories include actor IDs and timestamps.

Readiness values are derived from scoped persisted rows and private file existence, not illustrative counts. Releases snapshot eligible records and store a canonical manifest hash. The creator cannot approve their own release; database checks also enforce this. Approval checks the manifest hash and current image rights/annotation states. Export requires an approved release and rechecks image eligibility and SHA-256 bytes before creating a private temporary ZIP; the archive and manifest hashes are recorded. No training activation is performed. Database audit logs are ordinary records and do not provide tamper-proof evidence against a database administrator. PostgreSQL/PostGIS runtime for these governance flows was not independently exercised in the current Phase 6 hardening pass; production storage is not verified.

Phase 3B dataset curation and registry tools are offline local utilities; they add no public routes and do not expose local paths through the application. Unknown license/permission information, missing citizen consent references, unverified annotations, invalid labels, and unsuitable files are excluded from release. Private complaint images are not default training data; purpose-specific consent and usage-rights review are mandatory before an authorized copy is considered. Store manifests, permission references, releases, evaluation reports and model artifacts in access-controlled storage outside the web root and source control. Do not commit these data objects. Registry state is metadata only and does not configure production inference.

Phase 3C adds bounded ZIP intake and local offline curation commands. Those commands use a department-IT-managed OS-account allow-list scoped to source organizations; this file is a workstation guard and is not backed by the application's JWT identity provider. It must be protected with restrictive OS ACLs alongside the private image root, manifests, rights/duplicate hash-chain ledgers, annotation snapshots, candidate releases, reports, and model artifacts. The Python modules are not a security boundary against a local user who can run arbitrary code or edit the policy/ledger. Restrict workstation login and write access, preserve protected backups, and use the CLI only on managed workstations. Separately, the authenticated Phase 3D web API provides collection-scoped imports, rights decisions/history, annotation tasks/reviews, readiness, versioned releases and audited approved export. It does not expose offline CLI files or complaint-image storage. Citizen images still require documented purpose-specific consent and separately verified rights before an authorized copy may be considered. No training/evaluation ran; no data or model is served by the app.

## Phase 6 operational hardening baseline

- `GET /health` is a liveness endpoint and does not test dependencies. `GET /health/ready` executes only `SELECT 1` through the configured SQLAlchemy engine and returns a generic 503 when a SQLAlchemy connectivity error occurs; it does not expose driver messages or credentials.
- The frontend retains its refresh token after network failures and transient refresh responses (for example 429/5xx), allowing a later retry. It clears local credentials only when the refresh endpoint definitively rejects the token with 401/403. This does not replace server-side rotation/replay protections.
- Uvicorn forwarded headers must only be trusted from exact deployment proxy addresses. The app does not parse `X-Forwarded-For` itself. Production still requires HTTPS termination, private object storage, malware scanning, edge/WAF controls, monitored backup and recovery, and formal security review.
- Project-provided Phase 6 context reports the full PostgreSQL 19/PostGIS 3.7 migration integration run succeeded on `jalrakshak_integration7_test`; the Phase 6 hardening pass did not connect to PostgreSQL and does not independently re-verify that result.
