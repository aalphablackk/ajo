# AjoCircle — Owner Deployment Runbook

Updated: 2026-12-07  
Working branch: feature/functional-audit-ui-ux-polish  
Target: Vercel + managed PostgreSQL + Cloudinary + production SMTP

This runbook separates application preparation from the account, data and deployment operations the owner must perform. Never put credentials in Git, screenshots, chat or documentation.

## 1. What the application now supports

- Root Django manage.py and config.wsgi.application are compatible with Vercel's automatic Django detection. No custom api/index.py or routing rewrite is currently required.
- Python 3.12 is pinned in .python-version.
- Vercel Cron calls /api/cron/contribution-reminders/ daily at 19:00 UTC (20:00 Africa/Lagos).
- DATABASE_URL is parsed as PostgreSQL. Production enforces TLS and transaction-pool compatibility (server-side cursors and Psycopg automatic prepared statements are disabled). The provider's pooled URL is for Vercel application traffic; the direct URL is for local migration and backup work.
- Profile pictures use public Cloudinary image delivery. Contribution and payout evidence use Cloudinary authenticated delivery and are streamed by Django only after the existing owner/submitter/recipient permission checks.
- Local development and the standard automated test process continue to use filesystem storage unless Cloudinary is explicitly enabled outside the test process.
- `requirements.txt` is the PostgreSQL/Vercel runtime dependency set. `requirements-mariadb.txt` adds `mysqlclient` for local MariaDB development and the MariaDB CI job; Vercel installs only `requirements.txt`.

## 2. Pull and install

From Windows Command Prompt or PowerShell:

```powershell
cd C:\ajo
git status --short --branch
git pull --ff-only origin feature/functional-audit-ui-ux-polish
git log -1 --oneline
venv\Scripts\activate
python -m pip install -r requirements-mariadb.txt
python -m pip check
```

Use `requirements-mariadb.txt` on the workstation while `.env` points to the existing MariaDB database. Vercel uses the root `requirements.txt`, which contains the PostgreSQL driver but not `mysqlclient`.

Remain on feature/functional-audit-ui-ux-polish. Do not switch to master or main during this work.

## 3. Create Cloudinary credentials

1. Sign in to Cloudinary and create/select the AjoCircle product environment.
2. From the Cloudinary Console dashboard/API credentials, copy the Cloud name, API key and API secret.
3. Keep the API secret server-side. Do not add it to frontend JavaScript, templates, an unsigned upload preset, or a Git-tracked file.
4. Add these locally to .env:
   - CLOUDINARY_ENABLED=True
   - CLOUDINARY_CLOUD_NAME=...
   - CLOUDINARY_API_KEY=...
   - CLOUDINARY_API_SECRET=...
5. Keep the local database connected to the existing MySQL database at this stage.

AjoCircle uploads receipts through the backend using authenticated delivery. Do not create an unsigned public upload preset for financial evidence. Profile pictures are intentionally public; receipts are not.

## 4. Migrate existing images and evidence before database cutover

The current source database has been identified as MariaDB 12.3.2. Django connects to it through `django.db.backends.mysql`, which is the shared Django backend for MySQL and MariaDB. Keep the source MariaDB database and the existing local folders available while this operation runs.

Expected local sources:
- Profile images: MEDIA_ROOT (normally the project media\ folder).
- Contribution and payout receipts: PRIVATE_MEDIA_ROOT (normally private_media\).

First run the dry-run inventory:

```powershell
python manage.py migrate_local_media_to_cloudinary
```

This validates the referenced local files and prints the planned Cloudinary IDs. It does not upload anything.

Review the inventory, then upload:

```powershell
python manage.py migrate_local_media_to_cloudinary --execute
```

The command preserves existing names stored in MySQL. It uses public upload delivery for profile pictures and authenticated delivery for contribution/payout evidence. It verifies existing Cloudinary assets by byte size and can safely skip size-matched assets on reruns.

Cloudinary PDF note: confirm PDF/raw delivery is enabled for the Cloudinary product environment, and verify an authenticated PDF receipt can be streamed through AjoCircle. Do not make receipts public to work around an account-level PDF delivery restriction.

After the upload command reports success, run the storage regression tests and application-level retrieval verification:

```powershell
python manage.py test groups.test_cloudinary_storage accounts.test_cloudinary_profile_storage accounts.test_cloudinary_media_verification
python manage.py verify_cloudinary_media
```

