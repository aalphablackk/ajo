# AjoCircle Production Readiness Audit

- Review date: 2026-12-06
- Repository: `aalphablackk/ajo`
- Authorized branch: `feature/functional-audit-ui-ux-polish`
- Scope: current branch source inspection and production-readiness hardening
- Important limitation: this is not a live deployment, penetration test, browser walkthrough, SMTP delivery test, backup/restore test, or production database verification.

## Current regression evidence

The project owner has now verified the audit changes locally on `feature/functional-audit-ui-ux-polish`:

- `python -m py_compile config\\settings.py`: passed.
- `python manage.py check`: no issues.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `python manage.py test groups.test_mariadb_concurrency`: 5/5 passed in 3.143s.
- `python manage.py test --timing`: 653/653 passed in 54.466s; total run 58.513s.
- `python manage.py collectstatic --noinput`: 6 copied, 168 unmodified, 453 post-processed.
- `git diff --check`: clean.
- `git status --short --branch` immediately after pull showed a clean, synchronized branch before the later audit commits.

GitHub Actions run #6 for commit `c710a9d75e59477378c817354683c6f434cc11b3` completed successfully. Its MariaDB job passed dependency installation, Django system checks, migration drift checks, the full Django test suite and collectstatic.

A further CI hardening update is now being tested in run #7. It adds `pip-audit` and `python manage.py check --deploy` under production-like environment settings. Do not treat those additional gates as passed until run #7 completes.

## Source review: positive findings

- Production settings require `DEBUG=False`, explicit non-wildcard `ALLOWED_HOSTS`, HTTPS `SITE_URL`, and a configured SMTP host when SMTP is selected.
- Production security settings enable secure session/CSRF cookies, SSL redirect by default, HSTS, nosniff, same-origin referrer policy and frame restrictions.
- WhiteNoise compressed manifest storage is configured for production static files.
- Contribution and payout evidence use a dedicated private filesystem storage class whose `url()` raises instead of exposing a public URL.
- Evidence download views require authentication and limit contribution evidence to the group owner or submitter, and payout evidence to the group owner or payout recipient. Responses use private/no-store caching and nosniff headers.
- Upload validation checks a 5 MB size limit, allowed extensions, image content/format and image dimensions, plus basic PDF header/trailer markers.
- Reminder records have a unique round/participant/stage constraint. The reminder command is repeat-safe at the record level and documents the daily 8 PM Africa/Lagos schedule.
- Notification emails are dispatched after commit; email errors are logged without rolling back committed financial records or in-app notifications.
- The current lifecycle and MariaDB race test modules are present on the branch.

## Changes made during this audit

### 1. MariaDB-backed GitHub Actions workflow

Added `.github/workflows/ci.yml`:

- Runs on pushes to the authorized feature branch.
- Runs on pull requests targeting `master`.
- Provides MariaDB 11.4 as the CI database.
- Installs the project requirements and checks dependency consistency with `pip check`.
- Runs Django system checks and migration drift checks.
- Runs the full Django test suite against MariaDB.
- Runs `collectstatic` to verify the production static build.

Commit: `6e87eedfd999d3d5da7230e180e95c5f9a500cf4`.

Workflow file was confirmed present and active in GitHub. No workflow run or status check was returned for the new commit at the time of this audit. Therefore CI is **implemented, execution not yet verified**.

### 2. CI verification and production checks

The initial MariaDB-backed CI workflow completed successfully in GitHub Actions run #6 for commit `c710a9d`. The owner also reran all 653 tests locally after pulling the storage guard and workflow changes.

A follow-up workflow update adds:
- Python dependency vulnerability scanning with `pip-audit -r requirements.txt`.
- `python manage.py check --deploy` with production-like environment values, including an explicit HTTPS host, SMTP configuration and absolute private media path.

Commit: `a9d9ce54e3c57218323e35a5f0f09e288bce476d`. Run #7 is in progress; its result is pending.

### 3. Explicit persistent private-evidence storage configuration

Changed `config/settings.py` so `PRIVATE_MEDIA_ROOT` can be supplied by the hosting environment. In production, startup now fails unless the setting is explicitly supplied and is an absolute path. This prevents silently deploying private financial evidence to the default application directory, which may be ephemeral.

Documented the environment variable in `.env.example`.

