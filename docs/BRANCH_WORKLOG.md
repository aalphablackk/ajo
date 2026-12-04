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

**Important:** The Dashboard badge implementation and its two regression tests have just been added to this branch and have not yet been run in the developer's local environment. Re-run focused dashboard/account tests and the full suite after pulling. Do not treat the previous 517-test result as verification of the latest branch head.

## Remaining work before merge

1. Pull the latest `feature/contribution-workflow-hardening` branch and inspect the Dashboard and My Groups badges.
2. Run the new Dashboard attention tests and the relevant My Groups notification test.
3. Run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and the complete test suite.
4. Run `git diff --check`.
5. Complete manual browser checks at phone, tablet, laptop and desktop widths, including navigation, forms, loading states, dashboard cards and group workflows.
6. Verify email verification, password reset and group notification delivery against a real test SMTP provider; verify logo rendering in representative email clients.
7. Verify production HTTPS, allowed hosts, proxy trust, shared cache and cache-table setup.
8. Complete the end-to-end audit of group membership, cycle/round progression, existing-Ajo migration, contributions, payout dispute/replacement, reports, authorization and historical data.
9. Resolve any remaining defects, update this work log with actual latest test output, and only then request final PR review/merge.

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