The storage backends import Cloudinary's `api`, `uploader` and `utils` submodules explicitly; do not rely on those modules being exposed as attributes of the top-level `cloudinary` package.

The read-only verification command opens every distinct referenced profile image, contribution receipt and payout receipt through its configured Django storage backend. It reads each complete object, checks its non-empty content and known PDF/image signature, then compares the downloaded byte count with Cloudinary's stored byte count. It does not upload, delete or modify media or database records. A successful result ends with `ALL REFERENCED CLOUDINARY MEDIA WAS RETRIEVED AND SIZE-VERIFIED.`; any failed object causes a non-zero command failure. Signed delivery URLs are redacted from error output. Do not proceed to database cutover if any retrieval check fails.

After retrieval verification:
- Sign in locally and verify profile pictures load.
- As a group owner, open a member's contribution receipt.
- As the submitting member, open their own contribution receipt.
- As the payout recipient, open the payout receipt.
- Sign in as an unrelated user and confirm evidence requests return 404.
- Test both PDF and image receipts.
- Keep the original media and private_media folders plus a separate backup until cutover has passed.

If the command reports missing files or a Cloudinary ID conflict, stop and resolve it. Do not cut over with missing or mismatched evidence.

## 5. Export the MariaDB application data

Take a full native MariaDB backup first for disaster recovery. Also create a Django application-data fixture for portable transfer. The source AjoCircle schema was confirmed as MariaDB 12.3.2 with 32 InnoDB tables and no schema-scoped procedures, functions, triggers or events. Django's `django.db.backends.mysql` setting is the shared backend and does not mean the server is Oracle MySQL. The repository now ignores the deployment-backups folder, SQL dumps and backup files; keep the artifacts there locally and do not commit them.

With the local .env still connected to the source MariaDB server, use the database name/user/host/port from your .env. Use a `mariadb-dump`/`mysqldump` client version compatible with the actual server version; do not assume the executable's product name identifies the server. The command prompts for the password (it is not placed in your command history):

The current workstation has the matching MariaDB 12.3 utility installed at `C:\\Program Files\\MariaDB 12.3\\bin\\mariadb-dump.exe`. Use the full path so Windows does not accidentally select the older XAMPP MariaDB 10.4.32 client or the separate MySQL 8.4 client.

```cmd
if not exist deployment-backups mkdir deployment-backups
"C:\\Program Files\\MariaDB 12.3\\bin\\mariadb-dump.exe" --host=127.0.0.1 --port=3306 --user=root --password --single-transaction --routines --triggers --events --hex-blob --no-tablespaces --default-character-set=utf8mb4 --result-file=deployment-backups\\ajocircle-mariadb-full-20261207.sql ajo_db
```

The command prompts for the password; do not put the password in the command or shell history. Replace the connection values with the actual `DB_USER`, `DB_PORT` and `DB_NAME` where they differ. For other environments, select a `mariadb-dump` client compatible with the actual server version. Do not select an executable based only on the `mysqldump` filename.

Then create the portable Django application-data fixture while Django is still connected to the source MariaDB database. On Windows, use UTF-8 mode so values such as the Naira symbol serialize correctly:

```cmd
python -X utf8 manage.py dumpdata --natural-foreign --indent 2 --exclude contenttypes --exclude auth.permission --exclude admin.logentry --exclude sessions --output deployment-backups\\ajocircle-data.json
```

Validate that it parses as JSON and contains serialized objects:

```cmd
python -X utf8 -c "import json,pathlib; p=pathlib.Path('deployment-backups/ajocircle-data.json'); data=json.loads(p.read_text(encoding='utf-8')); print('Fixture records:',len(data)); print('Fixture bytes:',p.stat().st_size); assert data and isinstance(data,list), 'Fixture is empty or invalid'; print('Portable Django fixture validation passed.')"
```

The JSON fixture is the file we will load into PostgreSQL. It preserves Django model data and primary keys; Django migrations will create the PostgreSQL schema first. Keep the MariaDB-native SQL dump separately for recovery.

Store the native database backup and JSON fixture outside Git. Do not put backups under a public media folder. Confirm the fixture is non-empty and retain the source code revision used for the export.

**Important format distinction:** `ajocircle-mariadb-full-20261207.sql` is the native MariaDB disaster-recovery backup. Do not pass this MariaDB SQL dump directly to PostgreSQL's `psql`; the DDL, data types, engine clauses and SQL dialect are not a portable PostgreSQL import format. Use the Django JSON fixture as the data-transfer file for the PostgreSQL rehearsal. A separate scratch MariaDB restore test is a valuable backup/restore confidence check, but it does not need to block an isolated PostgreSQL migration rehearsal while the source `ajo_db` remains unchanged. It must be completed before relying on the native dump as a proven recovery artifact and before final production cutover.

