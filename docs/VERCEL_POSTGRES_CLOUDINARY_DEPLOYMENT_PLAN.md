# AjoCircle Deployment Plan — Vercel, PostgreSQL and Cloudinary

- Updated: 2026-12-06
- Repository: `aalphablackk/ajo`
- Working branch for this plan: `feature/functional-audit-ui-ux-polish`
- Decision status: **Owner-selected deployment direction; implementation and staging verification remain open**
- Application: Django 6.1.2 / Python 3.12, current source configured for MySQL by default with an existing PostgreSQL backend option.

## 1. Selected deployment direction

The product owner has selected this direction:

| Concern | Selected direction | Important condition |
|---|---|---|
| Django application | Vercel Python runtime | Build, WSGI detection, static files, function duration and production behaviour must be verified on a staging deployment |
| Database | Managed PostgreSQL (Prisma Postgres is the previously discussed candidate) | Existing MySQL data must be migrated and validated; do not restore a MySQL SQL dump directly into PostgreSQL |
| Uploaded files | Cloudinary | Separate public profile-photo handling from authenticated/private contribution and payout evidence |
| Scheduled reminders | Vercel Cron calling a protected Django endpoint | Vercel Cron invokes an HTTP route; it does not directly execute the existing Django management command |
| Email | Production SMTP or transactional provider | Verify live delivery, sender domain and inbox placement |

The earlier Railway recommendation in `DEPLOYMENT_ARCHITECTURE_DECISION.md` is superseded by this owner decision. Do not create Railway deployment resources or files unless the owner later changes direction.

## 2. Vercel compatibility and constraints

Vercel's current Python runtime documentation (last updated 2026-01-30) lists Django as a supported framework and the runtime as Beta. It supports Python 3.12, which matches the project's CI runtime. Current Vercel Django guidance detects `manage.py` and resolves the Django WSGI/ASGI application from settings; the project has `manage.py` and `WSGI_APPLICATION = 'config.wsgi.application'`.

Important constraints:
- Vercel Functions have a read-only filesystem except for temporary `/tmp` scratch storage (up to 500 MB). This is not durable upload storage.
- Vercel Functions have a maximum uncompressed bundle size of 500 MB. Keep tests, fixtures and test data out of the deployed Python function bundle.
- Production static assets must be collected and served through the configured Vercel/Django static-file integration. Verify CSS, JavaScript, fonts and images on a real preview deployment rather than assuming local WhiteNoise behaviour is identical.
- The application should not run schema migrations automatically on every serverless invocation. Run migrations as a controlled deployment operation against the direct database connection.
- Keep application requests short and stateless. Use the shared PostgreSQL database for sessions and authentication throttling unless a tested shared cache service is introduced.