Commits:
- `f1d420b5b540e3c2075876987fb597fb83af456c`
- `34711eaeafcafd62ce0f0ee59713bb549786bc51`

This is a configuration guard, not proof that a chosen hosting volume is durable. The production platform must mount a persistent, non-public volume at the configured path, and backup/restore must be tested.

## Release blockers and remaining work

### P0 — Must be resolved before production launch

1. **Select the production host and configure persistent storage.** Set `PRIVATE_MEDIA_ROOT` to the provider's absolute persistent-volume mount path. Confirm evidence survives redeploy/restart and cannot be fetched directly as a public static/media URL.
2. **Back up and restore financial data and evidence.** Establish automated encrypted database and private-file backups, retention, and a tested restore procedure. A backup job without a restore test is insufficient.
3. **Resolve cycle completion wording and acceptance.** The current service deliberately allows round progression while a payout remains outstanding and allows the final scheduled round to complete the cycle without payout settlement. This is current product behaviour. Preserve it unless the product owner explicitly approves a change. User-facing wording must distinguish completion of the rotation schedule from full financial settlement so users are not misled.
4. **Run the complete launch workflow in staging.** Use separate owner, member and payout-recipient accounts to exercise registration, email verification, group setup, invitation/approval, cycle activation, contributions, evidence review, payout confirmation/dispute and reports. Include the existing-Ajo start-tracking/basic migration path.

### P1 — Required for a safe initial public launch

5. **Complete the enhanced CI run and release PR checks.** Initial MariaDB CI run #6 passed. The follow-up run adds dependency vulnerability scanning and production deployment checks; confirm run #7 and the eventual release pull request pass. Resolve any CI-only MariaDB, dependency or static-manifest failures.
6. **Configure and test SMTP.** Set production credentials and verified sender identity; test registration verification, password reset and notifications using real inboxes. Confirm SPF, DKIM and DMARC for the sending domain. The source configuration alone does not prove deliverability.
7. **Configure the reminder scheduler.** Run `python manage.py send_contribution_reminders` daily at 20:00 Africa/Lagos. Monitor command exit status and logs. The command exists; a production scheduler has not been evidenced.
8. **Create the production database cache table.** With `CACHE_BACKEND=database`, run `python manage.py createcachetable` once against the production database, in addition to migrations.
9. **Verify deployment commands and static files.** Apply migrations, build static files, start the WSGI app with a production server such as Gunicorn, and verify HTTPS/proxy/CSRF settings using the selected host.
10. **Verify authorization and responsive UX in a browser.** Walk through owner/member/recipient permissions and evidence access on phone, tablet and desktop. Include keyboard focus, forms, navigation, error states and accessibility basics.
11. **Set up operational monitoring.** Capture application errors, failed email sends, scheduler failures, database health, disk usage and backup failures. Define who responds and how to roll back a release.
12. **Review dependency risk and reproducibility.** Requirements currently use a mixture of exact pins and version ranges, with no lockfile visible at repository root. Run a vulnerability audit and define a reproducible deployment dependency set.

### P2 — Post-launch hardening, but schedule early

13. Add durable notification delivery/retry (outbox or task queue) so SMTP outages do not permanently lose email delivery attempts. In-app notifications currently remain persisted.
14. Test deadlock/lock-timeout recovery and multi-process web-worker traffic beyond the existing five MariaDB concurrency races.
15. Add browser smoke tests to CI after the deployment target and test URL are known.
16. Establish a documented incident response and account/data support process.

## Deployment sequence

1. Confirm hosting provider, domain and database service.
2. Provision MariaDB/MySQL, persistent private evidence volume, static hosting/build, environment secrets and HTTPS.
3. Deploy to staging using the exact production process.
4. Run migrations and `createcachetable`; run `collectstatic`.
5. Run the owner/member/recipient staging walkthrough and real email tests.
6. Test evidence persistence across a redeploy and restore a backup into a clean staging database.
7. Confirm scheduler execution, logs, monitoring and rollback.
8. Only then approve production release. Keep the release branch separate from `master` until the owner authorizes merging.

## Local verification after pulling these changes

```powershell
git branch --show-current
git status --short --branch
git log -5 --oneline
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test groups.test_mariadb_concurrency
python manage.py test --timing
python manage.py collectstatic --noinput
git diff --check
```