The fixture is an application-data export, not a replacement for the native MariaDB backup. Framework-owned content types, permissions, admin log entries and sessions are excluded from the transfer fixture and recreated or discarded on the destination.

## 6. Create and prepare managed PostgreSQL

1. Create the managed PostgreSQL database with your selected provider.
2. Copy both provider connection strings:
   - Pooled connection URL for Vercel application traffic.
   - Direct connection URL for local migrations, data import and backup/restore.
3. Keep the source MariaDB database unchanged while preparing PostgreSQL.
4. For the local import session, change only local .env:
   - Set DATABASE_URL to the direct PostgreSQL URL.
   - Set DB_TRANSACTION_POOLING=False for the local direct connection (or leave it unset in development; it defaults to False).
   - Set CACHE_BACKEND=database in the local .env before creating the PostgreSQL cache table and keep it for the PostgreSQL rehearsal.
   - DIRECT_URL is documentation/operator reference; Django commands use DATABASE_URL.
   - DATABASE_URL takes precedence over DB_ENGINE and DB_*.
5. Verify the project connects to PostgreSQL and create its schema with the committed Django migrations:

```powershell
python manage.py check
python manage.py migrate --noinput
python manage.py createcachetable django_cache
```

If Django reports that the cache table already exists, inspect the table and migration state rather than repeatedly forcing creation.

Load the fixture while Django is connected to the target PostgreSQL database:

```cmd
python manage.py loaddata deployment-backups\\ajocircle-data.json
```

Then reconcile every imported fixture object against PostgreSQL:

```cmd
python manage.py verify_migration_fixture deployment-backups\\ajocircle-data.json
```

This read-only check compares each fixture model's primary-key set, every concrete field value, and every serialized many-to-many relationship with the connected database. It detects missing records, unexpected records and field/relationship mismatches. DateTimeField comparisons normalize to the millisecond precision preserved by Django's JSON fixtures; a difference of one second or more remains a mismatch. It never writes to the database.

A successful login on the PostgreSQL rehearsal database updates Django's `accounts.User.last_login` timestamp. This is sign-in metadata, not the user's password, credential hash or permission state, and it does not cause an authentication failure. If the target database was used for sign-in testing after the fixture was exported, compare the source and target values first. Only when the newer target value is confirmed to be from a post-export rehearsal login, run the verifier with this explicit, narrowly scoped exception:

```cmd
python manage.py verify_migration_fixture deployment-backups\\ajocircle-data.json --ignore-field accounts.User.last_login
```

The command prints every explicitly ignored field. Do not use this option to hide unexplained differences or ignore business/financial fields. Without the option, the verifier continues to compare `last_login` normally.

Then run:

```cmd
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --noinput
```

Do not restore a MariaDB SQL dump directly into PostgreSQL. Django creates the PostgreSQL schema; a portable fixture or purpose-built ETL imports application data.

Before cutover compare:
- Users and email-verification state.
- Groups, memberships, invitations and owner access.
- Cycles, participants, payout positions, rounds and scheduled dates.
- Contribution submissions, references, evidence names, statuses and amounts.
- Payouts, recipients, evidence names, dispute/review history and amounts.
- Existing-Ajo historical import records and reviews.
- Notifications and support tickets.
- Representative group/member financial reports and money totals.

Preserve primary keys and relationships. If fixture loading fails or constraints reject source data, stop and fix the import mapping; do not edit financial values to force a successful import.

## 7. Vercel project and environment variables

Create a Vercel project linked to the repository root. Use feature/functional-audit-ui-ux-polish for a Preview deployment first. Do not mark it as the production branch until the feature has been accepted and merged to the intended production branch. Before launching a commercial/public AjoCircle service, confirm the Vercel plan permits the intended commercial use; Hobby is intended for personal, non-commercial projects.

Add these values in Vercel Project Settings for the appropriate Preview/Production environments. Use actual provider values, not placeholders.

Generate two independent random values locally for `SECRET_KEY` and `CRON_SECRET`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Copy each result directly into its corresponding secret field. Never reuse the Django secret as the Cron secret.

