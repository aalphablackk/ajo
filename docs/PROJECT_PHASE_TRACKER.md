# AjoCircle — Master Phase Tracker

Last updated: 2026-12-05
Authorized branch: `feature/functional-audit-ui-ux-polish`

| Phase | Status | Evidence / acceptance remaining |
|---|---|---|
| Initial functional/security audit baseline | In progress | Baseline source audit exists; complete route/object permission matrix and remaining source review. |
| Reporting performance optimization | Verified (user-reported) | Batched implementation and query-growth test present; user reports 628/628 full suite and 38/38 focused tests passed. Exact query counts not separately recorded. |
| Dashboard action performance | Implemented; verification pending | Overdue participants/submission totals and active-cycle round progression are batched. Regression tests cover threshold, daily exclusion, participant eligibility, future next-round gate and query-count stability from one to five cycles. Run focused tests and full suite locally; capture actual query counts. |
| Historical import performance and validation | Not started | Batch payout/contribution lookups; validate date/amount rules, transactions, duplicate prevention, permissions and audit trail. |
| Group workspace and payout funding performance | Not started | Inspect per-round funding summary calls; batch where justified and add query-growth tests. |
| Notification and email reliability | In progress | Reminder behaviour exists; synchronous best-effort email path needs failure visibility, retry/outbox assessment and deployment scheduler verification. |
| Financial invariants and concurrency | Not started | Verify contribution, payout, round progression, membership and cycle mutations; transaction/locking tests against production DB. |
| Security and authorization | In progress | Cycle visibility fixes and evidence access controls exist; full route/role/object-scope matrix, upload validation and deployment settings remain. |
| UI/UX consistency and responsive behaviour | In progress | Guided landing page exists; remaining templates, mobile layouts and authenticated/anonymous browser checks pending. |
| Accessibility | Not started | Keyboard/focus, labels, contrast, reduced motion and screen-reader review. |
| End-to-end workflow verification | Not started | Registration through completed cycle; optional existing-Ajo onboarding; disputes/re-submissions and round progression. |
| Production readiness | Not started | Persistent private media, backup/restore, static assets, SMTP, scheduler, monitoring, CI and staging validation. |
| Final acceptance and release review | Not started | All acceptance gates, tests, documentation and staging/browser checks must pass. |

## Current verified test evidence
The following were reported by the user as executed locally at the 2026-12-05 checkpoint:
- `python manage.py test groups.tests.ContributionServiceTests` — 38 passed.
- `python manage.py test` — 628 passed.
- `python manage.py check` — no issues.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `git diff --check` — clean.
- Local working tree was clean and branch synchronized with origin at that checkpoint.

These results apply to the user's reported checkout at that time. Re-run relevant checks after subsequent code changes. Remote documentation-only commits have not been locally tested in this session.

## Immediate next milestone
Dashboard query batching — local verification:
1. Pull the latest feature branch with fast-forward-only.
2. Run `python manage.py test accounts.test_dashboard_actions`.
3. If focused tests pass, run `python manage.py test`.
4. Run `python manage.py check`, `python manage.py makemigrations --check --dry-run` and `git diff --check`.
5. Record the query-count test's actual baseline/expanded output if available; then update this tracker, audit and worklog with verified evidence.
