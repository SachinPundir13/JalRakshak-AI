# Operations Runbook (Deployment Baseline)

This runbook is a starting procedure, not a claim that production infrastructure is configured. A database/platform administrator must adapt it to the approved hosting environment and retention policy. Never use a development or user database as a restore target.

## Release and migration procedure

1. Confirm the release artifact, settings, CORS origins, private storage roots, service account permissions, and approved database target.
2. Take and verify a database backup and a coordinated private-file-storage snapshot before migration. Pause imports/uploads during the snapshot so database metadata and immutable image bytes have a consistent recovery point.
3. Apply `alembic upgrade head` once from a controlled release job using the deployment migration role; do not run migrations independently from every API worker.
4. Verify Alembic revision, PostGIS availability, readiness endpoint, scoped API smoke checks, and stored-file access before shifting traffic.
5. Prefer a forward corrective migration for a failed release. Do not use downgrade as an automatic rollback: some historical downgrades delete feature data. Restore the database and coordinated private storage to a separate recovery deployment if rollback is required.

## PostgreSQL backup

Use a dedicated least-privilege backup role, a PostgreSQL client compatible with the server major version, and a protected `PGPASSFILE` managed by the host secret store/ACLs. Do not put passwords in shell history, command arguments, reports, or logs. Store encrypted backups in access-controlled storage with retention and immutability controls. The placeholders below are not real endpoints or credentials.

```powershell
$env:PGPASSFILE = 'C:\secure\secrets\pgpass.conf'
$database = 'jalrakshak'
$backup = 'E:\protected-backups\jalrakshak-YYYYMMDD-HHMM.dump'
pg_dump --host '<approved-db-host>' --port 5432 --username '<backup-role>' --format=custom --file $backup --dbname $database
if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed; do not mark this backup complete.' }
pg_restore --list $backup | Out-File -Encoding utf8 "$backup.list"
if ($LASTEXITCODE -ne 0) { throw 'Backup archive validation failed.' }
Get-FileHash -Algorithm SHA256 $backup
Remove-Item Env:\PGPASSFILE
```

Back up private complaint and dataset image storage separately. Preserve object version IDs, encryption metadata, and access-control configuration. Record the database revision and PostgreSQL/PostGIS versions with the backup without recording secrets or image contents in the operations report.

## Restore drill

Restore only into a newly provisioned, empty, isolated recovery database with compatible PostgreSQL/PostGIS extensions and a restricted recovery role. Confirm the destination identity before starting. Do not use `--clean`, `DROP`, or an existing development/production database as the target.

```powershell
$env:PGPASSFILE = 'C:\secure\secrets\pgpass.conf'
pg_restore --host '<approved-recovery-host>' --port 5432 --username '<restore-role>' --dbname '<new-empty-recovery-database>' --role '<application-role>' --no-owner --exit-on-error 'E:\protected-backups\jalrakshak-YYYYMMDD-HHMM.dump'
if ($LASTEXITCODE -ne 0) { throw 'Restore failed; quarantine this recovery instance for investigation.' }
Remove-Item Env:\PGPASSFILE
```

Restore corresponding private files into an isolated private storage root. Run read-only checks for Alembic revision, foreign-key/integrity constraints, row-count reconciliation, and SHA-256 matches between stored files and database metadata. Run the approved API smoke tests against the recovery instance. Record recovery time and point, discrepancies, and corrective actions. Repeat drills at a formally approved cadence; no recovery objective is currently established by this repository.

## Health, logs, and alerting

- Use `GET /health` as process liveness and `GET /health/ready` as database readiness. The readiness endpoint runs `SELECT 1` and returns a generic 503; it is not a monitoring/metrics system.
- Route application stdout/stderr through the hosting platform's protected log collector. Restrict log access and retention; never log access tokens, passwords, full database URLs, citizen narratives, consent evidence, private file paths, or image bytes.
- Alert on repeated readiness failure, process restarts, authentication abuse, storage capacity, backup/restore failure, and error-rate changes. Configure alert delivery and escalation in the selected platform; this repository does not provision those services.

## Network and security controls

- Terminate HTTPS at the approved reverse proxy/load balancer. Configure Uvicorn forwarded headers to trust only the exact proxy source addresses; never trust arbitrary `X-Forwarded-For` values or use `--forwarded-allow-ips=*` on a public deployment.
- Restrict CORS to explicit HTTPS frontend origins. Keep secrets in the deployment secret manager and inject them at runtime; never place credentials in Vite `VITE_*` values or committed files.
- Put rate limits at the edge/WAF as well as the database-backed application limits. The application does not integrate an external WAF or malware scanner.
- Until a production private object-storage adapter, malware scanning/quarantine service, retention policy, and recovery controls are implemented and verified, local filesystem image storage is development-only.
