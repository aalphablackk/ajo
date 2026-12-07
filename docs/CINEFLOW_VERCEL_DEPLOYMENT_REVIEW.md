# CineFlow Vercel Deployment Reference Review

- Review date: 2026-12-06
- Reference repository: [aalphablackk/Cineflow](https://github.com/aalphablackk/Cineflow)
- Reference branch inspected: `main`
- Reference project: [live URL listed in its README](https://cineflow-chi.vercel.app/)
- AjoCircle branch for all follow-up work: `feature/functional-audit-ui-ux-polish`
- Scope: inspect the actual code and commit history to identify the settings-driven deployment pattern that can be adapted safely to AjoCircle.

## Executive finding

CineFlow's checked-in source uses a very conventional Django-on-Vercel layout. It does **not** contain a committed `vercel.json`, an `api/index.py` shim, a `.vercelignore`, or a custom Vercel build script. Its root contains `manage.py`, `requirements.txt`, and the Django project package. The project sets `WSGI_APPLICATION = "setup.wsgi.application"`, defines `STATIC_ROOT`, and stores uploaded images in Cloudinary through a custom Django storage class.

The most likely explanation is that the Vercel project uses framework detection and project settings/environment variables rather than custom routing files. The source repository does not expose the Vercel dashboard, Git integration configuration, selected build region, environment-variable values, database provider or deployment logs. Therefore the exact Vercel dashboard configuration cannot be proven from Git alone, and this review does not claim to have inspected those private project settings or independently verified the live deployment.

Current Vercel documentation now explicitly describes Django detection from root `manage.py`, resolution of `WSGI_APPLICATION` or `ASGI_APPLICATION`, and automatic `collectstatic` when `STATIC_ROOT` is set. It also states that standard collected static files can be served from Vercel's CDN. AjoCircle already has the equivalent root Django entry points.

## Deployment-related commit history

The key settings/storage work was delivered in these commits:

| Date | Commit | Purpose |
|---|---|---|
| 2026-09-08 | [`b5c14ed`](https://github.com/aalphablackk/Cineflow/commit/b5c14eda0c9a3d7d9717028052f0d179951e5c30) | Configure production settings: environment-controlled `DEBUG`, Vercel host allow-list and CSRF trusted origin |
| 2026-09-08 | [`c09fdeb`](https://github.com/aalphablackk/Cineflow/commit/c09fdeb552f1b1b1e47aace863cc4de3a893ac04) | Configure `STATIC_URL`, `STATIC_ROOT`, `STATICFILES_DIRS` and ignore collected static output |
| 2026-09-09 | [`b594522`](https://github.com/aalphablackk/Cineflow/commit/b59452287cb91c13808ab01e1f7b1619746e63a3) | Add Cloudinary credentials/configuration, global default Cloudinary storage and custom backend |
| 2026-09-18 | [`0c7b8c0`](https://github.com/aalphablackk/Cineflow/commit/0c7b8c07ede1be1429882f71317c04841e1c818a) | Add explicit Cloudinary storage for user profile images |

The deployment-themed commit [`15f2dad`](https://github.com/aalphablackk/Cineflow/commit/15f2dadad9ad5fd4cad50d973a51bf81a01c7f5f) on 2026-09-08 is a broad application/data-workflow commit. The concrete Vercel production settings, static settings and Cloudinary work are in the later commits above.

## 1. Django entrypoint and Vercel framework detection

CineFlow has:

- Root `manage.py` which sets `DJANGO_SETTINGS_MODULE=setup.settings`.
- `setup/wsgi.py` which exports `application = get_wsgi_application()`.
- `WSGI_APPLICATION = "setup.wsgi.application"` in `setup/settings.py`.
- Root `requirements.txt` with Django and its Python dependencies.

There is no source-level custom Vercel entrypoint or routing configuration. Vercel's current Django guidance says it locates `manage.py`, detects the project settings module and resolves the WSGI/ASGI application from the configured Django setting. Therefore AjoCircle should first use the same standard-layout approach; we do not need to invent `api/index.py` or copy a generic Next.js route configuration.

AjoCircle already has the matching structure:
- `manage.py` sets `DJANGO_SETTINGS_MODULE=config.settings`.
- `config/wsgi.py` exports `application`.
- `config/settings.py` declares `WSGI_APPLICATION = "config.wsgi.application"`.
- Root `requirements.txt` exists.

**Recommendation:** keep the current Django root and WSGI layout. Add an explicit `.python-version` file for Python 3.12 so the deployment uses the same major/minor runtime as CI rather than relying on a platform default. Test Vercel Preview before adding unnecessary routing/build customizations.

## 2. PostgreSQL connection pattern

CineFlow's settings import `dj_database_url` and configure:

```python
DATABASES = {
    "default": dj_database_url.parse(
        config("DATABASE_URL"),
        conn_max_age=600,
        ssl_require=True,
    ),
}
```

Its `requirements.txt` includes `dj-database-url` and both `psycopg` and `psycopg-binary`. The source therefore expects one PostgreSQL URL supplied through the environment, and requires SSL.

This is the part of CineFlow's approach worth adapting. AjoCircle already supports the PostgreSQL Django backend and includes psycopg, but its current settings use individual `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` and `DB_PORT` values. The current AjoCircle requirements do not include `dj-database-url`, so `DATABASE_URL` is not currently consumed.

**Do not copy `conn_max_age=600` without adjustment.** CineFlow's value is observed source code, not proof that it is optimal for Vercel's serverless/Fluid compute lifecycle or the target managed database. Vercel's database guidance recommends connection pooling for relational databases. AjoCircle should use the provider's pooled URL for application traffic, test the connection count/concurrency under Vercel, and use a direct URL for migrations and backups. Decide the Django persistent-connection policy only after testing the actual managed provider.

For Prisma Postgres (if retained as the managed PostgreSQL provider), use:
- Pooled URL: Vercel application runtime.
- Direct URL: one-off migrations, administration and backup/restore.
- TLS: require SSL; do not allow an unencrypted production connection.

## 3. Cloudinary implementation in CineFlow

CineFlow configures the Cloudinary SDK in `setup/settings.py` using three environment variables:

- `CLOUDINARY_CLOUD_NAME`
- `CLOUDINARY_API_KEY`
- `CLOUDINARY_API_SECRET`

It creates a custom storage class in `setup/storage.py`, and sets it as the global default storage in `STORAGES["default"]`. The `Profile.profile_image` model also explicitly uses that storage. Movie posters use a normal `ImageField` and therefore inherit the global default storage.

The custom class:
- Uploads with `resource_type="image"`.
- Uses the incoming `upload_to` directory as the Cloudinary folder.
- Sets `use_filename=True`, `unique_filename=True` and `overwrite=False`.
- Stores Cloudinary's returned `public_id` in the model field.
- Builds a secure public image URL.
- Deletes assets through the Cloudinary uploader and queries remote size metadata.

### Important limitation

The CineFlow storage class does not specify a delivery `type`, so Cloudinary's default public `upload` delivery type applies. Its `url()` method constructs a public URL. That is appropriate for public movie posters and profile pictures, but **not for private financial receipts**.

The backend is deliberately image-oriented (`resource_type="image"`) and is not a drop-in private file storage service. It reports `exists() == False`, returns the input unchanged from `get_available_name()`, and does not implement remote `_open()`/file-read behaviour. Its usage is primarily upload, public URL, remote size and delete. Do not simply copy this class for a Django `FileField` whose view expects `FieldFile.open("rb")`.

Cloudinary distinguishes:
- `upload`: public original and derived versions by default.
- `private`: original protected but derived resources can require additional controls.
- `authenticated`: originals and derived versions protected and accessed through signed delivery.

AjoCircle must explicitly use authenticated delivery for contribution and payout evidence and preserve Django's owner/submitter/recipient authorization checks. Its PDF evidence also needs to be tested: Cloudinary generally treats PDFs as image resources for upload/transform, but PDF delivery may be blocked by default in some Free-account security settings.

## 4. Static files

CineFlow sets:

```python
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    "default": {"BACKEND": "setup.storage.CloudinaryMediaStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
```

It does not configure WhiteNoise in the inspected settings. The Vercel Django guidance says that when `STATIC_ROOT` is configured, the deployment build runs `collectstatic` and Vercel serves standard collected files from its CDN.

AjoCircle already has `STATIC_ROOT` and `STATICFILES_DIRS`, but its current static storage uses WhiteNoise's compressed manifest storage and WhiteNoise middleware. Do not remove that configuration solely because CineFlow does not use it. First deploy a Preview and test every CSS, JavaScript, image and font URL, including manifest-generated names. Only simplify the static backend if the observed Vercel build/runtime proves that is necessary.

## 5. Production environment variables in CineFlow

The source indicates that the Vercel project needs the following values configured outside Git:

| Variable | Purpose in CineFlow |
|---|---|
| `SECRET_KEY` | Required Django secret |
| `DEBUG` | Boolean; defaults to false |
| `DATABASE_URL` | PostgreSQL connection URL |
| `CLOUDINARY_CLOUD_NAME` | Cloudinary environment |
| `CLOUDINARY_API_KEY` | Cloudinary API credential |
| `CLOUDINARY_API_SECRET` | Server-side Cloudinary secret |
| `EMAIL_HOST` | SMTP hostname |
| `EMAIL_PORT` | SMTP port; defaults to 465 |
| `EMAIL_USE_TLS` | SMTP TLS mode |
| `EMAIL_USE_SSL` | SMTP SSL mode; defaults true |
| `EMAIL_HOST_USER` | SMTP sender/login |
| `EMAIL_HOST_PASSWORD` | SMTP credential |
| `DEFAULT_FROM_EMAIL` | Optional sender display address |
| `PAYSTACK_SECRET_KEY` | Paystack secret; defaults to empty |
| `PAYSTACK_PUBLIC_KEY` | Paystack public key; defaults to empty |
| `PAYSTACK_BASE_URL` | Paystack API base URL |

CineFlow's `.gitignore` excludes `.env`, but the repository has no committed `.env.example`. The exact values configured in the Vercel dashboard are not visible from the public repository. Its current `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` are hard-coded in settings; AjoCircle should retain its stricter environment-based host/origin validation instead.

## 6. Scheduled jobs and background tasks

CineFlow's repository contains Django management commands, including `expire_bookings` and a booking-data backfill command. It does not contain a committed `vercel.json` or another Vercel Cron schedule in the inspected `main` tree.

This repository therefore does not provide a reusable Vercel Cron implementation for AjoCircle. Keep the existing AjoCircle reminder command as the business-logic source and add a narrow authenticated HTTP endpoint plus a `vercel.json` cron entry. The endpoint must be idempotent, validate the Vercel cron secret and log completion/failure. The target 20:00 Africa/Lagos schedule is 19:00 UTC.

## 7. Exact lessons to apply to AjoCircle

| Area | CineFlow pattern | AjoCircle action |
|---|---|---|
| Django entrypoint | Root `manage.py` + WSGI setting | Already compatible; keep it |
| Vercel routing | No committed `vercel.json` or `api/index.py` | Do not add a custom entrypoint unless Preview detection requires it |
| Database | `dj_database_url` parses `DATABASE_URL`, SSL required | Add URL parsing; use pooled runtime URL and direct migration URL |
| Connection lifetime | `conn_max_age=600` | Do not blindly copy; benchmark pool/connection limits under Vercel |
| Static files | `STATIC_ROOT`, Vercel collectstatic/CDN, normal static storage | Test existing WhiteNoise manifest configuration on Preview before changing |
| Public media | Custom Cloudinary default storage for images | Use a dedicated public image storage for profile pictures only |
| Private evidence | No equivalent evidence storage in CineFlow | Implement authenticated Cloudinary evidence storage and protected retrieval |
| Environment | Secrets/connection strings loaded by `python-decouple` | Keep secrets in Vercel Environment Variables; make host/origin configuration environment-based |
| Cron | No Vercel Cron config found | Add protected route plus explicit Cron configuration |

## 8. What this review could and could not verify

Verified from source:
- Repository's main branch, relevant settings, WSGI module, root entrypoint, requirements, media models, custom storage and commit history.
- Absence of a committed `vercel.json`, `api/index.py`, `.vercelignore`, `.python-version`, `.env.example` and GitHub Actions workflow in the inspected main tree.
- README lists `https://cineflow-chi.vercel.app/` as the live demo.

Not verified:
- Vercel dashboard framework preset, root directory, connected branch, build overrides, deployment region, project variables, aliases or production logs.
- Exact PostgreSQL vendor/region/connection URL settings.
- Exact Cloudinary account delivery/security settings.
- Whether the listed live demo is currently healthy; the external URL could not be independently loaded through the available browser retrieval.
- Whether every feature in the current repository has been manually exercised against the production deployment.

This is a source-code deployment reference review, not a claim of a production deployment audit for CineFlow.

## Official deployment references consulted

- [Vercel Django/Python detection and static collection](https://vercel.com/i/serverless-python)
- [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python)
- [Vercel read-only filesystem and function limits](https://vercel.com/docs/functions/runtimes)
- [Vercel relational database connection pooling](https://vercel.com/kb/guide/connection-pooling-with-functions)
- [Cloudinary delivery types](https://cloudinary.com/documentation/upload_parameters)
- [Cloudinary authenticated media access](https://cloudinary.com/documentation/control_access_to_media)
- [Cloudinary PDF handling](https://cloudinary.com/documentation/ts_how_to_upload_manage_and_deliver_pdf_files)