Official references:
- [Vercel Python runtime and Django support](https://vercel.com/docs/functions/runtimes/python)
- [Vercel filesystem and function runtime limits](https://vercel.com/docs/functions/runtimes)
- [Vercel function limits](https://vercel.com/docs/functions/limitations)

## 3. PostgreSQL connection configuration

Current code observations:
- `requirements.txt` already includes `psycopg[binary]`.
- `config/settings.py` supports `DB_ENGINE=postgresql`.
- The current settings construct a PostgreSQL connection from separate `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` and `DB_PORT` variables. They do not currently parse Prisma's `DATABASE_URL` / `DIRECT_URL` connection strings.
- Production currently requires the shared database cache (`CACHE_BACKEND=database`) and uses a cache table named `django_cache`.

If Prisma Postgres is the selected managed service, it supplies:
- **Pooled connection string:** use for Vercel serverless application traffic.
- **Direct connection string:** use for one-off migrations, database administration, `pg_dump` and `pg_restore`.

Both Prisma Postgres TCP connection strings require TLS (`sslmode=require`). Implement explicit URL parsing in Django settings (or use a maintained database-URL parser) and validate that the username, password, host, database and SSL requirements are applied correctly. Do not place a connection string in source control or chat.

The application setting should use the pooled URL. Controlled migration and backup commands should use the direct URL. Do not run long-running backup/migration commands through the pooled endpoint. For transaction-mode PgBouncer pools, set Django's `DISABLE_SERVER_SIDE_CURSORS=True` and Psycopg's `prepare_threshold=None` unless the provider explicitly documents compatible session/prepared-statement support. AjoCircle now enables these settings with `DB_TRANSACTION_POOLING=True` (defaults to true in production); local direct-connection work defaults to false.

Official references:
- [Prisma Postgres connection strings](https://www.prisma.io/docs/postgres/database/connecting-to-your-database)
- [Prisma Postgres connection pooling](https://www.prisma.io/postgres/connection-pooling)

## 4. MySQL to PostgreSQL data migration

A MySQL `mysqldump` is a valuable backup artifact, but it is not a PostgreSQL restore file. MySQL SQL syntax, schema definitions, indexes, collations, auto-increment behaviour and some data types differ from PostgreSQL.

Use a controlled data migration:
1. **Inventory and rehearse.** Confirm the current DB engine/version, database size, all Django apps/models, user counts, file fields and current media directories. Create a staging copy; do not experiment on the only live database.
2. **Back up both kinds of data.** Take a consistent MySQL database backup and a separate copy of the public media and `PRIVATE_MEDIA_ROOT` directories. Keep the backup outside the repository with access restrictions.
3. **Prepare PostgreSQL.** Create the managed PostgreSQL database and configure a direct connection for migration work. Apply the project's Django migrations to an empty PostgreSQL database to create the target schema.
4. **Export application data portably.** Use Django fixtures (`dumpdata`) or a purpose-built, restartable ETL command against the MySQL source. Preserve primary keys and relationships where they are part of application history. Exclude/rebuild framework-owned records such as migration history and sessions; carefully handle content types and permissions. Do not manually edit financial values.
5. **Load into the Django-managed schema.** Import through Django's serializer/ORM or the tested ETL process into PostgreSQL. Reset database sequences after loading.
6. **Migrate uploaded files.** Upload every referenced profile image, contribution receipt and payout receipt to the selected Cloudinary delivery type. Maintain a source-path-to-Cloudinary-asset mapping. Update each file field to the correct Cloudinary public ID/asset key only after a successful upload and verification.
7. **Validate before cutover.** Compare row counts by model, user and group relationships, cycle/round order, contribution amounts and statuses, payout recipients and states, historical records, notifications and support tickets. Check for orphaned foreign keys, duplicate identifiers and missing files. Recalculate representative financial reports and compare them with the source database.
8. **Final freeze and cutover.** Put the old application into maintenance/read-only mode, stop reminder execution and all writes, take a final consistent export, apply the final data/file delta, verify counts and hashes, then point Vercel at PostgreSQL.
9. **Keep rollback possible.** Retain the original database and file backup read-only until the new service passes staging and live smoke tests. Do not allow both databases to accept independent writes after cutover.

Use a disposable staging database first and rehearse the complete process, including a restore. A successful empty-database PostgreSQL CI run is not proof that existing MySQL data has migrated correctly.

## 5. Cloudinary file-storage design

Cloudinary is selected for uploads, but all asset types must not share the same public access policy.

### Profile pictures

Profile pictures can use the normal `upload` delivery type if the product intentionally treats those images as public profile media. Use server-side uploads or a signed browser-upload flow. The API secret must remain in Vercel environment variables and must never be sent to the browser.

### Contribution and payout evidence

Payment receipts can contain names, account details, transaction references and other sensitive information. They must not use Cloudinary's default public `upload` delivery type.

Use Cloudinary's **authenticated** delivery type for contribution and payout evidence:
- Upload through the backend Cloudinary SDK with `type=authenticated`; never accept an unsigned public upload preset for financial evidence.
- Use an appropriate `resource_type` for each permitted file (the current application validates image files and PDFs); verify PDF behaviour and delivery in a staging Cloudinary environment.
- Store the Cloudinary public ID, resource type and delivery type, not a permanent public URL.
- Preserve the current Django authorization checks: contribution evidence is only for the group owner or submitting member; payout evidence is only for the group owner or payout recipient.
- Generate a signed, short-lived retrieval URL only after the request has passed the existing owner/member/recipient authorization check. Prefer proxying the bytes through the authorised Django evidence view if it can be done within Vercel's request-duration and memory limits, rather than placing signed asset URLs in ordinary pages.
- Do not enable public delivery domains or public transformations for authenticated evidence. Keep delivery signatures server-generated.
- Preserve safe content types, `Content-Disposition`, `X-Content-Type-Options: nosniff`, private/no-store cache headers and the current evidence-validation limits.
- Test wrong-user denials, expired/invalid signatures, image/PDF rendering and downloads, missing/deleted objects, replacement, upload failures and access after redeploy.

Cloudinary notes that signed delivery URLs are bearer links: someone who obtains a valid URL may use it while it remains valid. A signed URL alone is not a substitute for the application's authorization check. Its `authenticated` delivery type protects originals and derived assets; `private` protects the original but may leave derived versions public unless strict transformations are configured.

A custom Django storage adapter or explicit evidence-file service is required. The current `PrivateEvidenceStorage` inherits local `FileSystemStorage` and stores files under `PRIVATE_MEDIA_ROOT`; simply changing the environment variable or adding Cloudinary to `INSTALLED_APPS` does not migrate these files or make storage serverless-safe.

Official references:
- [Cloudinary Python/Django upload guidance](https://cloudinary.com/documentation/django_image_and_video_upload)
- [Cloudinary upload parameters and private/authenticated delivery](https://cloudinary.com/documentation/upload_parameters)
- [Cloudinary media access control](https://cloudinary.com/documentation/control_access_to_media)
- [Cloudinary PDF handling](https://cloudinary.com/documentation/ts_how_to_upload_manage_and_deliver_pdf_files)

## 6. Static files and Vercel configuration

The current application uses Django `collectstatic` with WhiteNoise compressed manifest storage outside tests. The Vercel deployment must:
- Declare Python 3.12 explicitly.
- Install only production dependencies.
- Run `python manage.py collectstatic --noinput` as part of the configured build process where supported.
- Ensure every static reference resolves against the generated manifest.
- Exclude tests, fixtures, local media, private evidence and local database dumps from the deployed function bundle.
- Use HTTPS, trusted proxy configuration, explicit `ALLOWED_HOSTS`, correct `CSRF_TRUSTED_ORIGINS` and the production `SITE_URL`.
- Keep `DEBUG=False` and never commit secrets.

The exact `vercel.json`, Django entrypoint and build configuration should be created only after a preview deployment confirms Vercel's current Django detection behaviour for this repository. Do not assume a generic Next.js `vercel.json` is appropriate.

## 7. Daily contribution reminders on Vercel

The existing command is:

```text
python manage.py send_contribution_reminders
```

Vercel Cron calls an HTTP GET path; it does not directly execute this Django management command. Add a narrow Django endpoint that:
- Rejects requests unless `Authorization: Bearer <CRON_SECRET>` matches using constant-time comparison.
- Accepts only GET for the scheduled trigger.
- Executes the existing reminder service/command once per invocation.
- Returns a useful success/failure status and structured log output.
- Preserves the reminder command's duplicate protection and repeat-safe behaviour.
- Cannot be triggered by unauthenticated visitors.

The target schedule is 20:00 Africa/Lagos, which is 19:00 UTC. Vercel Cron entries execute only on Production deployments; manually test the authenticated route from Preview and verify the scheduled execution only after Production is deployed. On the Hobby plan, scheduled jobs have hour-level precision, so execution may occur any time within the configured hour:

```json
{
  "crons": [
    {
      "path": "/api/cron/contribution-reminders",
      "schedule": "0 19 * * *"
    }
  ]
}
```

Vercel Cron schedules are UTC and invoke the production deployment. Verify actual execution, logs, retry behaviour and duplicate prevention in staging. Do not expose `CRON_SECRET`.

Official references:
- [Vercel Cron Jobs](https://vercel.com/docs/cron-jobs)
- [Vercel Cron configuration](https://vercel.com/docs/project-configuration/vercel-ts)

## 8. Required Vercel environment configuration

Create these values in Vercel project settings, not in source control. Exact names will be aligned with the final settings implementation.

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `production` |
| `DEBUG` | `False` |
| `SECRET_KEY` | Strong production-only Django secret |
| `ALLOWED_HOSTS` | Vercel deployment hostname and final custom domain |
| `CSRF_TRUSTED_ORIGINS` | HTTPS origins used by the actual deployment |
| `SITE_URL` | Canonical HTTPS site URL |
| `DATABASE_URL` | Pooled PostgreSQL URL for application traffic |
| `DIRECT_URL` | Direct PostgreSQL URL for migration/backup operations |
| `CLOUDINARY_CLOUD_NAME` | Cloudinary environment name |
| `CLOUDINARY_API_KEY` | Cloudinary API key |
| `CLOUDINARY_API_SECRET` | Server-side Cloudinary secret |
| `EMAIL_BACKEND` / SMTP variables | Real email provider and authenticated sender |
| `CRON_SECRET` | Secret for the scheduled reminder endpoint |

The current settings do not yet consume all of these variables. Add explicit configuration and fail-fast validation before deploying. Do not paste real secret values into chat, documentation or Git.

## 9. Staging, verification and release sequence

1. Add and test PostgreSQL URL parsing; keep the MariaDB CI job and PostgreSQL CI job.
2. Rehearse MySQL data export and PostgreSQL fixture/ETL import on a disposable staging copy.
3. Implement Cloudinary public profile-photo storage and authenticated private evidence storage as separate tested paths.
4. Migrate a copy of existing profile images and financial evidence; validate every object and database reference.
5. Add Vercel WSGI/static configuration and the protected reminder endpoint.
6. Deploy a preview environment and run Django production checks, login/session/CSRF, registration verification, password reset, uploads, downloads, report generation and owner/member/recipient workflows.
7. Confirm the Vercel Cron run at 19:00 UTC and confirm it is repeat-safe.
8. Test SMTP with real inboxes and SPF/DKIM/DMARC.
9. Take a PostgreSQL backup and a separate Cloudinary asset manifest/backup. Restore into a clean staging environment and verify record-to-file consistency.
10. Confirm logs, alerts, storage usage, database connection behaviour, rollback and incident ownership.
11. Only then approve the production cutover.

## 10. Current status and what is not yet done

Completed:
- The owner selected Vercel, PostgreSQL and Cloudinary as the deployment direction.
- Existing PostgreSQL support is exercised by CI on PostgreSQL 16.
- Existing MariaDB CI remains green.
- The local database and functional workflows have been tested independently from deployment.

Still open:
- No `vercel.json`, Vercel entrypoint/build config or production deployment has been created.
- Django does not yet parse Prisma pooled/direct `DATABASE_URL` values.
- No production PostgreSQL database has been connected or populated.
- No MySQL-to-PostgreSQL data migration has been rehearsed.
- Cloudinary is installed but not yet configured as the upload storage; there is no private evidence storage adapter.
- Existing local/private files have not been migrated.
- No Vercel Cron endpoint or schedule exists.
- No live SMTP, backup/restore or staging cutover has been verified.

**Release decision: not approved for production yet.** The remaining work is now a bounded deployment implementation and migration project, not another broad feature-development cycle. Keep the current tested product behaviour and financial rules unchanged during this work.


## Reference implementation review — CineFlow (2026-12-06)

The owner asked for a review of [aalphablackk/Cineflow](https://github.com/aalphablackk/Cineflow) to learn from the Vercel deployment. The detailed source comparison is recorded in `docs/CINEFLOW_VERCEL_DEPLOYMENT_REVIEW.md`.

The important pattern is that CineFlow's repository has no committed `vercel.json` or `api/index.py`. Vercel's current Django detection locates root `manage.py`, reads `WSGI_APPLICATION`/ `ASGI_APPLICATION`, and runs `collectstatic` when `STATIC_ROOT` is configured. AjoCircle already has root `manage.py`, `config.wsgi.application`, `STATIC_ROOT` and a root `requirements.txt`. Start with Vercel's built-in Django detection and do not add custom web routing unless a preview deployment demonstrates a need. A `vercel.json` is still needed to register the Ajo contribution reminder Cron schedule.

CineFlow's database settings use `dj_database_url.parse(DATABASE_URL, conn_max_age=600, ssl_require=True)`; its requirements include `dj-database-url` and psycopg. AjoCircle should adopt URL parsing and SSL but **must not blindly copy `conn_max_age=600`**. Use the selected provider's pooled URL for Vercel traffic and direct URL for migrations/backups, then validate connection counts and concurrency under Vercel/Fluid Compute.

CineFlow configures Cloudinary through `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` and a custom storage class used for profile images and movie posters. The storage uploads `resource_type="image"` with no explicit delivery `type`, so assets use Cloudinary's default public `upload` delivery. That is not safe for AjoCircle payment evidence.

AjoCircle must have separate storage policies:
- Public profile pictures: Cloudinary `upload` delivery can be acceptable.
- Contribution and payout evidence: authenticated Cloudinary delivery, never the public `upload` default. Preserve owner/submitter/recipient authorization in Django and implement protected retrieval for PDF/JPG/PNG evidence. The CineFlow storage class is not a drop-in replacement because it is image-oriented, returns public URLs and does not implement remote read/open behaviour.

CineFlow uses `STATIC_ROOT` with Django's normal `StaticFilesStorage` and no WhiteNoise in its inspected settings. AjoCircle currently uses WhiteNoise compressed manifest storage. Retain that until a Vercel Preview confirms whether it needs alteration; test all collected CSS/JS/fonts/images.

The reference repo's deployment commits are:
- [`b5c14ed`](https://github.com/aalphablackk/Cineflow/commit/b5c14eda0c9a3d7d9717028052f0d179951e5c30) — production settings.
- [`c09fdeb`](https://github.com/aalphablackk/Cineflow/commit/c09fdeb552f1b1b1e47aace863cc4de3a893ac04) — static files.
- [`b594522`](https://github.com/aalphablackk/Cineflow/commit/b59452287cb91c13808ab01e1f7b1619746e63a3) — Cloudinary storage.
- [`0c7b8c0`](https://github.com/aalphablackk/Cineflow/commit/0c7b8c07ede1be1429882f71317c04841e1c818a) — profile image support.

The reference repository contains no Vercel Cron configuration. Implement AjoCircle reminders separately through a protected HTTP endpoint plus `vercel.json`. The repository also cannot show the private Vercel dashboard variables or exact database provider, so do not assume those values.
undefined

## Backup artifact safety — 2026-12-06

Added repository ignore rules for `deployment-backups/`, SQL dumps and database backup extensions, plus a root `.vercelignore` that excludes local media, private evidence directories, static build output and backup artifacts. Database dumps and fixture exports must remain local/off-repository and must not be bundled with Vercel functions.