| Variable | Instruction |
|---|---|
| ENVIRONMENT | production |
| DEBUG | False |
| SECRET_KEY | New, long, random production-only Django secret |
| ALLOWED_HOSTS | Exact Vercel hostname(s), later custom domains; hostnames only, no scheme |
| CSRF_TRUSTED_ORIGINS | Exact HTTPS origins with https:// |
| SITE_URL | Canonical HTTPS Vercel URL or custom domain |
| DATABASE_URL | Pooled PostgreSQL URL for application requests |
| DB_TRANSACTION_POOLING | True for the pooled transaction-mode URL |
| CLOUDINARY_ENABLED | True |
| CLOUDINARY_CLOUD_NAME | Cloudinary cloud name |
| CLOUDINARY_API_KEY | Cloudinary API key |
| CLOUDINARY_API_SECRET | Cloudinary API secret |
| CRON_SECRET | Random secret of at least 32 characters |
| EMAIL_BACKEND | django.core.mail.backends.smtp.EmailBackend |
| EMAIL_HOST | SMTP provider host |
| EMAIL_PORT | Provider port, commonly 587 with TLS |
| EMAIL_HOST_USER | Authenticated SMTP account |
| EMAIL_HOST_PASSWORD | Provider password or app password |
| EMAIL_USE_TLS | True for STARTTLS on port 587 |
| EMAIL_USE_SSL | False when TLS is used |
| DEFAULT_FROM_EMAIL | Verified sender; for Gmail it must match EMAIL_HOST_USER |
| EMAIL_TIMEOUT | 20 |
| CACHE_BACKEND | database |
| TRUST_PROXY_SSL_HEADER | True for Vercel's trusted HTTPS proxy |

Do not set local MySQL DB_* values in Vercel. Do not use the direct PostgreSQL connection string for Vercel application traffic. A persistent PRIVATE_MEDIA_ROOT volume is no longer required.

When you add a custom domain, update both ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS with the exact host/origin. CORS is not required for the current same-origin Django-rendered application. CORS would only be needed if a separately hosted frontend or external browser client later calls the API from another origin; do not add wildcard CORS rules.

## 8. Initial Preview deployment and checks

Before production:
1. Deploy the feature branch as a Vercel Preview and inspect the build logs.
2. Confirm Django WSGI detection and Vercel collectstatic behaviour.
3. Confirm homepage, login, registration, email verification and password reset.
4. Confirm static CSS, JavaScript, images, fonts and manifests load.
5. Confirm profile-image uploads and existing profile images load from Cloudinary.
6. Confirm contribution evidence upload, inline preview and download for permitted users.
7. Confirm payout evidence upload, inline preview and download for permitted users.
8. Confirm unrelated users cannot access evidence.
9. Confirm SMTP delivery in real inboxes and verify SPF, DKIM and DMARC for the sender domain.
10. Manually call the protected Cron endpoint from Preview to verify authentication and response behaviour. Vercel schedules in vercel.json run only on Production deployments, so verify the scheduled invocation after the production deployment. On Hobby, execution has hour-level rather than minute-level precision and may occur any time within the configured hour. Confirm logs and duplicate protection.
11. Exercise group, cycle, contribution, payout, dispute, review and reporting workflows against PostgreSQL.
12. Inspect logs, function duration, Cloudinary usage and database connection behaviour.

Cron path: /api/cron/contribution-reminders/  
Schedule: 0 19 * * * UTC (20:00 Nigeria time; on Hobby, Cron execution has hour-level precision and may occur any time within that hour).

## 9. Backup and cutover

- Keep MariaDB in read-only/maintenance mode during the final cutover window.
- Stop the old reminder schedule and write-producing workers.
- Take a final consistent MariaDB backup and final fixture/ETL delta.
- Confirm every referenced media file has a corresponding Cloudinary object.
- Load the final data delta into PostgreSQL and compare row counts, relationships, financial totals and media mapping.
- Take a managed PostgreSQL backup and maintain a separate Cloudinary asset inventory/backup plan.
- Run production smoke tests before allowing user writes.
- Keep original MySQL and media backups read-only until the new service is stable and a restore rehearsal has succeeded.
- Do not allow old and new databases to accept independent writes after cutover.

## 10. Still not proven

CI cannot validate the actual Cloudinary account, managed PostgreSQL provider, Vercel runtime, SMTP sender, Cron execution, production hostnames or real user-data migration. These require the owner's accounts and a Preview/staging deployment.

Do not declare AjoCircle production-ready until these checks have passed.