For a real production-settings smoke check, use a staging environment with the actual host, HTTPS URL, SMTP values, database and persistent volume. Do not copy production secrets into chat or commit them.

## Release status

**Not yet approved for production.** Local verification is now green (653/653 tests and all listed checks), and the initial MariaDB CI run passed. The enhanced CI run is pending. A real persistent volume, provider-specific deployment, live email, scheduled reminders, backup/restore, browser acceptance and operational monitoring still need evidence.


## Latest dependency and CI verification — 2026-12-06

The owner supplied local results from the checkout at commit `c710a9d` before the Pillow constraint update: Python compilation passed; Django system checks were clean; migration drift check reported no changes; MariaDB concurrency tests passed 5/5; the full Django suite passed 653/653 in 54.466s (58.513s including database setup/teardown); collectstatic copied 6 files, left 168 unchanged and post-processed 453; and `git diff --check` was clean.

A dependency audit in CI identified known vulnerabilities in the resolved Pillow 12.3.0 release. The project requirement was tightened from `Pillow>=11,<13` to `Pillow>=13,<14` in commit `a17fcc3eeb74e82091dab1d80ef26d5ae1743ba5`.

GitHub Actions run #11 for that exact commit completed successfully. All job steps passed, including dependency installation, `pip-audit`, Django system checks, production-mode settings and `check --deploy`, migration drift, the full Django suite against MariaDB, and the production static asset build. This supersedes earlier notes that the enhanced CI run was pending.

**Local post-upgrade verification is still outstanding.** The owner must pull the Pillow update, install the new requirement and rerun the focused concurrency suite, full suite and standard checks. Do not attribute the earlier 653/653 local result to Pillow 13 until that rerun is supplied.

The release remains **not approved for production**. CI success does not verify a real hosting provider, persistent private media volume, live SMTP deliverability, production reminder scheduler, database cache table, backup/restore, browser role journeys, monitoring or rollback.


## Local verification after Pillow 13 upgrade — 2026-12-06

The owner pulled through `463ed50`, installed the updated requirements, and confirmed `Pillow 13.0.0`. User-reported local checks on the upgraded environment:

- MariaDB concurrency module: **5/5 passed** in 2.533s.
- Full Django suite: **653/653 passed** in 35.113s (38.579s including database setup/teardown).
- Django system check: no issues.
- Migration drift check: no changes detected.
- `collectstatic --noinput`: completed; 0 copied, 174 unchanged, 451 post-processed.
- `git diff --check`: clean.
- Branch/status: clean and synchronized with `origin/feature/functional-audit-ui-ux-polish`; HEAD `463ed50`.

GitHub Actions run #14 for commit `463ed50923a98a97651ee91013d0312616343620` also completed successfully. Its steps passed dependency installation, `pip-audit`, Django system checks, production settings and `check --deploy`, migration drift, the full MariaDB test suite and production static asset build.

This closes the dependency-upgrade regression verification gate. It does not close infrastructure/staging launch gates. Production remains **not approved** pending persistent private evidence storage, backup/restore, live SMTP, scheduler, production cache table, staging owner/member/recipient walkthrough, monitoring and rollback evidence.

## Consolidated current status — 2026-12-06

This checkpoint supersedes earlier statements in this document that described enhanced CI or the Pillow 13 local rerun as pending.

### Latest verified evidence

- Owner-reported local environment uses Pillow **13.0.0**.
- MariaDB concurrency tests: **5/5 passed** in 2.533s.
- Full serial Django suite: **653/653 passed** in 35.113s.
- Django system check: clean.
- Migration drift check: no changes.
- `collectstatic --noinput`: successful (0 copied, 174 unchanged, 451 post-processed).
- `git diff --check`: clean.
- Owner reported branch clean and synchronized at `463ed50`.
- GitHub Actions run #14 for commit `463ed50923a98a97651ee91013d0312616343620` passed dependency installation, `pip-audit`, Django checks, production `check --deploy`, migration drift, the full MariaDB suite and collectstatic.

