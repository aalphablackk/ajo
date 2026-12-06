# AjoCircle Deployment Architecture Evaluation

- Review date: 2026-12-06
- Repository: `aalphablackk/ajo`
- Authorized working branch: `feature/functional-audit-ui-ux-polish`
- Status: **Proposed architecture — not yet approved or provisioned**
- Purpose: choose a deployment shape that preserves the existing Django application, financial evidence privacy, scheduled reminders and operational recoverability.

## Executive recommendation

For the current Django application, the recommended first production architecture is:

| Layer | Proposed service | Reason |
|---|---|---|
| Django web application | Railway persistent web service, Singapore region | Runs the existing Django WSGI application as a normal long-running Gunicorn service |
| Scheduled reminders | Railway Cron service using the existing Django management command | Can execute the command directly, rather than requiring a new publicly reachable HTTP trigger |
| Database | Prisma Postgres, Singapore region | Managed PostgreSQL compatible with Django's PostgreSQL backend and ORM |
| Contribution and payout evidence | Cloudflare R2, private bucket | Durable object storage with an S3-compatible API; avoids relying on an application container's local disk |
| Profile pictures | Cloudinary is an optional candidate, after explicit storage configuration | Profile images are distinct from confidential financial evidence |
| Email | A real SMTP or transactional email provider | Must be tested with real inboxes and authenticated sender-domain DNS |
| Static assets | Django collectstatic + WhiteNoise | Retains the application's current static-file pipeline |

This is a recommendation, not an instruction to purchase or provision these services. No provider account, database, bucket, domain, production secret or live deployment was created during this review.

## What the repository currently does

Source inspection on the authorized feature branch found:

- A conventional Django application with WSGI configuration and Gunicorn already listed in `requirements.txt`.
- A PostgreSQL Django database backend and psycopg driver are present, but the settings currently read separate `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` and `DB_PORT` values. A Prisma connection URL is not parsed by the current settings.
- The production cache is Django's database cache named `django_cache`; the deployed database must have this cache table created.
- Contribution and payout evidence use `PrivateEvidenceStorage`, currently a local `FileSystemStorage` rooted at `PRIVATE_MEDIA_ROOT`. Its `url()` method deliberately raises an error so evidence cannot acquire a public media URL.
- The two evidence download views check the group owner or authorised submitter/recipient before calling `FieldFile.open("rb")` and returning a `FileResponse`. A replacement storage backend must preserve these authorization checks and private-by-default behaviour.
- Profile pictures use a normal Django `ImageField` and the default storage backend, which is still `FileSystemStorage`.
- The `cloudinary` package and Django app are installed, but the current settings do not configure Cloudinary as the default storage backend. Package installation is not evidence that image uploads are being stored there.
- The existing reminder command is `python manage.py send_contribution_reminders`. The target operational schedule is daily at 20:00 Africa/Lagos.

## Why Railway is the leading application-host recommendation

Railway supports always-running services and separate scheduled jobs. Its Cron service executes the configured start command, expects the task to finish and exit, and evaluates schedules in UTC. Railway also lists Singapore as an available deployment region.

For this project, a web service can run the current Django WSGI application under Gunicorn, while a second service can run:

```bash
python manage.py send_contribution_reminders
```

20:00 in Africa/Lagos (UTC+1) corresponds to 19:00 UTC, so the proposed Railway schedule is:

```cron
0 19 * * *
```

The command must complete and exit cleanly. Its logs and exit status must be monitored. The existing reminder idempotency and duplicate-prevention tests should remain in place.

