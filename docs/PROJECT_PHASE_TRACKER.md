# AjoCircle — Master Phase Tracker

Last updated: 2026-12-05
Authorized branch: `feature/functional-audit-ui-ux-polish`

| Phase | Status | Evidence / acceptance remaining |
|---|---|---|
| Initial functional/security audit baseline | In progress | Baseline source audit exists; complete route/object permission matrix and remaining source review. |
| Reporting performance optimization | Verified (user-reported) | Batched implementation and query-growth test present; user reports 628/628 full suite and 38/38 focused tests passed. Exact query counts not separately recorded. |
| Dashboard action performance | Verified (user-reported) | 18/18 focused dashboard tests and 632/632 full-suite tests passed locally; Django check, migration drift check and diff check clean; working tree clean and branch synchronized. Query-growth assertion passed, but exact SQL query totals were not printed. |
| Historical import performance and validation | Implemented; verification pending | Historical workspace payout/contribution lookups and review-readiness checks are batched; participant select choices are reused. Record services now reject future dates consistently with forms/correction services. Added GET/POST query-growth and future-date regression tests. Run focused tests and full suite locally. |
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
Historical import batching — local verification:
1. Pull the latest feature branch with fast-forward-only.
2. Run `python manage.py test groups.tests.HistoricalContributionServiceTests groups.tests.HistoricalPayoutServiceTests groups.tests.HistoricalImportViewQueryGrowthTests`.
3. If focused tests pass, run `python manage.py test`.
4. Run `python manage.py check`, `python manage.py makemigrations --check --dry-run` and `git diff --check`.
5. If query-growth tests fail, inspect captured SQL and response rendering before changing thresholds. Do not weaken the assertions without a documented reason.
6. Record the actual one-round/five-round query counts from the failure or a temporary diagnostic if available, then update this tracker, audit and worklog.


## Dashboard action performance verification — 2026-12-05

User-reported local verification on the authorized feature branch:
- `python manage.py test accounts.test_dashboard_actions` — 18 tests passed in 4.051s.
- `python manage.py test` — 632 tests passed in 192.721s.
- `python manage.py check` — no issues.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `git diff --check` — clean.
- `git status` — clean working tree; branch up to date with origin.
- Query-growth regression is included in the focused and full test runs. The supplied output does not print exact query counts, so no numeric query reduction is claimed.
- Local test output was supplied by the user; it was not independently executed by this remote repository workflow.


## Historical import batching — implementation checkpoint (verification pending)

- `groups/views.py` now preloads historical payouts and contributions for the workspace and indexes them by round instead of issuing repeated per-round lookups.
- Historical contribution participant choices are evaluated once and reused across round and contribution forms.
- The review-readiness POST path now loads completed rounds and active participants once, fetches recorded round/participant pairs once, and compares them in memory. It also loads payout round IDs in one query while preserving the previous all-payout count semantics.
- `groups/services.py` now rejects future historical payout and contribution dates at the service boundary, matching the existing form and correction-service rules.
- Added tests for future-date service rejection and query-count stability when the historical workspace/review gate grows from one to five rounds.
- All implementation and test commits are on `feature/functional-audit-ui-ux-polish`. Local execution is pending; do not mark verified until the user runs the focused tests and full suite.
