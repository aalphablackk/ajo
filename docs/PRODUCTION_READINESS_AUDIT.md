# AjoCircle Production Readiness Audit

- Review date: 2026-12-06
- Repository: `aalphablackk/ajo`
- Authorized branch: `feature/functional-audit-ui-ux-polish`
- Scope: current branch source inspection and production-readiness hardening
- Important limitation: this is not a live deployment, penetration test, browser walkthrough, SMTP delivery test, backup/restore test, or production database verification.

## Current regression evidence

The project owner reports that, before this audit's latest changes:

- MariaDB concurrency module: 5/5 passed.
- Full Django suite: 653/653 passed.
- `python manage.py check`: clean.
- `python manage.py makemigrations --check --dry-run`: no changes.
- `git diff --check`: clean.

These are owner-reported local results for the earlier tested commit. The changes in this audit have not yet been run locally or by GitHub Actions.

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

### 2. Explicit persistent private-evidence storage configuration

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

5. **Execute CI successfully.** The workflow exists but has not yet produced a verified run. Confirm all jobs pass on the current feature branch and on the eventual release pull request. Resolve any CI-only MariaDB, dependency or static-manifest failures.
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

**Not yet approved for production.** The application has a substantial automated regression baseline and several production safeguards, but persistent storage, deployment configuration, CI execution, live email, scheduled reminders, backup/restore, browser acceptance and operational monitoring still need evidence.