The latest documentation-only commits advanced the branch to `f06fb42). A new CI run for that documentation-only HEAD has not been confirmed; do not attribute run #14 to `f06fb42`.

### Additional source-audit findings

1. **Production email backend guard (P1):** settings currently require `EMAIL_HOST` only when the configured backend is SMTP. They do not explicitly reject console, dummy or locmem email backends when `ENVIRONMENT=production`. Add a fail-fast approved-backend guard and verify real SMTP/provider delivery before launch.
2. **PostgreSQL compatibility (P1):** the Django settings include a PostgreSQL backend option and the owner intends to use Prisma Console/PostgreSQL later. Current automated regression and concurrency evidence is MariaDB. Before changing `DB_ENGINE`, run migrations, full tests and critical concurrency tests against the actual PostgreSQL service. This is not deployment work for the current audit checkpoint.
3. **Email retry (P2):** notification email delivery is best-effort after commit. SMTP exceptions are logged; durable outbox/retry is not implemented.
4. **Upload validation (P2):** PDF validation checks signature/header and trailer markers rather than performing full parser or malware validation. Consider safer attachment defaults and content scanning as part of hardening.
5. **Scale (P2):** reminder generation performs per-round work; pagination and realistic load checks for potentially large record lists remain outstanding.

### Release decision

The code/automated regression checkpoint is green for the tested MariaDB scenarios, but **AjoCircle is not approved for production**. Persistent private evidence storage, encrypted database/evidence backup and restore, real email delivery, reminder scheduling, production cache-table creation, PostgreSQL compatibility, browser owner/member/recipient and accessibility walkthroughs, staging verification, monitoring and rollback remain open.

The intended later stack is Vercel, Cloudinary and Prisma Console/PostgreSQL. No deployment configuration has been started in this audit. Prisma Console is treated as the database platform/dashboard; this project remains a Django application using Django's ORM unless the owner explicitly approves a different architecture.

## Production email-backend guard — implementation update (2026-12-06)

The earlier P1 finding that production could be configured with a non-delivering Django email backend has been addressed in code:

- `config/settings.py` rejects `console.EmailBackend`, `dummy.EmailBackend` and `locmem.EmailBackend` when `ENVIRONMENT=production`.
- `.env.example` explains that console email is development-only.
- CI now contains a negative configuration assertion that production settings fail specifically when the console backend is selected.

Relevant commits: `a67aa01`, `9f686c2`, `0682ebd`, `fef10ff`.

The latest commit did not yet have an observable push-triggered workflow run when checked. The new guard therefore remains **implemented, CI execution pending**. Real SMTP/provider delivery, DNS authentication and inbox acceptance remain separate staging gates.


## Follow-up verification — production email guard and verification UX (2026-12-06)

- The owner ran the production-mode negative check with `ENVIRONMENT=production` and the Django console email backend selected. Django raised the expected `ImproperlyConfigured` error: "Production must use a real email delivery backend; console, dummy, and locmem backends are not allowed." This confirms the fail-fast guard locally.
- The negative check does not prove SMTP connectivity, sender-domain authentication, inbox placement or delivery. Real SMTP testing with controlled inboxes and SPF/DKIM/DMARC remains a staging requirement.
- Registration, unverified-login, verification-resend success and resend-throttle feedback now tell users to check Inbox and Spam/Junk. Successful-delivery messages advise marking a message as "Not spam" if it lands in Spam/Junk. Password-reset completion already contained spam-folder guidance.
- Regression assertions were added for registration, unverified login and resend feedback. Local execution of these newest account tests and the full suite is pending.
- GitHub Actions run #46 was observed in progress for the latest documentation/code branch head `78a2115`; do not record CI success until its completed conclusion and job steps are checked.

The production email-backend configuration guard is now locally verified. The overall production readiness gate remains open for real SMTP delivery, reminder scheduling, persistent private evidence storage, backup/restore, production cache-table setup, staging lifecycle acceptance, monitoring and rollback.


## CI closure — email-backend guard and verification-email UX

GitHub Actions run [#47](https://github.com/aalphablackk/ajo/actions/runs/47648696731) completed successfully for code commit `5c735c424f4bacba8d32804727cf573fe79fd2f8`. All job steps passed:
- Python dependency installation and `pip-audit`.
- Django system checks.
- Production settings and `check --deploy`.
- Explicit negative check proving production rejects the console/dummy/locmem email backends.
- Migration drift check.
- Full Django test suite against MariaDB.
- Production static asset build.

The full suite includes the registration, unverified-login and resend Spam/Junk guidance regression assertions. This closes the CI verification gap for the production email-backend guard and the new email-feedback copy. It does not prove live SMTP delivery, SPF/DKIM/DMARC, inbox placement, scheduler execution or staging operations; those remain release gates.


## Source-audit follow-up — email verification, support privacy and template quality (2026-12-06)

The following issues were found and corrected on the authorized branch:

- Email-verification links previously changed account state on GET. The endpoint now renders a confirmation form on GET and verifies only after an explicit POST. This reduces accidental verification by mail-security link prefetchers. Tests cover GET non-mutation, POST confirmation, safe/unsafe next destinations and invalid tokens.
- Registration and verification-resend messages now reflect the result returned by the email backend. Failed registration delivery is reported without losing the created account; failed resend reports the error and releases its one-minute throttle so the user can retry.
- Added requester-facing support regression coverage: a requester sees a public staff response but cannot see an internal staff note.
- Replaced direct `/static/images/...` logo paths in the error, shared layout, footer, navigation, login and registration templates with Django's static template tag. Added the explicit `type="button"` to the cycle-overview disabled action.
- Corrected the template inheritance order in `cycle_overview.html`: `{% extends %}` remains the first template tag.
- Updated the shared loading-state code to insert the loading label as text instead of concatenating the label into HTML.

### Template and production-source static review

- Inspected all 68 repository HTML/text templates with structural checks. No missing CSRF token was found in POST forms; no file-upload form was missing multipart encoding; no placeholder `href="#"`, `javascript:` link, `safe` filter, image without `alt`, or unresolved named Django URL reference was found in the checked templates.
- The scan found the single cycle-overview button without an explicit type and the hard-coded static logo paths listed above; those were corrected and rechecked.
- Scanned the principal production Python modules for common dangerous constructs. No `csrf_exempt`, `mark_safe`, raw/extra ORM SQL, direct cursor execution, `eval`/`exec`, shell command execution or hard-coded secret key was found in the scanned modules. Broad exception catches remain in email delivery helpers and are logged intentionally so mail failure cannot roll back committed business records.
- This is a repeatable source-oriented review and pattern scan, not a penetration test, runtime browser audit or proof that every possible vulnerability is absent.

### Verification

GitHub Actions [run #77](https://github.com/aalphablackk/ajo/actions/runs/47658568858) passed on code checkpoint `9d46684a9f7ebcd0136c0c9b9309efc9ae2af537`. It passed the dependency audit (no known vulnerabilities reported), Django system checks, production deployment checks, production rejection of non-delivering email backends, migration-drift check, the full MariaDB suite (**658 tests passed in 18.813s**) and production static collection (**174 files copied, 500 post-processed**).

The six template errors in the preceding CI attempt #76 were caused by putting `{% load static %}` before `{% extends %}` in `cycle_overview.html`. The order was corrected in `9d46684`; run #77 above verifies the corrected template and all 658 tests.

## Production release decision remains open

Run #77 is strong CI evidence for the audited code checkpoint; it does not replace staging proof. Before production approval, still require live email/DNS verification, deployed reminder scheduling, persistent private media and access checks, encrypted backup/restore, the production cache table, staging owner/member/recipient walkthroughs, PostgreSQL tests if that is the chosen target, monitoring and rollback. The audit has not performed a live browser or production deployment test.


## Deployment architecture assessment — 2026-12-06

Added `docs/DEPLOYMENT_ARCHITECTURE_DECISION.md` after inspecting the current settings, storage backends, evidence views, dependencies and provider requirements.

Key repository findings:
- The application uses Django WSGI; Gunicorn and psycopg are already in `requirements.txt`.
- PostgreSQL support exists, but settings currently use separate `DB_*` variables; Prisma-style pooled/direct connection URLs are not parsed by the current configuration.
- Contribution and payout evidence use a local private FileSystemStorage and owner/submitter/recipient-authorized Django download views. Evidence download currently opens the storage object in Django and returns FileResponse.
- Cloudinary is installed in `INSTALLED_APPS`, but the default Django storage remains FileSystemStorage and profile pictures are ordinary ImageFields. No completed Cloudinary storage integration was confirmed.
- The existing reminder management command can run directly as a scheduled task.

### Proposed architecture (pending owner approval)

Recommend Railway web service + Railway Cron in Singapore, Prisma Postgres in Singapore, and a private Cloudflare R2 bucket for financial evidence. Cloudinary can remain an optional profile-picture service only after configuration. Keep Django's ORM and avoid Prisma ORM.

Railway Cron uses UTC; the existing 20:00 Africa/Lagos schedule maps to `0 19 * * *`. The scheduled service must execute `python manage.py send_contribution_reminders`, close resources and exit successfully. See the architecture decision document for evidence, security requirements and official provider documentation.

Vercel can technically run Django through its Python Functions runtime, but that runtime is documented as Beta and requires a serverless-specific reminder trigger plus external durable storage. It remains a viable alternative if the product owner explicitly prefers it; it is not the simplest fit for the current direct-management-command workflow.

### Functional acceptance update

The owner has confirmed that the application's end-to-end workflows have been exercised and are still functioning normally, with no current functional issue reported. This is recorded as owner-reported functional acceptance. It does not claim that production infrastructure, real-provider email, deployed scheduling, PostgreSQL, evidence object storage or backup restoration has been verified.

### Release gates remain open

No hosting provider, production database, bucket, domain or live email provider has been provisioned. No storage migration or deployment files have been implemented. Before doing so, confirm the proposed architecture and budget, then implement PostgreSQL compatibility and private evidence storage as separate, tested changes. Production remains **not approved** pending staging and operational evidence.


## PostgreSQL CI coverage added — 2026-12-06

A separate PostgreSQL 16 service job has been added to `.github/workflows/ci.yml` alongside the existing MariaDB job. It uses `DB_ENGINE=postgresql`, runs the complete Django suite, checks migration drift, performs Django system checks and builds static assets.

The concurrency regression module now documents and names its tests as relational database locking tests. It runs when the active backend advertises `has_select_for_update`, which allows the same five transaction-race scenarios to execute under both MariaDB and PostgreSQL; SQLite-like backends skip them.

**Status: implementation committed; PostgreSQL CI execution pending.** Do not claim PostgreSQL compatibility until the exact branch-head PostgreSQL job completes successfully. If Prisma Postgres is selected, still perform a staging test against that actual service using its connection settings and run migrations, all tests, transaction/concurrency scenarios and restore drills there.


## Owner-reported local verification and product-readme checkpoint — 2026-12-06

After pulling commit `26b7bda1eefa531b2b41d9cf8add5ed916a1c0f3` on `feature/functional-audit-ui-ux-polish`, the owner supplied these local results:

- `python manage.py check`: clean.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `python manage.py test groups.test_mariadb_concurrency`: **5/5 passed** in 9.964s.
- `python manage.py test --timing`: **658/658 passed** in 174.243s; total run 186.842s including test database setup/teardown.
- `git diff --check`: clean.
- `git status --short --branch`: clean and synchronized with origin at `26b7bda`.

GitHub Actions run [#90](https://github.com/aalphablackk/ajo/actions/runs/47666795286) passed both complete database jobs for the same commit:
- PostgreSQL 16: **658 tests passed** in 17.203s.
- MariaDB 11.4: **658 tests passed** in 19.670s.
- The MariaDB job also passed dependency auditing, Django checks, production `check --deploy`, production rejection of non-delivering email backends, migration drift and collectstatic.
- The PostgreSQL job passed Django checks, migration drift, full-suite execution and collectstatic.

The test output validates the existing code against the tested MariaDB and PostgreSQL CI services. It does not prove the actual managed PostgreSQL provider, Vercel functions, Cloudinary storage, real SMTP, scheduled production execution or MySQL-to-PostgreSQL data conversion.

## User-facing product walkthrough

Added a root `README.md` written for prospective users and group members. It explains the product, owner/member journeys, group creation and invitations, cycle and payout-order setup, direct contribution transfers, contribution review, payout recording/confirmation/disputes, reports/notifications and optional existing-Ajo onboarding. It is not a cloning, installation or developer setup guide.

The README explicitly states that AjoCircle does not hold or transfer group funds, distinguishes pending submissions from owner-verified contributions, and distinguishes completion of the scheduled rotation from proof of full financial settlement.


## Deployment direction confirmed by owner — 2026-12-06

The owner has selected Vercel + managed PostgreSQL + Cloudinary as the deployment direction. The previous Railway/R2 proposal is superseded. The implementation plan is in `docs/VERCEL_POSTGRES_CLOUDINARY_DEPLOYMENT_PLAN.md`.

Do not treat this as deployment completion. Current launch gates:
1. PostgreSQL URL parsing and connection behaviour on Vercel, including pooled app traffic vs direct migration/backup connection.
2. Rehearsed MySQL data export/ETL into a Django-migrated PostgreSQL schema, with a consistent database backup and file inventory.
3. Cloudinary integration that separates profile media from authenticated private financial evidence; preserve evidence authorization and signed access.
4. Migration of existing media/private evidence and verified object-to-row mapping.
5. Vercel Django build/WSGI/static settings and a protected Cron HTTP endpoint invoking the existing reminder workflow daily at 19:00 UTC.
6. Preview/staging workflows, live SMTP, backups/restores, monitoring and rollback.

**Production remains not approved** until these conditions are tested against the actual Vercel project, managed PostgreSQL database and Cloudinary environment.


## CineFlow Vercel reference review — 2026-12-06

Reviewed [aalphablackk/Cineflow](https://github.com/aalphablackk/Cineflow) main branch as a reference for the owner's Vercel deployment direction. The source has root `manage.py`, `requirements.txt`, `WSGI_APPLICATION`, `STATIC_ROOT), a `dj-database-url` PostgreSQL URL parser with SSL required, and a custom Cloudinary storage backend. No `vercel.json`, `api/index.py`, `.vercelignore` or GitHub Actions workflow is present in the inspected repository tree.

