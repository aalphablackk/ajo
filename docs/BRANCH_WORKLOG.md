# AjoCircle — Branch Work Log

**Branch:** `feature/contribution-workflow-hardening`  
**Base:** `master`  
**Pull request:** [PR #2 — Harden AjoCircle notifications, accounts, reports and security](https://github.com/aalphablackk/ajo/pull/2)  
**Purpose:** Record the work delivered on this branch, the checks previously run, and what remains before the branch is accepted and merged.

> This document distinguishes implemented source changes from work that still needs local, browser, email-provider, or production verification. A feature being present in code does not by itself mean its end-to-end behaviour has been fully accepted.

---

## 1. Account access and identity

- Added email verification using purpose-specific, time-limited/signed verification tokens.
- Added authenticated resend-verification flow with a resend throttle.
- Added password reset request, reset confirmation, completion and authenticated password-change flows.
- Kept password-reset responses generic so the endpoint does not disclose whether an email address has an account.
- Added per-IP throttling for login failures and password-reset requests.
- Handled a registration uniqueness race so a database duplicate-email/phone constraint is translated into a field-level form error rather than an unhandled server error.
- Added regression coverage for the duplicate-registration race and account recovery/verification behaviour.
- Added branded account recovery and verification templates, including plain-text email alternatives.

## 2. Group membership and access controls

- Restricted member payout/cycle views to cycles in which the current member participates.
- Enforced owner-only group deletion through POST.
- Kept leave/delete actions conditional on the group's cycle and historical-record state.
- Added membership and group workflow notifications for relevant events.
- Added group form rendering support using Django Crispy Forms with the Bootstrap 5 template pack.

## 3. Contributions and payouts

- Added payout lifecycle notification types and messages for recorded, confirmed, disputed, failed and reversed transfers.
- Added owner resolution for disputed payout attempts: the owner must resolve an attempt as failed or reversed, with an explanation, before a replacement transfer can be recorded.
- Preserved the original payout attempt and its review/resolution history instead of overwriting it.
- Rejected duplicate transfer references within a group.
- Added/updated service and view tests around payout state transitions and replacement attempts.
- Added migration `0027_payout_notification_types.py` for payout notification types.
- Added migration `0028_payout_resolution_statuses.py` for payout resolution fields (`resolved_at` and `resolution_note`).

## 4. Notifications and email delivery

- Added authenticated unread-notification status polling.
- Marked contribution-related notifications as read when the member opens the relevant group's Contributions tab, scoped to that user, group and notification types.
- Added an optional two-tone notification sound preference.
- Added branded HTML and plain-text notification email templates.
- Added transaction-safe email dispatch using `transaction.on_commit`.
- Added environment-driven SMTP configuration and sender settings.
- Added absolute public logo URL handling for verification and notification email rendering.
- Email delivery remains dependent on valid deployment SMTP settings and the recipient's email client/privacy settings.

## 5. Financial reports

- Added role-specific printable financial reports.
- Added AjoCircle report letterhead/branding and simplified member/owner report views.
- Report data includes role-appropriate contribution, payout and group financial information.
- Report access and report rendering still require final end-to-end authorization and browser/print verification.

## 6. Security and deployment configuration

- Added production-oriented security settings, including secure cookies, HTTPS/HSTS, referrer/content-type/frame protections and fail-fast configuration checks.
- Added environment-driven configuration examples in `.env.example`.
- Added shared database-cache support for production throttling.
- Production setup must use explicit allowed hosts, a public HTTPS `SITE_URL`, valid SMTP credentials/sender settings and the configured shared cache backend.
- Create the production cache table with `python manage.py createcachetable` when using the database cache.
- Never commit the real `.env`, credentials, signing keys or private deployment values.

## 7. User interface, branding and responsive behaviour

- Rebranded shared navigation/footer and application surfaces from the earlier Digital Ajo naming to AjoCircle.
- Added the shared AjoCircle SVG brand mark and favicon.
- Added a PNG logo asset for email/report contexts where raster images are more reliable than SVG.
- Updated login and registration brand marks to use the shared identity.
- Added a branded standalone 404 page and registered the custom handler.
- Added shared duplicate-submit protection for normal POST forms, with disabled submit controls and a branded processing indicator; AJAX forms retain their own loading behaviour.
- Refined the responsive override layer after the initial broad overrides affected tablet/desktop layouts. The remaining responsive override is deliberately narrow, while general breakpoints remain in the main app stylesheet.
- Improved the mobile profile summary layout so avatar, name, email and verification state remain readable.
- Email clients may block remote images; PNG improves format compatibility but cannot override image privacy settings.

## 8. Dashboard and My Groups attention indicators

- My Groups already annotates each membership with the unread notification count for that signed-in user and displays a per-group **needs attention** badge when the count is non-zero.
- Added the same per-group unread-notification count to the Dashboard's recent-group queryset.
- Added a warning-style **needs attention** badge to each Dashboard group card when that group has unread notifications for the current user.
- The count is scoped to the current user and group; notifications addressed to another member must not make this user's group card appear to need attention.
- Added dashboard regression tests for the positive case and for excluding another user's notifications.

**Scope note:** At this stage, the badge represents unread in-app notifications. It is not yet a complete task engine for every possible outstanding action (for example, all owner-side contribution reviews or setup requirements) unless those actions already generate an unread notification for that user. Broader role-specific action aggregation can be a separate enhancement.

## 9. Static files and test-run correction

- Fixed the custom 404 page so it does not depend on the shared public base layout during error rendering.
- Changed verification/notification email logo URL construction to avoid triggering a manifest lookup during email rendering in tests.
- Configured regular static-file storage for Django test runs, while retaining compressed manifest storage outside test runs.
- Replaced affected SVG template references with direct static paths for the current `STATIC_URL=/static/` configuration.
- These changes addressed a test failure where missing static manifest entries masked expected 404 responses and prevented notification emails from reaching the test outbox.
- Portability follow-up: if `STATIC_URL` changes from `/static/`, review the direct static paths and prefer Django's static-prefix/template mechanisms.

## 10. Dependencies and database notes

- Added `django-crispy-forms` and `crispy-bootstrap5` to `requirements.txt`.
- Apply migrations normally after pulling; do not manually create or alter the payout-resolution columns.
- If a local database has not applied migration `0028_payout_resolution_statuses.py`, report queries selecting the new payout-resolution fields can fail until migrations are applied.

---

## Verification history

The following results were reported from the developer's local environment during work on this branch:

| Check | Reported result | Scope / qualification |
|---|---:|---|
| `python manage.py check` | Passed | Reported on an earlier branch state |
| `python manage.py makemigrations --check --dry-run` | Passed; no model changes detected | Reported on an earlier branch state |
| `python manage.py test accounts.tests` | 32 passed | Reported on an earlier branch state |
| `python manage.py test groups.tests` | 483 passed | Reported on an earlier branch state |
| Full Django test suite | 517 passed | Most recent full-suite result reported before the Dashboard attention-badge code/tests were added |
| `git diff --check` | Clean | Reported before the latest Dashboard badge additions |

**Latest verification (4 Dec 2026, commit 2ffc478):** the developer pulled the latest branch and reported python manage.py test passing **522/522 tests** in 108.188 seconds. The focused dashboard suite passed 5/5; accounts.tests passed 39/39; python manage.py check passed; python manage.py makemigrations --check --dry-run reported no changes; git diff --check was clean; and git status --short was empty. The earlier 517-test result is superseded.

## Remaining work before merge

1. Pull the latest `feature/contribution-workflow-hardening` branch and inspect the Dashboard and My Groups badges.
2. Run the new Dashboard attention tests and the relevant My Groups notification test.
3. Run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and the complete test suite.
4. Run `git diff --check`.
5. Complete manual browser checks at phone, tablet, laptop and desktop widths, including navigation, forms, loading states, dashboard cards and group workflows.
6. Verify email verification, password reset and group notification delivery against a real test SMTP provider; verify logo rendering in representative email clients.
7. Verify production HTTPS, allowed hosts, proxy trust, shared cache and cache-table setup.
8. Review the findings in docs/PRODUCT_AUDIT.md; distinguish intentional manual workflows from missing product capabilities.
9. Complete browser/device QA, real SMTP delivery verification, and production infrastructure checks listed in the product audit.
10. Resolve any merge-blocking findings, update the audit/work log, and only then request final PR review/merge.

## Suggested local verification commands

```bash
python manage.py test accounts.tests.DashboardGroupAttentionBadgeTests
python manage.py test accounts.tests
python manage.py test groups.tests
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
git diff --check
git status
```

If the project uses a different test runner or settings module locally, use the repository's configured equivalent and record the exact command/output.

---

**Current status:** Implementation/documentation update pushed to the working branch. Dashboard attention badge is implemented in source with regression tests added, but the new tests and latest full suite still require local execution. PR #2 remains a draft and should not be merged until the outstanding verification and audit items above are complete.


## 11. Final branch close-out — 4 December 2026

### Dashboard attention list
- Added a dedicated **Groups needing attention** section to the dashboard.
- The section lists each group where the signed-in user owns the group and there are pending member requests, or where the user has unread group notifications.
- Each group card displays separate counts for pending requests and unread updates and links directly to that group's workspace.
- The query includes groups outside the four recent groups displayed in the normal dashboard list.
- Added three regression tests for per-group pending request counts, unread notification inclusion, and exclusion of groups with no outstanding actions. The two existing notification-isolation tests remain in the same test class.
- The group list is based on outstanding pending requests and unread notifications; it is not yet a comprehensive workflow-task engine for every possible owner/member action.

### Migration alignment
- Added groups/migrations/0029_alter_ajoround_record_source.py to record the AjoCircle display-label change for AjoRound.record_source.
- The migration changes the field choices metadata label from the earlier Digital Ajo wording to AjoCircle wording; it does not change stored choice values.
- The migration was applied locally and is committed to this branch.

### Commits delivered in the final branch sequence
- 1110a00 — fix(groups): align AjoRound record source migration
- 27208f8 — feat(dashboard): list groups needing attention
- 6c06841 — feat(dashboard): show actionable group attention list
- 2ffc478 — test(dashboard): cover group attention list

### Final reported local verification at 2ffc478
| Command | Result |
|---|---|
| python manage.py test accounts.tests.DashboardGroupAttentionBadgeTests | 5/5 passed |
| python manage.py test accounts.tests | 39/39 passed |
| python manage.py check | No issues |
| python manage.py makemigrations --check --dry-run | No changes detected |
| git diff --check | Clean |
| python manage.py test | **522/522 passed** in 108.188 seconds |
| git status --short | Empty / clean working tree |
| git log -1 --oneline | 2ffc478 test(dashboard): cover group attention list |

The full suite is a local developer-reported run, not a substitute for CI or production validation. The PR remains open and draft at the time of this documentation update.


## 12. Gmail SMTP alignment and scheduled contribution reminders — 4 December 2026

### Email configuration and deliverability
- Added Gmail SMTP-specific configuration validation in `config/settings.py`.
- When `EMAIL_HOST=smtp.gmail.com`, the application now requires an authenticated `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD`, and checks that the parsed `DEFAULT_FROM_EMAIL` address matches the authenticated Gmail account.
- Added `SERVER_EMAIL=DEFAULT_FROM_EMAIL`.
- Updated `.env.example` with Gmail/Google Workspace SMTP settings: `smtp.gmail.com`, port 587, STARTTLS, authenticated Gmail address, Google App Password and matching branded From address.
- The example explicitly warns not to use a normal Google password and not to commit credentials.
- Existing HTML and plain-text notification email templates remain in use. The application cannot control Gmail spam classification or guarantee inbox placement.
- A consumer `@gmail.com` address is not a domain the application owner can configure DNS for. SPF/DKIM/DMARC changes require a domain the owner controls; if a custom domain is later used with Workspace, publish the exact DNS records supplied by Google.

### Contribution reminder rules
- Added `ContributionReminder` records with a database uniqueness constraint on round, participant and reminder stage. This prevents duplicate reminder notifications if the scheduled command runs more than once.
- Added the `contribution_reminder` notification type.
- Added `groups/reminders.py` to calculate and create reminders for active, platform-managed rounds with contributions open and a scheduled date.
- All active cycle participants with approved group membership are considered; the round's payout recipient is not treated as the only person expected to contribute.
- A participant is skipped once their pending plus verified submissions reach the cycle's per-member contribution amount. Rejected submissions do not count.
- Daily cycles receive one reminder on the scheduled date.
- Weekly, biweekly and monthly cycles receive reminders two days before the scheduled date, on the scheduled date, and once three days afterwards.
- Historical rounds, inactive cycles, closed contribution rounds, inactive participants and participants with sufficient submitted contributions are excluded.
- The command is `python manage.py send_contribution_reminders`; it uses Django's local date in `Africa/Lagos`.
- Production must schedule this command daily at 8:00 PM Africa/Lagos. The application repository contains the command but does not itself provision a server scheduler.
- Manual date override is supported with `--date YYYY-MM-DD` for repeatable tests and controlled operational checks.

### Added verification coverage
- Added `groups/test_reminders.py` for daily and non-daily reminder date calculation, missing dates, reminder creation, repeat-run idempotency, overdue reminders, historical-round exclusion and inactive-cycle exclusion.
- Added migration `0030_contribution_reminders.py` for the new reminder model, uniqueness/index constraints and notification type.
- **Verification pending:** these new tests, migration checks, full suite, Gmail SMTP authentication and actual production scheduler execution must be run before merge. No test pass is claimed by this worklog entry yet.

### Operational setup
For Gmail SMTP, configure deployment secrets using the same Gmail address for `EMAIL_HOST_USER` and the email address inside `DEFAULT_FROM_EMAIL`. Generate a Google App Password after enabling 2-Step Verification. Never store the App Password in Git.

Schedule the command once per day at 20:00 in the `Africa/Lagos` timezone. On Linux cron, use a host configured to that timezone or set the cron environment explicitly, and invoke the project's virtual-environment Python from the project directory. On Windows, use Task Scheduler with a daily 8:00 PM trigger and the project virtual-environment Python as the program, with `manage.py send_contribution_reminders` as its arguments.


## 13. Email verification enforcement and delivery diagnostics — 4 December 2026

### Account access
- Public registration now clearly tells users that email verification is required before sign-in.
- Login rejects valid credentials for an account whose email is not verified and does not establish an authenticated session.
- A fresh verification message is attempted on an unverified login, with a per-user 60-second resend throttle.
- If SMTP delivery fails, the user sees an explicit delivery-failure message and the throttle is cleared so a retry is possible.
- Already verified users continue through the normal login flow.
- Added login-page rendering for verification and delivery status messages.
- Added regression tests for unverified-login rejection, resend attempt and failed-delivery rejection.

### Email delivery notes
- Verification email sending now returns a success/failure result and logs the exception with the account ID; it does not silently report success to the login flow.
- Group notification email delivery still intentionally does not roll back in-app notifications when SMTP is unavailable. Delivery failures are logged. A persistent email outbox/retry worker is not included in this branch and remains a follow-up reliability improvement.
- Development defaults to Django's console email backend. To receive actual messages locally, configure the .env file with the Gmail SMTP values below. Production must use SMTP and a public HTTPS SITE_URL.

### Local Gmail configuration
Set these values in the local, untracked .env file (do not commit the App Password):
```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=your-full-gmail-address@gmail.com
EMAIL_HOST_PASSWORD=your-16-character-google-app-password
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_TIMEOUT=20
DEFAULT_FROM_EMAIL=AjoCircle <your-full-gmail-address@gmail.com>
SITE_URL=http://127.0.0.1:8000
```
Use the same Gmail address in EMAIL_HOST_USER and DEFAULT_FROM_EMAIL; use a Google App Password, not the normal Gmail password. SITE_URL must be the public HTTPS application URL in production so verification links work outside the developer's machine.

### Verification status
- Source changes and regression tests have been committed to the feature branch.
- Not yet locally verified: focused account/reminder tests, full suite, migration checks, live Gmail SMTP delivery, reminder scheduler execution and browser QA. Do not merge until the local checks below are completed and SMTP has been tested with a real recipient.


## 14. Final verification and branch close-out — 4 December 2026

This section supersedes the earlier "verification pending" statements in sections 12 and 13 for the local automated checks and the Gmail sign-in verification-email test.

### Developer-reported local verification at `f129032ec2ed1d84045738850dda9bca82c8138c`

| Command / check | Result |
|---|---|
| `git pull --ff-only origin feature/contribution-workflow-hardening` | Fast-forwarded local branch from `4cc060d` to `f129032` |
| `python manage.py makemigrations --check --dry-run` | Passed — no changes detected |
| `python manage.py test groups.test_reminders` | **9/9 passed** |
| `python manage.py test` | **533/533 passed** in 246.588 seconds |
| `python manage.py check` | Passed — no issues |
| `git diff --check` | Clean |
| `git status` | Clean working tree; branch up to date with origin |
| Gmail sign-in verification email | Developer confirmed the email arrived in the test inbox |

The full-suite run includes the contribution-reminder tests. The migration-choice label mismatch and the reminder test's incorrect frequency enum reference were corrected in commits `f129032` and `7abead5` respectively.

### What the live email test proves—and does not prove

- The user confirmed receipt of a sign-in email through the configured Gmail SMTP path.
- This verifies the tested sign-in verification-email path for that account and environment.
- It does not independently prove delivery of every notification template, reminder email, password-reset email, or delivery to all recipient providers.
- SMTP acceptance and one successful inbox receipt do not guarantee inbox placement for all recipients. Group notification email failures are logged; a persistent email outbox/retry worker is not part of this branch.

### Operational checks intentionally left for deployment / real users

- Configure the production scheduler to run `python manage.py send_contribution_reminders` daily at 8:00 PM `Africa/Lagos`, then verify an actual scheduled run and its logs.
- Confirm reminder delivery with real active groups, participants, outstanding contributions and verified recipient addresses. The automated tests cover date selection and idempotency; they cannot replace live user activity.
- Complete browser/device QA and production infrastructure checks listed in `docs/PRODUCT_AUDIT.md`, especially persistent private media storage, HTTPS/proxy/cache/static configuration, backups/restore, and privacy/terms/support disclosures.
- No CI workflow run was returned for the audited head commit by the GitHub Actions pull-request-run lookup. Treat CI as not independently verified; the 533-test result above is the developer's local run.

### Final branch disposition

The feature branch is clean locally, has no migration drift, and passes the reported full Django suite. The PR is mergeable against `master` and has no base-branch commits to catch up at the time of final audit. The remaining items above are production/release-readiness work and should be tracked separately rather than misrepresented as completed by this branch.

## 15. Cloudinary migration and end-to-end retrieval verification — 6 December 2026

### Source-database media cleanup and migration (operator-reported)

- The local MySQL dataset contained two contribution records whose November 2026 evidence files were no longer available on the current workstation:
  - Contribution #1: verified, amount retained, evidence path `contribution_evidence/2026/11/signature.jpg`.
  - Contribution #2: rejected, amount retained, evidence path `contribution_evidence/2026/11/signature_01cWPkh.jpg`.
- The operator approved overlooking these two missing test evidence files. Only the two `ContributionSubmission.evidence` references were cleared. Both contribution rows, their statuses, amounts, payment references, dates, member/group relationships and review history were preserved.
- A UTF-8 Django data export was validated after this cleanup: 739 serialized records, 263,310 bytes. It is stored locally under `deployment-backups/ajo_post_cleanup_pre_cloudinary_20261206.json` and is not committed to Git. This is a logical fixture, not the native MySQL backup.
- The operator ran `python manage.py migrate_local_media_to_cloudinary --execute`. The command reported 19 uploads and byte-size verifications, zero already-present assets skipped, and no database file-name changes. The 19 assets included public profile images and authenticated contribution/payout evidence, including PDF/raw assets.
- The source database remains MySQL. PostgreSQL import, Vercel Preview deployment, live permission checks and production cutover have not been completed.

### Reusable application-level Cloudinary verification

- Added `accounts/management/commands/verify_cloudinary_media.py`, a read-only management command that inventories distinct referenced profile, contribution and payout media.
- The command retrieves each complete object using its configured Django storage backend, validates non-empty content and known PDF/image signatures, compares downloaded byte counts with Cloudinary metadata, redacts signed URLs from error output, and exits unsuccessfully if any object fails.
- Added `accounts/test_cloudinary_media_verification.py` with tests for complete PDF retrieval, JPEG/PNG signatures, empty content, signature mismatch, byte-size mismatch and refusal to run when Cloudinary is inactive.
- Updated `docs/VERCEL_DEPLOYMENT_RUNBOOK.md` with the required post-upload command: `python manage.py verify_cloudinary_media`.

### Verification still required

- Pull the feature branch on the operator's workstation and run `python manage.py verify_cloudinary_media` against the real Cloudinary account and local MySQL database.
- Run the focused test `python manage.py test accounts.test_cloudinary_media_verification` and the full Django suite. GitHub Actions results must be checked before claiming CI validation.
- Verify the authorized owner/submitter/recipient evidence views and confirm unrelated users receive 404 responses, for both images and PDFs.
- Complete and validate a native MySQL backup before the PostgreSQL rehearsal. Keep the local source media and database backups until cutover and restore checks are complete.

## 16. Cloudinary SDK submodule import correction — 6 December 2026

### Issue found during real-account verification

- The operator pulled commit `c543353`; the initial six tests in `accounts.test_cloudinary_media_verification` passed.
- Running `python manage.py verify_cloudinary_media` against the connected Cloudinary account failed on all 19 assets with `AttributeError: module 'cloudinary' has no attribute 'api'`.
- This was a Python SDK module-import defect in the storage implementation, not proof that the uploaded Cloudinary assets were missing. The command failed during the SDK metadata lookup before any asset passed the end-to-end check.
- The same implicit top-level attribute pattern existed for the Cloudinary `api`, `uploader` and `utils` modules in both public profile-image and private evidence storage.

### Correction

- Updated `groups/storage.py` to import the Cloudinary `api`, `uploader` and `utils` submodules explicitly at the point of use. The private-evidence NotFound exception is also imported explicitly.
- Updated `accounts/storage.py` to use the same explicit SDK submodule imports for profile-image upload, retrieval, URL generation, existence, deletion and size operations.
- Added `accounts/test_cloudinary_profile_storage.py` for public profile upload, download, metadata, deletion and direct SDK-submodule import paths.
- Expanded `groups/test_cloudinary_storage.py` to cover private evidence metadata, deletion and direct SDK-submodule import paths.
- Corrected the profile upload regression assertion to account for the storage backend's intentionally randomized collision-safe filename.
- Updated the deployment runbook to require the profile/private storage regression tests before the real Cloudinary retrieval verification.

### Verification status

- The operator-reported six tests from the first version of the verification command passed before this SDK defect was exposed.
- The corrected storage code and expanded regression tests are committed to the feature branch. Their execution is still pending on the operator workstation and in GitHub Actions.
- The actual Cloudinary retrieval test must be rerun after pulling the correction. Do not claim that all 19 assets are end-to-end readable until the corrected command reports all assets passed.
- No database rows or Cloudinary assets were changed by this correction. The earlier 19 uploads remain in place.

## 17. Cloudinary retrieval verified against live account — 6 December 2026

### Operator-reported workstation verification

- Pulled feature branch through commit `91a58dd38c3d6b60d3b4155a84a4a422afbfe10e`.
- Focused command:
  `python manage.py test accounts.test_cloudinary_media_verification accounts.test_cloudinary_profile_storage groups.test_cloudinary_storage`
  Result: **17 tests passed** in 0.013 seconds; Django system check reported no issues.
- Real Cloudinary retrieval command:
  `python manage.py verify_cloudinary_media`
  Result: **19 distinct assets passed, zero failures**, covering two public profile images, contribution images/PDFs and payout images/PDFs.
- The command downloaded each complete object through its configured Django storage backend, validated known file signatures and compared downloaded byte counts with Cloudinary metadata. The output ended:
  `ALL REFERENCED CLOUDINARY MEDIA WAS RETRIEVED AND SIZE-VERIFIED.`
- This confirms real-account retrieval and byte-size agreement for the 19 media assets referenced by the current local MySQL database. It does not by itself replace browser-based authorization testing of evidence views.

### GitHub Actions

- Checked the push workflow for source commit `91a58dd38c3d6b60d3b4155a84a4a422afbfe10e`, run `47702022846`.
- PostgreSQL job: success, including Django checks, migration drift check, full Django suite and production static asset build.
- MariaDB job: success, including dependency audit, Django checks, production settings/deployment checks, email backend guard, migration drift check, full Django suite and production static asset build.
- Workflow URL: https://github.com/aalphablackk/ajo/actions/runs/47702022846

### Remaining deployment gates

- Perform browser-level evidence authorization tests (owner, submitting member, payout recipient, unrelated user) for both image and PDF evidence.
- Create and validate a native MySQL backup; the previously validated Django JSON fixture is not a substitute.
- Rehearse PostgreSQL schema creation, portable data import and integrity/financial-total comparison.
- Complete Vercel Preview checks before any production cutover.

## 18. Source database engine identification and initial native export — 6 December 2026

### Confirmed environment

- Django's active connection reports:
  - Server version: `12.3.2-MariaDB`
  - `CURRENT_USER()`: `root@localhost`
  - `USER()`: `root@localhost`
  - Django backend: `django.db.backends.mysql`
  - Database: `ajo_db`
- This is expected: Django uses its shared MySQL backend to connect to both MySQL and MariaDB. The backend setting does not identify the server product. Django's current 6.1 database documentation identifies MariaDB 10.11+ support and instructs users to use the shared MySQL backend.
- The XAMPP client tools report MariaDB 10.4.32, while the separate MySQL Server installation provides a MySQL `mysqldump` 8.4.9 executable. These are client/backup tools, not proof of which database server is running.

### Initial native export

- Used MySQL `mysqldump` 8.4.9 against the active MariaDB 12.3.2 source with `--column-statistics=0`, `--single-transaction`, `--routines`, `--triggers`, `--events`, `--hex-blob`, `--no-tablespaces` and UTF-8 configuration.
- Command exit code: `0`.
- Created local, untracked artifact: `deployment-backups/ajocircle-mysql-full-20261206.sql`.
- Initial structural check: 154,008 bytes, 32 `CREATE TABLE` statements and 27 `INSERT INTO` statements. This is a basic file check, not yet a restore test or proof that all routines were captured.
- `SHOW EVENTS FROM ajo_db` returned no events; `SHOW TRIGGERS FROM ajo_db` returned no triggers.
- The initial `SHOW PROCEDURE STATUS` and `SHOW FUNCTION STATUS` checks were not filtered to `ajo_db`; their reported totals of 29 and 22 are server-wide and must not be attributed to this application schema.

### Required backup follow-up

- Run schema-scoped routine checks using `WHERE Db = DATABASE()` and compare routine names with the SQL dump. Confirm table storage engines before relying on `--single-transaction` consistency.
- Treat the existing dump as provisional until routines are accounted for and a separate-database restore test is completed.
- Do not use the older XAMPP 10.4.32 client against MariaDB 12.3.2 without compatibility validation.

## 19. MariaDB backup contents and storage-engine audit — 7 December 2026

### Database-object inventory (operator-reported)

- Active source server confirmed as MariaDB 12.3.2; schema is `ajo_db`.
- `information_schema.TABLES` reports 32 tables, all using InnoDB.
- `SHOW PROCEDURE STATUS WHERE Db = DATABASE()`: zero schema-scoped stored procedures.
- `SHOW FUNCTION STATUS WHERE Db = DATABASE()`: zero schema-scoped stored functions.
- `SHOW TRIGGERS FROM ajo_db`: zero triggers.
- `SHOW EVENTS FROM ajo_db`: zero scheduled events.
- Therefore, the earlier server-wide procedure/function counts were unrelated to the AjoCircle schema and must not be included in the application's backup inventory.
- All tables being InnoDB makes `--single-transaction` an appropriate consistent-read option for the live-table portion of the dump, provided no concurrent DDL is performed during the backup.

### Existing native SQL export

- Backup utility: MySQL `mysqldump` 8.4.9 connected to the MariaDB 12.3.2 server.
- The command included `--column-statistics=0 --single-transaction --routines --triggers --events --hex-blob --no-tablespaces --default-character-set=utf8mb4`.
- Operator-reported exit code: `0`.
- SQL file: `deployment-backups/ajocircle-mysql-full-20261206.sql`; 154,008 bytes; 32 `CREATE TABLE` and 27 `INSERT INTO` statements.
- `findstr` found no `CREATE PROCEDURE`, `CREATE FUNCTION` or `CREATE DEFINER` statements, consistent with the schema-scoped inventory. No triggers or events exist in this schema.
- The utility emitted a terminology-mode warning while requesting event metadata, but it completed with exit code zero; the source schema has no events.
- The file passed basic structural checks. It has **not yet passed an isolated restore test**. Treat it as a provisional native backup until restored successfully into a separate scratch database and checked.

### Next gate

- Locate a current MariaDB 12.3-compatible client/server utility or confirm the installed MySQL 8.4 client can connect to the MariaDB server.
- Restore the SQL file into a new, separate scratch database (never overwrite `ajo_db`) and compare restored table count and representative row counts.
- Keep the source database unchanged. Do not start PostgreSQL import or cutover until the restore rehearsal succeeds.

## 20. Matching MariaDB 12.3 client located — 7 December 2026

### Client/server identification

- MariaDB server reports `@@basedir = C:\\Program Files\\MariaDB 12.3\\`, `@@datadir = C:\\Program Files\\MariaDB 12.3\\data\\`, product comment `MariaDB Server`, and server collation `utf8mb4_uca1400_ai_ci`.
- Matching backup executable: `C:\\Program Files\\MariaDB 12.3\\bin\\mariadb-dump.exe`.
- Matching command-line client: `C:\\Program Files\\MariaDB 12.3\\bin\\mariadb.exe`.
- Separate MySQL 8.4.9 client/server tools and XAMPP MariaDB 10.4.32 tools are also installed; they must not be confused with the active MariaDB 12.3.2 server.
- Runbook updated to use the matching MariaDB 12.3 backup executable and a new backup filename, preserving the earlier provisional SQL export.

### Next operator action

Create `deployment-backups/ajocircle-mariadb-full-20261207.sql` using the absolute path and password prompt in the deployment runbook. Check exit code and file structure. Then create a separate scratch database and restore that dump with the matching `mariadb.exe` client. Never overwrite or restore into the live `ajo_db` source.
## 21. Fresh MariaDB-native backup created — 7 December 2026

### Operator-reported export

- Used the server-matched MariaDB 12.3 client: `C:\Program Files\MariaDB 12.3\bin\mariadb-dump.exe`.
- Dumped `ajo_db` to the new file `deployment-backups/ajocircle-mariadb-full-20261207.sql`, using `--single-transaction --routines --triggers --events --hex-blob --no-tablespaces --default-character-set=utf8mb4`.
- The operator reports exit code `0`.
- Structural validation: file exists, 157,723 bytes, 32 `CREATE TABLE` statements, 27 `INSERT INTO` statements.
- All 32 source tables were previously confirmed InnoDB; no schema-scoped routines, functions, triggers or events exist.
- MariaDB client emitted: `WARNING: option --ssl-verify-server-cert is disabled, because of an insecure passwordless login.` This is a client TLS server-certificate-verification warning, not a dump error. The command exited zero; still, do not use this local connection pattern as a template for remote/production database connections. For remote backups, require TLS with trusted CA and server certificate verification, and use a dedicated least-privilege backup account with secure authentication.
- The dump has passed structural checks but has not yet passed an isolated restore test. It remains provisional until restored to a separate scratch database and compared.

### Next gate

- Inspect the dump for a `USE` statement or `CREATE DATABASE` directive before restoring; the restore must not be able to switch into the live `ajo_db` schema.
- Create `ajo_db_restore_test_20261207` separately, restore only into that scratch schema, and compare table names/counts and representative row counts with the source.
- Never run a restore against the live `ajo_db` database.
## 22. Clarified direct MariaDB export → PostgreSQL import workflow — 7 December 2026

### Agreed migration approach

- The native MariaDB SQL export is retained as the source-database disaster-recovery backup.
- The PostgreSQL data-transfer artifact is a portable Django JSON fixture generated while Django is connected to the source MariaDB database. The fixture is loaded only after Django migrations create the target PostgreSQL schema.
- Do not feed the MariaDB-native SQL dump directly into PostgreSQL `psql`; it is not a cross-engine portable SQL format.
- A scratch MariaDB restore test remains a recommended backup/restore confidence check before relying on the dump for disaster recovery and before final production cutover. It is not a prerequisite to beginning an isolated PostgreSQL migration rehearsal as long as the live `ajo_db` remains unchanged and the native backup is retained.
- The runbook now gives a Windows UTF-8 `dumpdata` command excluding content types, permissions, admin log entries and sessions, followed by JSON validation. It then instructs the operator to point local Django to the PostgreSQL direct URL, run migrations, create the database cache table and `loaddata` the fixture.

### Safety boundaries

- Keep the source MariaDB database unchanged during the rehearsal.
- Preserve primary keys and relationships; do not edit financial values to make imports pass.
- Keep profile/evidence filenames in the fixture unchanged; Cloudinary objects have already been retrieved and size-verified from the source environment.
- Compare users, memberships, groups, cycles, rounds, contributions, payouts, evidence references, audit/review history, notifications and financial totals before considering cutover.
- Do not switch production traffic or allow both databases to accept independent writes until PostgreSQL has passed the complete validation and a cutover plan is approved.
## 23. PostgreSQL schema creation and initial fixture import — 7 December 2026

### Operator-reported target database result

- Confirmed the active Django database engine was `django.db.backends.postgresql` before migration.
- `python manage.py check`: passed with no issues.
- `python manage.py migrate --noinput`: all migrations for `accounts`, `admin`, `auth`, `contenttypes`, `groups` and `sessions` applied successfully.
- `python manage.py createcachetable django_cache`: completed without error.
- `python manage.py loaddata deployment-backups\\ajocircle-data.json`: Django reported **565 objects installed** from one fixture.
- Post-import `python manage.py check`: passed.
- `python manage.py makemigrations --check --dry-run`: reported `No changes detected`.
- These results establish that the schema was created and 565 serialized objects were accepted by PostgreSQL. They do not alone prove that the target data matches the source fixture field-for-field or that the application workflows work against PostgreSQL.

### Read-only fixture reconciliation added

- Added `accounts/management/commands/verify_migration_fixture.py`.
- It deserializes the same UTF-8 JSON fixture, checks primary-key sets for every model represented, compares each concrete field value and each serialized many-to-many relation, and reports missing/unexpected records and mismatches.
- The command performs no inserts, updates or deletes. It is intended to run with Django connected to the PostgreSQL target immediately after fixture loading.
- Added `accounts/test_migration_fixture_verification.py` covering exact match, field mismatch, missing row, unexpected row, many-to-many mismatch and empty fixture cases.
- Updated `docs/VERCEL_DEPLOYMENT_RUNBOOK.md` to make fixture reconciliation a required post-import gate.

### Current migration position

- PostgreSQL schema and first data fixture load have completed on the operator's workstation.
- Field-by-field fixture reconciliation, complete Django tests against the imported PostgreSQL data, key financial-total checks and browser workflows remain pending.
- Source MariaDB `ajo_db` remains unchanged and is still the source of truth. Do not cut over production traffic or permit independent writes to both databases.
## 24. PostgreSQL reconciliation review and verifier-test correction — 7 December 2026

### Operator-reported results

- `python manage.py test accounts.test_migration_fixture_verification`: six tests were discovered; the nominal matching-fixture test errored because `date_joined` and `updated_at` values on the newly created in-memory test user did not match values read back from the test database. Other tests intentionally reported expected mismatches for their negative cases.
- `python manage.py verify_migration_fixture deployment-backups\\ajocircle-data.json`: 565 objects across 22 models were compared. Every model's fixture/target object counts matched; one field-level difference was reported: `accounts.User pk=1`, field `last_login`. All other checked fields and serialized many-to-many relationships matched.
- The reported `last_login` difference must be investigated by comparing its exact fixture value with the PostgreSQL value, and then, if needed, with the current MariaDB source value. Do not silently exclude the field or overwrite it without determining which snapshot should be authoritative.

### Test correction

- Updated `accounts/test_migration_fixture_verification.py` to call `refresh_from_db()` after creating its test user, so the passing case serializes database-round-tripped field values rather than transient in-memory timestamp values.
- This correction is committed; focused tests and CI need to be rerun. It does not change verifier comparison rules or relax checks on business/financial fields.

### Deployment decision

- A Vercel Preview build can be prepared separately, but do not perform production cutover yet. First rerun the corrected verifier tests and resolve the one real `last_login` discrepancy. Then execute the full Django suite and PostgreSQL application smoke tests.

## 25. PostgreSQL fixture precision, login metadata and dependency split — 7 December 2026

### CI review

- The latest push run before this correction was run #136 on commit `ed5c465`.
- Both database jobs completed dependency installation, Django system checks and migration-drift checks; both failed at their full Django test-suite step. The CI run therefore does not provide a green merge gate.
- The verifier test exposed a fixture precision defect: Django's JSON serializer preserves DateTimeField values to milliseconds, whereas MariaDB/PostgreSQL can retain additional microsecond precision. Calling `refresh_from_db()` does not remove that representational difference.
- The verifier now compares DateTimeField values at the precision represented in the fixture. A real difference beyond that precision remains detectable and is covered by a regression test. The branch CI must rerun before merge.

### Login timestamp distinction

- The PostgreSQL fixture check found a difference in `accounts.User pk=1 last_login`; all model counts matched and no other field or many-to-many mismatch was reported in the operator's prior run.
- `last_login` is Django authentication metadata recording the last successful sign-in. It is not the password hash, login credential, user activation flag or authorization state. A successful login against the PostgreSQL rehearsal database can update this timestamp after the MariaDB fixture was exported.
- The verifier now supports a repeated, explicitly named `--ignore-field APP_LABEL.MODEL.FIELD` option for a confirmed, non-primary concrete field that legitimately changes after export. It validates the model and field, reports each ignored field, and still checks primary keys, all other concrete fields and many-to-many relations. It does not ignore `last_login` by default.
- The runbook instructs the operator to compare source and target values first and to use `--ignore-field accounts.User.last_login` only when the target value is confirmed to have changed due to a post-export rehearsal login. No timestamp or account record is overwritten.

### Dependency separation for Vercel

- Removed `mysqlclient` from root `requirements.txt`, which is the runtime dependency file Vercel installs for the PostgreSQL deployment.
- Added `requirements-mariadb.txt`, which includes the root requirements and adds `mysqlclient` for local development against MariaDB.
- Updated CI so the MariaDB job installs and audits `requirements-mariadb.txt`, while the PostgreSQL job installs the PostgreSQL-only `requirements.txt` and no longer installs MariaDB system headers.
- Updated the deployment runbook with the correct local install command and the production/runtime dependency boundary. Django's MySQL backend remains available for local use when the optional MariaDB requirements are installed.

### Release decision

- No merge was performed. PR #7 had already been merged on 6 December 2026; the subsequent 44 commits on this feature branch contain the Vercel, Cloudinary, PostgreSQL rehearsal and deployment work and are not yet merged.
- The previous `ed5c465` CI run is red. The new commit's MariaDB and PostgreSQL suites must both pass before a new PR is merged.
- The imported PostgreSQL rehearsal still needs the full user/workflow/financial-total/browser validation described above. Production cutover remains blocked until those checks and a backup restore rehearsal are complete. A Vercel Preview can be used for controlled staging validation with a non-production database and restricted email delivery.
