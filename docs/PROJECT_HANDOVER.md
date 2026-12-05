# AjoCircle — Project Handover

Last updated: 2026-12-05

## Product and architecture
AjoCircle is a Nigerian-first digital rotational savings record-keeping platform. It helps groups organise memberships, cycles, contribution rounds, contribution evidence/reviews, manual payouts, historical records, notifications and reports. Group members transfer money directly; AjoCircle does not receive or hold group funds.

- Repository: https://github.com/aalphablackk/ajo
- Local Windows checkout: `C:\ajo`
- Framework: Django / Python
- Local database: MySQL
- Branch for all ongoing work: `feature/functional-audit-ui-ux-polish`
- Protected branches: never switch to, commit to, merge into, or push to `master` or `main`.

## Latest inspected repository checkpoint
- Last confirmed commit before documentation updates: `c3a50ccd3e60eba40d91389633290ef045817756`.
- Documentation commits on the authorized branch:
  - `e65d64a96dcbd28c1ad010373d71944c1e215c34` — record reporting verification and dashboard source audit.
  - `e4707e7a00a8098e39a1f3193f906b6b7072f532` — close reporting verification and document dashboard performance findings.
  - `751661ee0878e585dbb55f0516f9d8f87e41dda8` — create central project handover.
  - `4a5728876a2b1cb0bf49f9b011b0e6cbcc90d92b` — create master phase tracker.
  - `9bee8501637bfb46631e5e44326489a8e4e080d2` — record documentation continuity updates.
- Latest inspected branch name: `feature/functional-audit-ui-ux-polish`.
- Latest GitHub documentation commit: `9bee8501637bfb46631e5e44326489a8e4e080d2`. A fresh local `git status` and `git log` have not been run in this session. Pull with fast-forward-only and verify before continuing.

## Current implementation status
### Verified by user's local test report
Reporting performance optimization in `groups/reports.py`:
- Batched active-round data loading and contribution totals.
- Batched owner round and member contribution aggregates.
- Batched payout-round existence lookup.
- Regression test: `test_owner_report_query_count_does_not_grow_with_approved_members`.
- User-reported focused tests: `python manage.py test groups.tests.ContributionServiceTests` — 38 passed.
- User-reported full suite: `python manage.py test` — 628 passed.
- User-reported `python manage.py check` — clean.
- User-reported `python manage.py makemigrations --check --dry-run` — no changes.
- User-reported `git diff --check` — clean and working tree clean at that checkpoint.
- Actual before/after query counts were not emitted; do not claim a numerical reduction.

### Dashboard batching verified by user-reported local results
Dashboard action aggregation in `accounts/dashboard_actions.py`:
- Overdue platform rounds are loaded in one query; approved active participants across those cycles are loaded in one query; pending/verified submission totals are grouped by round and participant in one aggregate query.
- Daily cycles remain excluded and the three-day overdue cutoff is retained.
- Active owner cycles are loaded once; active/upcoming platform rounds for those cycles are loaded once with participant/user relations.
- Added regression tests for overdue threshold, daily exclusion, participant eligibility, future next-round gate and query-count stability as active cycles increase from one to five.
- User ran `python manage.py test accounts.test_dashboard_actions`: 18 passed in 4.051s.
- User ran `python manage.py test`: 632 passed in 192.721s.
- `python manage.py check`: clean; `python manage.py makemigrations --check --dry-run`: no changes; `git diff --check`: clean.
- User confirmed the working tree is clean and branch is synchronized with origin.
- Query-growth assertion passed, but exact SQL query totals were not printed. This is user-reported local test evidence, not CI, browser, load or production verification.

### Other outstanding audit areas
### Historical import batching implemented; verification pending
- groups/views.py now batches historical payout and contribution loading for the workspace, reuses participant select choices across forms, and batches review-readiness checks.
- groups/services.py now rejects future historical payout/contribution dates consistently with the forms and correction services.
- Added GET and POST query-growth tests comparing one and five historical rounds, plus future-date service tests.
- Local focused/full test execution is pending. Do not mark this slice verified until the user supplies results.

### Other outstanding audit areas
- Group workspace payout tab: funding summary calculated separately for each displayed round.
- Notification email: synchronous best-effort send after commit; no durable retry/outbox or delivery state.
- Production private media persistence, backups and serving strategy.
- CDN integrity/self-hosting decision; production static configuration.
- No GitHub Actions workflow was found in the earlier source review.
- Complete route/object authorization matrix and financial invariant/concurrency review.
- Remaining templates, JavaScript, responsive and accessibility QA.
- End-to-end browser and staging verification.

## Key business-rule constraints
- Do not change contribution or payout financial semantics without explicit approval.
- Preserve contribution status handling, historical confirmation/review rules, permissions, round eligibility, payout transitions and idempotency.
- Dashboard overdue calculations include pending and verified submissions; rejected submissions do not reduce outstanding amounts.
- Dashboard overdue reminders use the existing three-day threshold; daily cycles are intentionally excluded from overdue follow-ups.
- Dashboard action aggregation is read-only.
- Historical detailed import is optional; users can start tracking without importing full history.
- AjoCircle records activity; group-to-group transfers occur outside the platform.

## Required documentation
Maintain these documents on the authorized branch:
- `docs/PROJECT_HANDOVER.md` — this document.
- `docs/PROJECT_PHASE_TRACKER.md` — phase acceptance and status.
- `docs/FUNCTIONAL_UX_SECURITY_AUDIT.md` — findings and risks.
- `docs/FUNCTIONAL_UX_POLISH_WORKLOG.md` — chronological work and verification.

Never mark code complete solely because it was written. Distinguish source-reviewed, implemented, user-tested, CI-tested, browser-tested and production-verified.

## Safe continuation procedure
1. Run `git branch --show-current`, `git status`, and `git log -5 --oneline`.
2. Confirm branch is exactly `feature/functional-audit-ui-ux-polish`.
3. Run `git pull --ff-only origin feature/functional-audit-ui-ux-polish`.
4. Read this handover, phase tracker, audit and worklog before editing.
5. Inspect actual current code and tests; do not assume this document replaces repository inspection.
6. Implement one bounded change at a time, add meaningful regression tests, run focused tests, then the full suite for major milestones.
7. Update all relevant documentation and keep changes on this branch.
8. Push only to `origin feature/functional-audit-ui-ux-polish`. Do not merge.

## Exact next actions
1. Pull the latest feature branch with fast-forward-only.
2. Run `python manage.py test groups.tests.HistoricalContributionServiceTests groups.tests.HistoricalPayoutServiceTests groups.tests.HistoricalImportViewQueryGrowthTests`.
3. If focused tests pass, run `python manage.py test`, `python manage.py check`, `python manage.py makemigrations --check --dry-run` and `git diff --check`.
4. If query-growth tests fail, inspect SQL and form rendering before changing assertions; capture one-round/five-round counts.
5. After verification, audit and batch the group workspace payout funding-summary path.
6. Continue authorization, financial invariants, notification reliability, UI/accessibility and production readiness checks.