The findings are documented in `docs/CINEFLOW_VERCEL_DEPLOYMENT_REVIEW.md`. Key guardrails for AjoCircle:
- The current Vercel Django runtime can detect `manage.py` and WSGI/ASGI settings automatically; AjoCircle already has the required structure. Test Preview before adding custom entrypoint/routing files.
- Add `DATABASE_URL` parsing with SSL and a pooled runtime URL, while keeping a direct URL for migrations/backups. Do not copy CineFlow's `conn_max_age=600` without testing connection pool behaviour.
- CineFlow's Cloudinary storage uses public `upload` image delivery. It is appropriate for movie posters/profile photos, not confidential Ajo receipts.
- AjoCircle needs authenticated Cloudinary evidence storage with protected retrieval and existing Django role checks.
- CineFlow has no Vercel Cron implementation; AjoCircle still needs a protected endpoint and explicit cron schedule.
- Keep current WhiteNoise manifest static configuration until a real Vercel Preview confirms whether it should change.

No application code or deployment credentials were modified. This source review does not reveal CineFlow's private Vercel dashboard settings or prove its live deployment health.

## 2026-12-06 — Deployment implementation checkpoint

Implemented on the feature branch:
- PostgreSQL `DATABASE_URL` parsing and TLS in production. Direct database URL is for operator-run local migration/backup work; pooled URL is for Vercel requests.
- Cloudinary public profile image storage and authenticated private contribution/payout evidence storage. Evidence bytes are streamed only through existing authorized Django endpoints.
- Dry-run-first command for moving existing local profile images and receipts to Cloudinary while preserving database file names.
- Bearer-protected Vercel Cron route for the existing idempotent reminder service plus daily 19:00 UTC schedule.
- Python 3.12 runtime pin and full owner runbook.

Outstanding release gates:
1. CI passes on the exact deployment implementation commit.
2. Owner provisions Cloudinary keys and successfully migrates/validates source media.
3. Owner rehearses MySQL backup + Django fixture export -> PostgreSQL migrations + fixture import using the direct URL and validates financial totals/relationships.
4. A Vercel Preview passes static, auth/CSRF, SMTP, profile-image, private evidence, Cron and product workflow tests.
5. PostgreSQL and Cloudinary backups restore successfully and rollback is documented.

Production is not approved until these steps are evidenced.


### PostgreSQL pooler compatibility — 2026-12-06

Production pooled connections default to transaction-pool-safe settings (no server-side cursors, no Psycopg auto-prepared statements, no persistent Django connection age). Direct migration/backup connections are used locally with pooling compatibility disabled. CI now tests the URL-based PostgreSQL config path; live provider validation remains a launch gate.