Official documentation:
- [Railway services](https://docs.railway.com/services)
- [Railway Cron Jobs](https://docs.railway.com/cron-jobs)
- [Railway deployment regions](https://docs.railway.com/deployments/regions)

## Database recommendation: Prisma Postgres in Singapore

Prisma Postgres is ordinary managed PostgreSQL and can be used with Django's PostgreSQL backend; Prisma ORM is not required. Prisma documents pooled connection strings for application traffic and direct connection strings for migrations/admin tools. Its region cannot be changed after database creation, and Prisma recommends running the application in or near the database region.

Proposed configuration:
- Provision Prisma Postgres in Singapore.
- Run the Railway web and Cron services in Railway's Singapore region.
- Use the pooled connection string for application traffic if supported by the Django/psycopg configuration and tested under the project's transaction patterns.
- Use the direct connection string for migrations, administrative operations and `pg_dump`/`pg_restore`.
- Require TLS (for example `sslmode=require`) and keep both URLs in provider secrets, not source control.
- Adapt the current Django settings deliberately; do not assume `DATABASE_URL` works today.
- Run the migration-drift check, complete Django suite, lifecycle integration tests and critical transaction/concurrency tests against the actual PostgreSQL service before switching production traffic.

Prisma documents daily snapshots on paid plans, only on days with database activity, with retention depending on plan. These snapshots are useful but do not replace an independently controlled backup and restore procedure. Evidence files stored in R2 require their own backup/retention plan.

Official documentation:
- [Prisma Postgres overview](https://www.prisma.io/docs/postgres)
- [Connecting to Prisma Postgres](https://www.prisma.io/docs/postgres/database/connecting-to-your-database)
- [Prisma Postgres regions](https://www.prisma.io/docs/postgres/faq)
- [Prisma Postgres backups](https://www.prisma.io/docs/postgres/database/backups)

## Private evidence storage: Cloudflare R2

The current evidence storage design is intentionally private. Do not change contribution/payout evidence to a publicly accessible Cloudinary upload preset, public R2 bucket, ordinary media URL or static asset path.

R2 provides an S3-compatible API. Buckets are private by default unless public access is explicitly enabled. R2 supports presigned URLs, but these URLs are bearer tokens: anyone who obtains one can access the specified object until it expires.

Preferred implementation direction:
1. Keep contribution and payout evidence in a dedicated private R2 bucket; do not enable public bucket access, `r2.dev` public access or a public custom domain.
2. Scope the R2 API token to read/write access for this bucket only.
3. Implement a dedicated Django storage backend for `PrivateEvidenceStorage` using an S3-compatible client (for example, `django-storages` with its S3 backend, or a carefully tested custom backend).
4. Preserve the current rule that ordinary `FieldFile.url` calls do not return a public evidence URL.
5. Preserve the existing owner/submitter/recipient checks in the evidence views. Prefer having Django open and stream the private object after authorization, retaining the current `FileResponse` behaviour. If performance requires a short-lived presigned download redirect, generate it only after the same authorization check, use a very short expiry and treat it as a sensitive bearer credential.
6. Test upload, inline view, download, wrong-user denial, missing-object handling, file replacement/deletion, large-file streaming and persistence across redeploys.
7. Define a backup/retention process for R2 objects and test recovery of both the database rows and matching object keys.

Official documentation:
- [Cloudflare R2 S3 compatibility](https://developers.cloudflare.com/r2/get-started/s3/)
- [R2 presigned URLs and security considerations](https://developers.cloudflare.com/r2/api/s3/presigned-urls/)
- [R2 public bucket behaviour](https://developers.cloudflare.com/r2/buckets/public-buckets/)

## Profile pictures and Cloudinary

Cloudinary may be used for profile pictures after its credentials, upload configuration and Django storage integration have been deliberately configured and tested. Keep profile pictures separate from evidence files. The current code does not yet prove that profile pictures are sent to Cloudinary.

Before enabling it, verify upload limits, transformation policy, deletion on account/profile changes, broken-image fallback, and whether the resulting asset URLs are intended to be public. Do not move financial evidence to Cloudinary as part of a convenience-only integration.

## Vercel assessment

Vercel can run Django using its Python Functions runtime, but its official Python runtime documentation still labels the runtime Beta (last updated 2026-01-30). Python Functions are serverless; the filesystem is not a persistent application data store, and only temporary writable storage is available. Vercel Cron invokes a function over HTTP rather than directly running an arbitrary Django management command.

Vercel remains technically possible if all uploads are moved to durable external object storage and the reminder command is exposed through a carefully authenticated, idempotent scheduled endpoint (or another job runner is used). That introduces more deployment-specific work than Railway's direct management-command Cron service for the current project.

This recommendation is about operational simplicity for the existing Django architecture, not a claim that Vercel cannot host Django.

Official documentation:
- [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python)
- [Vercel function runtimes and file-system support](https://vercel.com/docs/functions/runtimes)
- [Vercel function limits](https://vercel.com/docs/functions/limitations)

## Implementation sequence after platform approval

1. Confirm the application host, database provider/region, private object store, primary domain and email provider.
2. Add PostgreSQL connection configuration that handles pooled application and direct migration URLs safely; add a PostgreSQL CI/test service and prove compatibility.
3. Implement and test the private R2 evidence backend while preserving existing authorization and response semantics; add safe migration/copy tooling for already-uploaded evidence before any production cutover.
4. Configure Cloudinary for profile pictures only if approved; otherwise use a durable private/default storage approach for avatars.
5. Configure production secrets, trusted hosts, HTTPS/proxy handling, shared database cache and static build/start commands.
6. Configure the daily reminder Cron service at 19:00 UTC and test command completion, logs, retry/re-run behaviour and idempotency.
7. Deploy to staging; test live email, owner/member/recipient access, evidence privacy, database transactions and reminder scheduling.
8. Configure encrypted database and object-storage backups; restore to a clean staging environment and verify database-to-evidence object consistency.
9. Add monitoring, alert ownership, incident response and rollback steps.
10. Only after evidence is recorded for every release gate, approve production.

## Decisions still required from the product owner

- Confirm whether to use the recommended Railway + Prisma Postgres (Singapore) + Cloudflare R2 architecture, or retain Vercel and accept its serverless-specific design.
- Confirm the production domain and whether Cloudinary should be used for profile pictures.
- Select the live email provider/sender domain.
- Approve the paid service budgets and backup retention appropriate for financial records.

Until those are confirmed, do not add a provider-specific deployment configuration, migrate storage, expose secrets, provision a production database or deploy. Continue all repository changes only on `feature/functional-audit-ui-ux-polish`.


## PostgreSQL compatibility verification — CI implementation

The existing CI workflow previously exercised only MariaDB. A separate PostgreSQL 16 job has now been added to the same workflow so the application's existing PostgreSQL settings path is continuously tested without changing the production database or selecting a hosting provider.

The PostgreSQL job:
- Starts an ephemeral PostgreSQL 16 service for the GitHub Actions run.
- Sets `DB_ENGINE=postgresql` and the corresponding `DB_*` settings.
- Installs the same pinned/ranged project requirements and verifies dependency consistency.
- Runs Django system checks and migration drift checks.
- Runs the complete Django test suite, including lock/concurrency tests on backends advertising `has_select_for_update`.
- Builds static assets with `collectstatic`.

The concurrency test module's docstring and class name were updated to reflect that the locking scenarios are relational-backend tests, not MariaDB-exclusive tests. The module path is retained so existing commands and documentation remain stable.

**Status: CI implementation committed; PostgreSQL execution result pending.** A successful PostgreSQL job is required before claiming database compatibility. Even after the job passes, test against the actual chosen Prisma Postgres service before production cutover, including its pooled/direct connection behaviour, TLS, migrations, critical transactions and restore procedures.


## Owner-selected deployment direction — Vercel + PostgreSQL + Cloudinary (2026-12-06)

The product owner has now selected **Vercel for the Django application, managed PostgreSQL for the database, and Cloudinary for uploaded files**. This supersedes the earlier Railway + Prisma Postgres + R2 recommendation. Prisma Postgres remains the previously discussed PostgreSQL candidate, but the actual provider/connection credentials and region will be supplied by the owner.

Added `docs/VERCEL_POSTGRES_CLOUDINARY_DEPLOYMENT_PLAN.md` with the current Vercel/Python runtime constraints, connection-string requirements, MySQL-to-PostgreSQL migration sequence, Cloudinary access policy, Vercel Cron adaptation, environment variables, staging, backup and rollback plan.

Critical qualification: Cloudinary must not mean every asset is public. Profile images may use public delivery if that is the intended product behaviour. Contribution and payout evidence contain sensitive financial information and must use Cloudinary's **authenticated** delivery type, server-side signed access and the existing Django owner/submitter/recipient authorization checks. Do not use unsigned public upload presets for financial evidence. Cloudinary notes that a signed URL remains usable by anyone who obtains it while it is valid; prefer proxying access through the authorised Django view and keep any temporary signed URL short-lived.

The current project is not yet ready for a Vercel deployment:
- Vercel's Python runtime is documented as Beta and uses a read-only filesystem apart from temporary `/tmp`; current `PrivateEvidenceStorage` still uses local FileSystemStorage.
- PostgreSQL support is present and tested in CI, but the current settings use separate `DB_*` values and do not parse pooled/direct Prisma `DATABASE_URL` values.
- Existing MySQL data and local/private files have not been migrated.
- Cloudinary is installed but not configured as a Django storage backend.
- The reminder command exists, but Vercel Cron needs an authenticated HTTP endpoint that invokes it.
- No Vercel deployment configuration, preview deployment, database import, real SMTP test or Cloudinary upload/download acceptance has been completed.

The owner's migration idea is valid at the data-movement level but a MySQL `mysqldump` must not be restored directly into PostgreSQL. Use the dump as a consistent source backup, create the target schema using Django migrations, then use a rehearsed portable Django fixture or purpose-built ETL to move application rows. Migrate every referenced uploaded file separately and preserve row-to-file references. Freeze writes during final cutover and validate counts, relationships and financial totals before switching users.

The previous green local run (658 tests) and CI run #90 (658 PostgreSQL + 658 MariaDB) remain the current regression evidence. Production is not yet approved; see the deployment plan for the staged implementation sequence.


## CineFlow source review — deployment pattern and AjoCircle adaptations (2026-12-06)

The owner supplied [CineFlow](https://github.com/aalphablackk/Cineflow) as a working reference. Its main branch was inspected, including `setup/settings.py`, `setup/wsgi.py`, `setup/storage.py`, all model modules, `requirements.txt`, deployment-related commit history and root file tree. Full findings are in `docs/CINEFLOW_VERCEL_DEPLOYMENT_REVIEW.md`.

### Reusable Vercel pattern

CineFlow has root `manage.py`, root `requirements.txt`, `WSGI_APPLICATION = "setup.wsgi.application"` and a WSGI module exporting `application`. The repository has no `vercel.json`, `api/index.py`, `.vercelignore` or custom build script. Current Vercel Django guidance confirms that it locates `manage.py`, resolves `WSGI_APPLICATION` or `ASGI_APPLICATION`, and runs `collectstatic` when `STATIC_ROOT` is configured.

AjoCircle already matches this layout with root `manage.py`, `config.wsgi.application`, `STATIC_ROOT` and root `requirements.txt`. Start with Vercel's automatic Django detection. Do not add a custom `api/index.py` or generic framework configuration without a concrete Preview failure. A `vercel.json` is still needed for the scheduled reminder path.

### PostgreSQL settings lesson

CineFlow uses `dj_database_url.parse(config("DATABASE_URL"), conn_max_age=600, ssl_require=True)`, with `dj-database-url` and psycopg in its requirements. AjoCircle already has psycopg and PostgreSQL backend support but currently uses individual `DB_*` values and does not parse a database URL.

Add `dj-database-url` or equivalent URL parsing and require TLS. Use a pooled connection string for Vercel request traffic and a direct string for migrations/backup operations. Do not copy the reference's `conn_max_age=600` blindly: test the actual managed PostgreSQL provider's pooler, Vercel instance reuse, function concurrency and connection budget.

### Cloudinary distinction

CineFlow configures Cloudinary with `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` and `CLOUDINARY_API_SECRET`, then uses its custom `CloudinaryMediaStorage` as the default storage and explicitly on profile pictures. It uploads `resource_type="image"` and does not set an authenticated delivery type, so its files are public images. CineFlow has no private financial-evidence field in that storage layer.

AjoCircle has three relevant upload fields: a profile `ImageField`, a contribution evidence `FileField` and a payout evidence `FileField`. The default storage can be made Cloudinary for public profile images, but the financial evidence fields must use a distinct authenticated Cloudinary storage/service. Keep the existing owner/submitter/recipient authorization before generating a short-lived signed retrieval link or proxying the file. The existing evidence views call `FieldFile.open("rb")`, so the new backend must implement read semantics or the views must deliberately switch to authorized signed delivery. Do not reuse CineFlow's image-only public storage class for receipts.

Cloudinary supports PDFs as image resources in its standard PDF flow, but PDF delivery/security settings require explicit verification in the chosen account. Test both original PDF download and inline rendering on a Preview deployment.

### Static-file lesson

CineFlow uses `STATIC_ROOT`, `STATICFILES_DIRS` and standard `StaticFilesStorage`; its settings do not use WhiteNoise. Vercel's current Django guidance says it runs `collectstatic` and serves standard static output from its CDN. AjoCircle currently uses WhiteNoise compressed manifest storage. Keep that for now, then test a Vercel Preview and only simplify if needed. Check CSS, JavaScript, fonts, logos and manifest references.

### What the source cannot reveal

The public CineFlow repository does not include its Vercel dashboard configuration or secret values. It has no committed Vercel configuration file, so exact project root, linked Git branch, environment values, region and deployment log settings cannot be reconstructed from source. The README lists a Vercel demo URL, but the deployment itself was not independently accessible through the browser retrieval used in this review.

The CineFlow repo also has no Vercel Cron configuration, so it does not solve AjoCircle's scheduled reminder requirement. Keep the protected reminder route and Cron entry in AjoCircle's own plan.
