# AjoCircle — Project Handover

Last updated: 2026-12-06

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
### Historical import batching verified by user-reported local results
- groups/views.py now batches historical payout and contribution loading for the workspace, reuses participant select choices across forms, and batches review-readiness checks.
- groups/services.py now rejects future historical payout/contribution dates consistently with the forms and correction services.
- Added GET and POST query-growth tests comparing one and five historical rounds, plus future-date service tests.
- User ran the focused historical test set: 20 passed in 3.956s; full suite: 636 passed in 369.172s. Django check, migration drift check and diff check were clean; working tree clean and branch synchronized.
- Query-growth tests passed, but exact SQL query counts were not printed. This is local test evidence, not browser, MySQL concurrency or production verification.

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

## Exact next actions — payout optimization plus complete lifecycle assurance
1. Audit and optimize group workspace payout funding-summary queries, with regression coverage and no changes to financial semantics.
2. Treat full end-to-end operational verification as a release-critical workstream running alongside every remaining phase.
3. Create a lifecycle acceptance matrix that traces new-user registration through group creation, membership, cycle setup, round generation, contribution collection/review/re-submission, payout evidence/recipient confirmation/dispute resolution, progression through every round and final cycle completion.
4. Add integration tests that execute the entire lifecycle across multiple rounds and assert correct state, recipient, balances, permissions, audit history, notifications and final terminal state.
5. Cover optional existing-Ajo start-tracking and basic migration paths; do not force detailed history import.
6. Test critical state transitions and retries for idempotency, transaction safety and concurrency on MySQL; especially contribution verification, payout recording/confirmation, disputes and round advancement.
7. Perform owner/member/recipient browser walkthroughs at mobile, tablet and desktop sizes; verify email delivery and scheduled reminders in staging.
8. Re-run the full suite and system/migration/diff checks after code changes. Maintain a release-blocker list and do not claim 100% operational readiness until every lifecycle and production gate has verifiable evidence.


## Required end-to-end operational outcome

The acceptance target is not merely that each page or service works independently. AjoCircle must work as one complete group-savings lifecycle: a user registers, creates a group, brings members in, configures and activates a cycle, and the platform correctly manages every round through contributions, evidence review, payout recording, recipient confirmation or dispute resolution, progression and final completion. Every round must have the right participants, dates, recipient, status and balances. The final round must close the cycle without creating an invalid next round. All state changes must respect role permissions, be transaction-safe and idempotent, retain audit history and produce the expected notifications.

The lifecycle must be demonstrated through automated integration tests, real MySQL transaction/concurrency tests, role-based browser walkthroughs and staging checks for email/scheduler/media. The 636 passing Django tests are strong regression evidence, but they do not alone prove the complete workflow is 100% operational. Do not make that claim or approve release until the full acceptance matrix is passed and documented. Existing-Ajo start-tracking/basic migration must also work; detailed historical import stays optional.


### Latest implementation checkpoint — payout workspace batching

The payout workspace funding-summary N+1 hotspot has been addressed on the authorized feature branch. Service aggregation is grouped by cycle and round/status; the existing single-round API remains. The view batches summaries and prefetches ordered payout attempts and review events. A one-versus-five-round query-growth test asserts the funding totals. Commits: `955af93`, `265cd0b`, `da11b5e`. Local verification is still pending; do not treat the slice as complete until the focused test, full suite, system/migration/diff checks pass.


### Test runtime optimization checkpoint

The user's latest full-suite baseline is 637 tests in 532.773 seconds. Shared test fixtures in `GroupTestBase` and `ContributionServiceTests` have been moved from per-test `setUp()` into Django `setUpTestData()` to avoid recreating the same users/group/cycle/round/payment destination for every method. Per-test login remains. No tests were removed and production code was not changed. Run focused and full tests and compare actual duration before marking this optimization verified.
### Test runtime optimization — verified results and next diagnostic

The user has verified the shared-fixture optimization locally on feature/functional-audit-ui-ux-polish:
- 276 focused group/contribution/payout/round-progression tests passed in 64.943s.
- Full suite: 637/637 passed in 222.105s, down from the comparable 637-test baseline of 532.773s (58.3% faster on that machine).
- Django check, migration drift check and git diff --check passed; working tree was clean and branch synchronized.
- No tests were removed, skipped or weakened; no production runtime code changed.

The optional parallel test run failed before test execution while Django attempted to clone the MySQL test database; Windows reported FileNotFoundError: [WinError 2] for the MySQL clone executable. Keep serial execution as the verified configuration until the executable/PATH issue is fixed.

An opt-in per-test profiling runner now exists at config/test_runner.py (commit 09ea282). It prints the 20 slowest test classes and 30 slowest methods. It has not yet been run locally. Next command:
python manage.py test --testrunner=config.test_runner.ProfilingDiscoverRunner

Use the resulting measurements to choose the next bottleneck. Current verified full-suite baseline: 222.105s.


### Test-suite profiling follow-up — shared API and dashboard fixtures

- Latest user-reported serial profile: 637 tests passed in 241.871s. The 20 slowest test classes were led by `PayoutFundingServiceTests` (23.54s), `ContributionServiceTests` (22.61s), `PayoutApiWorkflowTests` (22.51s), and `PayoutReviewServiceTests` (21.83s). The slowest individual method was `DashboardActionCentreTests.test_dashboard_renders_action_centre_for_real_pending_work` (3.92s).
- Source inspection found repeat fixture construction in `ContributionApiWorkflowTests.setUp()` (three users, group, memberships, cycle, participants, round and payment details) and `DashboardActionCentreTests.setUp()` (three users and workflow records). These are shared baseline fixtures; per-test writes remain isolated by Django `TestCase`/`APITestCase` transactions.
- Changed both fixture builders to `setUpTestData()` so the baseline records are created once per class. Made the API test data helper static so it can be called from class-level setup. Test methods, assertions, API requests, permissions and production code were not changed.
- Commits: `c16a948` (`api/tests.py`) and `64cff82` (`accounts/test_dashboard_actions.py`).
- Verification is pending. Re-run the focused API and dashboard tests, then the full serial suite and standard checks. Compare profiler output with the 241.871s baseline; do not claim an improvement until locally measured.


### Verified profiling result — API and dashboard shared fixtures

- User-reported focused verification: `python manage.py test api.tests.PayoutApiWorkflowTests accounts.test_dashboard_actions.DashboardActionCentreTests` — 34 tests passed in 5.575s.
- User-reported full serial profile: `python manage.py test --testrunner=config.test_runner.ProfilingDiscoverRunner` — all 637 tests passed in 141.768s.
- Compared with the immediately preceding profiled run (637 tests, 241.871s), this run was 100.103s faster (41.4%). Compared with the earlier 532.773s full-suite baseline, it was 391.005s faster (73.4%). Timings are environment-dependent; preserve the same serial MySQL test path for meaningful comparisons.
- Standard checks reported clean: `python manage.py check`; `python manage.py makemigrations --check --dry-run` (no changes); `git diff --check`; clean working tree on `feature/functional-audit-ui-ux-polish`.
- Updated profile leaders: `PayoutFundingServiceTests` 21.23s/56 tests; `RoundProgressionNotificationTests` 12.51s/40; `RoundProgressionEndpointTests` 12.13s/40; `RoundAdvancementServiceTests` 11.01s/44; `PayoutReviewServiceTests` 10.46s/48. Slowest individual method was `NotificationCentreTests.test_notification_list_shows_only_current_users_notifications` at 1.26s. No single remaining test method dominates the suite; avoid speculative fixture or production-code changes without a measured cause.
- The shared API and dashboard fixture optimization is now locally verified. No tests were removed, skipped, or weakened, and no production code was changed for this optimization.


## Lifecycle acceptance handover — 2026-12-05

Current branch source has been mapped in `docs/END_TO_END_LIFECYCLE_AUDIT.md`. The main owner/member/recipient workflow components are present and covered by multiple focused test classes, but a single connected multi-round, multi-actor lifecycle integration test has not yet been identified in the inspected test index. Treat full lifecycle acceptance as open.

**Do not overlook this product decision:** current `advance_round` behaviour intentionally allows underfunded round advancement, keeps contribution collection open on an underfunded completed round, and completes the cycle after the final scheduled round even if payout settlement remains open. Existing tests explicitly enforce this. Confirm whether the product distinguishes “rotation completed” from “financially settled” before changing the service or redefining acceptance.

Still requiring evidence: connected lifecycle integration tests and negative/retry paths; MySQL concurrency; browser walkthroughs for owner/member/recipient at responsive widths; staging SMTP and scheduled reminder execution; private evidence access and operational failure recovery. Notification email exceptions are logged after commit but durable retry/outbox was not identified in the inspected code path.

Next implementation slice: create the multi-round lifecycle integration test harness on `feature/functional-audit-ui-ux-polish`, document results, run the focused and full serial MySQL test suite locally, and keep production readiness blocked until external verification is complete. Never switch to or push to `master`/`main` without explicit authorization.


## Contribution arrears gate — 2026-12-05

**Policy confirmed:** rounds may progress while individual members have arrears, but a member cannot submit to a later round until all earlier-round obligations in the same cycle are fully owner-verified. Pending/rejected submissions do not settle obligations; verified partial payments aggregate. This is enforced in `groups/services.py:submit_contribution`, with regression tests in `PriorRoundContributionEligibilityTests`.

Detailed historical imports with reviewed records are included; basic migration is excluded because it contains no per-member contribution amounts. Focused and full local verification are pending. Keep this item in progress until test output is supplied.


### Implementation checkpoint and verification handoff — 2026-12-05

- Service implementation: `1c3d4f6343319c296c9de574248607c505b7f4cb`.
- Eligibility regression tests: `543b7ea1f5b51a090ff4979ad6adba76c6f102b6` (with fixture-isolation and multi-round setup commits immediately preceding it).
- The live-only path avoids querying historical import state when the cycle has no historical rounds.
- Added explicit coverage for reviewed detailed historical records counting toward settlement, unpaid detailed historical rounds blocking later contributions, and basic migration not inventing contribution debt.
- Local test execution has not been performed by this assistant. Focused tests, full suite, Django system check, migration check and diff check remain pending user-side verification.
- The repository returned no push-triggered workflow runs for the service checkpoint; do not infer CI success.


### Focused-test harness correction — 2026-12-05

The first local run of `PriorRoundContributionEligibilityTests` reported 6 errors because the new test class used `self.submit()` without defining that helper after being based directly on `GroupTestBase`. This was a test-harness error; the existing 82 contribution/round-advancement tests passed in the separate run (user-reported). Added the missing helper in `groups/tests.py` (commit `ef3b6c241ab18294f01e61594415cae01a10409e`). The nine focused tests must be rerun before treating the policy implementation as verified. No claim of full-suite verification is made.


### Verification update — contribution arrears — 2026-12-05

The user has now confirmed the corrected test module compiles and the full local serial Django suite passes: 646/646. Focused arrears tests pass 9/9; contribution service and round advancement tests pass 82/82. Django system check, migration check, whitespace diff check, and clean/synced branch status also pass. This supersedes the earlier pending-verification notes for this implementation. Continue on `feature/functional-audit-ui-ux-polish`; do not switch to `master`/`main`. The broader lifecycle, MySQL concurrency, browser, staging, and production-readiness gates remain open.

## Current engineering handoff — multi-round lifecycle tests (2026-12-05)

Authorized branch: `feature/functional-audit-ui-ux-polish`.

Latest implementation adds `groups/test_lifecycle_integration.py` and `docs/MULTI_ROUND_LIFECYCLE_TEST_HARNESS.md`. The connected scenario covers a complete three-participant/three-round path, including rejected and partial contributions, owner verification, prior-round arrears checks, payout dispute and resolution, replacement payout, recipient confirmation, owner-controlled progression, final completion and audit/notification assertions. A second test checks wrong-actor and duplicate-reference rejection.

**Do not treat this slice as verified yet.** User must pull the latest branch and run:
```powershell
python -m py_compile groups\test_lifecycle_integration.py
python manage.py test groups.test_lifecycle_integration
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
git diff --check
git status --short --branch
git log -1 --oneline
```

Previously reported local baseline: 646 tests passed. Expected new total: 648 if the two integration tests are discovered and pass. MySQL concurrency, browser journeys and staging/production operations remain separate acceptance gates.

## Latest verified checkpoint — 2026-12-06

User-reported local verification on `feature/functional-audit-ui-ux-polish`, HEAD `34a4ca9`:

- New multi-round integration module: **2/2 passed**.
- Full serial Django suite: **648/648 passed** in 31.443s (35.436s including database setup/teardown).
- Python compilation, Django system check, migration drift check and `git diff --check`: all passed.
- Working tree clean and branch synchronized with origin.

The full-suite result confirms both new integration tests are included. Treat this as verified local automated testing, not as production certification. Outstanding: real MySQL concurrency and locking tests, browser role journeys and responsive-device checks, staging email/scheduler delivery, private evidence storage/access, backups and restore validation, and production monitoring/logging.


## MariaDB concurrency verification — implementation awaiting local run (2026-12-06)

Environment reported by user: MariaDB 12.3.2 via Django's MySQL backend; READ-COMMITTED; autocommit enabled; InnoDB confirmed for the group, cycle, round, contribution-submission and payout tables. Added `groups/test_mariadb_concurrency.py` with four real concurrent transaction scenarios and `docs/MARIADB_CONCURRENCY_TESTS.md`. Pull the latest authorized branch and run the focused test module before the full suite. These tests are not yet verified; the prior 648/648 full-suite result predates this module. Continue only on `feature/functional-audit-ui-ux-polish`. Remaining gaps include contribution-verification/payout races, deadlock/retry recovery, multi-process testing, browser journeys and staging/production operations.


## Latest verified engineering checkpoint — MariaDB concurrency (2026-12-06)

Authorized branch: `feature/functional-audit-ui-ux-polish`.

The user pulled through `be7042a` and reports:

- `python -m py_compile groups\\test_mariadb_concurrency.py`: passed.
- `python manage.py test groups.test_mariadb_concurrency`: **4/4 passed** in 2.826s.
- `python manage.py test --timing`: **652/652 passed** in 58.380s; 62.353s total including database setup/teardown.
- `python manage.py check`: clean.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.
- `git status --short --branch`: clean and synchronized with origin.
- `git log -1 --oneline`: `be7042a docs: record MariaDB concurrency test checkpoint`.

The four concurrent scenarios passed without skips in the configured MariaDB-backed test run: simultaneous contribution submissions cannot exceed one member's outstanding obligation; duplicate payment references are serialized; competing payout recordings do not create multiple open attempts; and concurrent round advancement does not skip a round.

This supersedes the earlier “implementation awaiting local run” note. Treat this as local automated verification, not proof of production readiness.

Next engineering slice: inspect and add a focused race test for contribution verification occurring concurrently with payout recording, without weakening financial invariants. Then investigate deadlock/lock-timeout handling, transient retry/idempotency and multi-process behaviour. Keep browser walkthroughs (owner/member/recipient on mobile/tablet/desktop), staging email/scheduler, private evidence access, backup/restore and production monitoring on the release-blocker list. Continue only on `feature/functional-audit-ui-ux-polish`; do not switch to or push to `master`/`main`.


## Follow-up concurrency test — pending local execution (2026-12-06)

A fifth MariaDB race scenario has now been added in `groups/test_mariadb_concurrency.py`: contribution verification racing with payout recording. It asserts that payout creation is permitted only if the verification transaction commits first and the payout transaction observes a fully funded round; if payout checks first, it must reject and create no payout. The verified contribution must persist in either ordering.

The previous four concurrency tests and 652-test suite were verified before this fifth test was added. The expanded test module is therefore **not yet verified**. Pull the latest branch and run:

```powershell
python -m py_compile groups\test_mariadb_concurrency.py
python manage.py test groups.test_mariadb_concurrency
python manage.py test --timing
python manage.py check
python manage.py makemigrations --check --dry-run
git diff --check
git status --short --branch
git log -1 --oneline
```

Expected discovery: five focused tests and 653 total tests, subject to actual test discovery. Continue only on `feature/functional-audit-ui-ux-polish`.


## Latest verified checkpoint — expanded MariaDB concurrency (2026-12-06)

User-reported local verification on the authorized feature branch, HEAD `a30cee6`:

- Python compilation of `groups\\test_mariadb_concurrency.py`: passed.
- Focused concurrency module: **5/5 passed** in 2.789s, all discovered, no skips shown.
- Full serial Django suite: **653/653 passed** in 41.756s; 45.578s total including DB setup/teardown.
- Django system check: clean.
- Migration drift check: no changes detected.
- `git diff --check`: clean.
- Git status: clean and synchronized with origin.

The five tested races cover contribution overpayment cap, duplicate contribution reference, concurrent payout creation, competing round advancement, and contribution verification racing with payout recording. The fifth test permits payout only if it observes committed full funding; otherwise payout must reject without creating a payout row.

This supersedes the prior pending-verification note for the fifth race. The local automated concurrency gate is now verified at 5/5, and the full suite at 653/653. Next work should assess deadlock/lock-timeout behaviour, transient retry/idempotency and multi-process traffic. Browser, staging and production operational gates remain outstanding. Continue only on `feature/functional-audit-ui-ux-polish`.


## Production-readiness continuation — 2026-12-06

The current release-gate source of truth is `docs/PRODUCTION_READINESS_AUDIT.md`. It records the source-review findings, the new MariaDB-backed CI workflow, the production `PRIVATE_MEDIA_ROOT` guard, and the remaining staging/production acceptance work.

Latest audit commits on the authorized branch:
- `6e87eedfd999d3d5da7230e180e95c5f9a500cf4` — add MariaDB-backed GitHub Actions workflow.
- `f1d420b5b540e3c2075876987fb597fb83af456c` — require explicit absolute private evidence storage path in production.
- `34711eaeafcafd62ce0f0ee59713bb549786bc51` — document persistent private evidence storage configuration.
- `2db4c498744cb6b3fe873a58bf78b475319712a5` — add production-readiness audit.

No local execution or successful CI run has yet been reported for these latest changes. Keep the branch on `feature/functional-audit-ui-ux-polish`; do not merge or deploy until the audit's P0/P1 gates have evidence.


## Production readiness — latest verification

The owner has rerun the new settings guard and workflow locally. Results: compile passed; `manage.py check` clean; migration check clean; MariaDB concurrency 5/5; full suite 653/653; collectstatic successful; `git diff --check` clean.

GitHub Actions run #6 passed the initial MariaDB CI workflow. Run #7 adds dependency vulnerability audit and production-mode Django deployment checks and is pending. The release source of truth is `docs/PRODUCTION_READINESS_AUDIT.md`.

Do not mark the phase complete or production approved until actual persistent storage, host/domain, live SMTP, scheduled reminders, backup/restore, staging user journey, monitoring and rollback have been verified. The latest repository changes remain on `feature/functional-audit-ui-ux-polish`; no merge to master/main or production deployment has been authorized.


## Production-readiness handover update — 2026-12-06

Authorized branch remains `feature/functional-audit-ui-ux-polish`. Do not switch to or merge into `master`/`main` without explicit authorization.

The owner reports the pre-Pillow-update local checkout passed MariaDB concurrency 5/5 and the full Django suite 653/653, with Django checks, migration drift, collectstatic and diff checks clean. CI found vulnerabilities in Pillow 12.3.0; the requirement is now `Pillow>=13,<14` (commit `a17fcc3eeb74e82091dab1d80ef26d5ae1743ba5`). GitHub Actions run #11 for that commit passed dependency audit, production deployment checks, migration drift, the full MariaDB suite and static asset build.

Next local step: pull the latest feature branch, install requirements, confirm the Pillow version, then rerun concurrency tests, the full suite and standard checks. The earlier local 653/653 result predates this dependency update.

Production launch is still gated by real persistent private evidence storage, backups/restore, live SMTP, scheduled reminders, production cache table, staging owner/member/recipient walkthrough, monitoring and rollback. Audit source of truth: `docs/PRODUCTION_READINESS_AUDIT.md`.


## Latest verified local and CI checkpoint — 2026-12-06

The owner has now installed and confirmed Pillow 13.0.0 on the authorized feature branch. Local results supplied by the owner: MariaDB concurrency tests 5/5; full Django suite 653/653; Django system check clean; migration drift none; collectstatic successful; diff check clean; branch clean and synchronized at `463ed50`.

GitHub Actions run #14 for commit `463ed50923a98a97651ee91013d0312616343620` passed dependency auditing, production deployment checks, migration drift, the full MariaDB test suite and static asset build.

The dependency upgrade is verified both locally and in CI. Production deployment is still not approved. Remaining gates: persistent private evidence storage, tested encrypted database/evidence backup and restore, real SMTP delivery, daily reminder scheduling, production cache table, owner/member/recipient staging walkthrough, monitoring and rollback.

## Current handover checkpoint — 2026-12-06

This section supersedes earlier pending notes where later verified evidence is recorded. Preserve the earlier entries as chronological history; do not delete them.

### Repository state

- Repository: `aalphablackk/ajo`.
- Authorized branch: `feature/functional-audit-ui-ux-polish`.
- Latest local code-verification checkpoint reported by the owner: `463ed50`.
- The documentation has since been reconciled through the current audit/handover updates; pull the current authorized branch head.
- The owner has pulled `f06fb42`; local status is clean and synchronized with origin.
- No work is authorized on `master` or `main`. Do not switch, merge or push there.

### Latest verified engineering evidence

Owner-reported local results after installing Pillow 13.0.0:
- MariaDB concurrency suite: **5/5 passed** in 2.533s.
- Full Django suite: **653/653 passed** in 35.113s.
- Django system check: clean.
- Migration drift: none.
- `collectstatic --noinput`: successful.
- `git diff --check`: clean.
- Working tree clean and synchronized at `463ed50` before documentation-only updates.

GitHub Actions run #14 passed dependency installation, `pip-audit`, Django system checks, production `check --deploy`, migration drift, full MariaDB suite and collectstatic for code commit `463ed50923a98a97651ee91013d0312616343620`. Later documentation-only commits were not independently confirmed by a new CI run.

### Audit conclusion

- Core route/API authorization, evidence access and financial service paths have been source-reviewed and documented.
- The connected three-round lifecycle test and five MariaDB concurrency scenarios have local passing evidence.
- Dashboard/report/historical-import/payout-workspace query-growth improvements are implemented and included in the verified regression baseline.
- The source audit identified remaining hardening items: production must reject non-delivering email backends; PostgreSQL behaviour has not yet been tested; notification email lacks durable retry; reminder/list scale and PDF validation merit follow-up.
- Browser responsive/accessibility acceptance and staging operational checks have not been performed. The application is not declared production-ready.

See `docs/FUNCTIONAL_UX_SECURITY_AUDIT.md`, `docs/END_TO_END_LIFECYCLE_AUDIT.md`, `docs/PRODUCTION_READINESS_AUDIT.md` and `docs/PROJECT_PHASE_TRACKER.md` for the detailed evidence and remaining gates.

### Intended deployment direction — not yet in scope

The owner clarified the intended later components as Vercel for application hosting, Cloudinary for media and Prisma Console/PostgreSQL for the database platform. The supplied Prisma Console dashboard is a platform/dashboard reference, not an instruction to add Prisma ORM to Django. Keep the existing Django ORM architecture unless the owner explicitly approves a separate service or ORM change. Do not perform deployment configuration during the current audit phase.

### Next continuation

1. Continue only if a concrete source-level audit finding requires a bounded fix or regression test; do not repeat already-passed broad suites without a code change.
2. Resolve/document the production email-backend guard and PostgreSQL verification plan before the production phase.
3. Close the browser owner/member/recipient UX and accessibility checklist when a local browser environment is available.
4. Keep all findings, fixes, test output and decisions in the repository documentation.
5. Before any future edits, verify branch/status/log and fast-forward pull only the authorized branch.

## Follow-up configuration hardening — 2026-12-06

The source audit found that production settings could accept Django's console/dummy/locmem email backend. This is now guarded:

- Production settings reject those three non-delivering backends.
- CI has a negative check proving the console backend is rejected under production settings.
- The environment example marks console output as development-only.

Commits: `a67aa01`, `9f686c2`, `0682ebd`, `fef10ff`.

The latest code/config commit has not yet produced an observable push-triggered workflow run. Pull this update and run the standard local checks plus `python manage.py check --deploy` with valid production-like environment variables and the console backend as a negative test. Do not share secrets. Live SMTP delivery is still a staging gate.

## Final audit branch checkpoint — 2026-12-06

- Latest application/configuration checkpoint: `fef10ff5d7e099fc6a4e246236e8aa28e13a1d90`; subsequent branch commits are documentation-only audit and handover updates.
- Recent code/config commits: `a67aa01` adds the production email-backend guard; `9f686c2` and `0682ebd` add its CI negative test; `fef10ff` documents the environment requirement.
- Documentation updates after `f06fb42` reconcile the security audit, lifecycle audit, phase tracker, production readiness, test evidence and worklog.
- GitHub Actions run #29 for the new configuration commit was cancelled by a later push. No successful workflow run has been confirmed for the subsequent documentation-only branch head; no pass is claimed for the new email-backend guard.
- No local test output has yet been supplied after the email-backend settings change. The prior 653/653 local and run #14 CI results apply to the earlier code checkpoint, before this guard.
- Pull the latest authorized branch and verify the guard and full checks before treating this final code/config change as verified.


## Continuation handover — email UX and final audit focus (2026-12-06)

Authorized branch remains `feature/functional-audit-ui-ux-polish`; never switch to or merge into `master`/`main`.

### Email UX update
- Registration, unverified-login, resend-success and resend-throttle feedback directs users to check Inbox and Spam/Junk for verification messages.
- Successful resend/registration notices advise marking a message as "Not spam" if it lands in Spam/Junk.
- Password-reset completion already includes spam-folder guidance.
- Regression assertions were added for registration, unverified login and resend feedback.
- Latest implementation commits: `1c1a48f`, `816729c`, and a resend-throttle copy follow-up. Pull the latest branch head before testing.

### Latest verified baseline before the email-copy edits
User-reported local results on the branch after `bb66e59`: full Django suite 653/653; MariaDB concurrency 5/5; Django check clean; migration drift none; collectstatic successful; diff check clean; working tree clean. The production email-backend negative check raised the expected `ImproperlyConfigured` error when console backend was selected in production mode. These results predate the new email-copy/test edits.

### Immediate next steps
1. Pull the latest authorized feature branch with `git pull --ff-only origin feature/functional-audit-ui-ux-polish`.
2. Run `python manage.py test accounts.tests` and resolve any focused failures.
3. Run `python manage.py test --timing` once after focused tests pass; expect 653 tests plus any new test methods discovered.
4. Check GitHub Actions run #42 and the workflow for the latest branch head; do not infer success from a run still in progress or cancelled.
5. Continue bounded source-review reconciliation, then browser/accessibility acceptance and staging operational checks. Do not repeat previously verified concurrency/lifecycle tests without a code change.


## Route authorization inventory — 2026-12-06

Added `docs/ROUTE_AUTHORIZATION_MATRIX.md` on the authorized feature branch. It inventories the registered account, group and API route families and records the source-observed authentication, object-scope and role boundaries. Important details:
- Public invitation detail is intentionally read-only and displays selected group details to anyone with the invitation token.
- Support tickets are scoped to the requester in the inspected detail/reply views; admin/staff support access needs separate review.
- API views require an authenticated, active, email-verified user and apply group/cycle scoping; financial writes delegate to shared services.
- Several multi-action form views write only inside explicit POST branches even where the view itself is not decorated with `require_POST`.
- Email verification uses a token-bearing GET URL; automated email scanners may prefetch links. Treat this as a design consideration, not a confirmed exploit; any POST-confirmation redesign requires a product decision and tests.

The matrix is a source inventory, not exhaustive adversarial proof. Remaining work is targeted wrong-group/removed-member/recipient/evidence authorization testing, browser acceptance, accessibility and staging operations.


## CI verification update — 2026-12-06

GitHub Actions [run #47](https://github.com/aalphablackk/ajo/actions/runs/47648696731) passed for code commit `5c735c424f4bacba8d32804727cf573fe79fd2f8`. Dependency audit, Django checks, production deployment checks, production rejection of non-delivering email backends, migration drift, the full MariaDB Django suite and collectstatic all passed. The suite includes the new account-feedback tests that tell users to check Spam/Junk for verification emails. Later commits on the same authorized branch update audit documentation only.

This closes the CI evidence gap for the email-backend guard and spam-folder messaging. It does not close real SMTP delivery, DNS authentication, scheduler, persistent private media, backup/restore, staging browser acceptance, monitoring or rollback.

### Latest authorization review checkpoint — 2026-12-06
The route authorization matrix now includes a focused follow-up source review. No new authorization defect was confirmed. Regression coverage was added for GET requests against membership approval/rejection and payout-dispute resolution; run the focused tests before treating these new assertions as passed. Existing API object-scoping and evidence-access coverage remains documented in `docs/ROUTE_AUTHORIZATION_MATRIX.md`. Do not treat this as completion of browser, staff/admin support, or staging acceptance.


## Authorization regression verification — 2026-12-06

The owner reports the following local command completed successfully after pulling the latest feature-branch updates:

```text
python manage.py test groups.tests.MembershipManagementTests.test_membership_decisions_require_post groups.tests.PayoutEndpointTests.test_resolution_endpoint_requires_post
Ran 2 tests in 1.396s
OK
System check identified no issues (0 silenced).
```

This verifies that membership approve/reject and payout-dispute resolution endpoints reject GET requests for the targeted cases. The working tree was reported clean and synchronized with `origin/feature/functional-audit-ui-ux-polish` immediately afterward. This is focused local evidence only; broader authorization, browser and staging acceptance remains open.


## Latest source-audit checkpoint — 2026-12-06

Latest code checkpoint: `9d46684a9f7ebcd0136c0c9b9309efc9ae2af537` on `feature/functional-audit-ui-ux-polish`. The owner last reported a clean local checkout at `7f48cdc`; pull the later remote commits before resuming local work.

Email verification now requires explicit POST confirmation. GET renders a confirmation page without changing email-verified state. Registration and resend flows report actual email delivery failures; resend failure releases the throttle. Added coverage proving a support requester can see a public staff response but not an internal staff note.

The affected shared/public/auth templates now use Django static tags instead of hard-coded static logo paths. The cycle overview has an explicit button type and valid template inheritance ordering. The shared loading indicator inserts labels as text rather than HTML.

Source checks covered all 68 templates and the principal production Python modules. No missing POST CSRF tags, multipart file-form omissions, unresolved named route tags, placeholder or JavaScript links, missing image alt text, unsafe safe-filter use, or the inspected dangerous dynamic-execution/raw-SQL patterns were found in that scope.

GitHub Actions run #77 passed all 658 MariaDB tests in 18.813s, dependency auditing, Django checks, production deployment checks, production email-backend rejection, migration drift and collectstatic (174 copied, 500 post-processed).

This is source and automated verification. Browser/device and accessibility walkthroughs, actual SMTP/DNS, deployed scheduler, PostgreSQL if selected, persistent private media, backup/restore, monitoring and rollback remain open. Do not mark production readiness complete until those gates have evidence.


## Production deployment continuation — architecture assessment (2026-12-06)

Latest remote documentation checkpoint before this section: `4bbf4bd80bd50e3083f3e89517e2c3cabe257eb0` on `feature/functional-audit-ui-ux-polish`. GitHub Actions run #84 for that documentation-head commit completed successfully. Code checkpoint run #77 remains the verified 658-test CI result for the associated code changes.

The owner has now confirmed that the complete end-to-end functional workflows have been exercised and remain operational. Do not keep repeating already-passed manual workflows without a concrete defect. The next phase is deployment architecture and operational readiness.

Read `docs/DEPLOYMENT_ARCHITECTURE_DECISION.md` before implementation. Its current recommendation is:
- Railway Django web service and scheduled command service in Singapore.
- Prisma Postgres in Singapore, retaining Django ORM.
- Cloudflare R2 private bucket for contribution and payout evidence.
- Cloudinary only as an optional, separately configured profile-picture service.
- Real SMTP/transactional email provider.

This is a proposal, not an approved hosting decision. Vercel remains possible but requires its Python Functions/serverless model, an external private file store and an authenticated HTTP reminder trigger. The repository currently has no deployment files for either host.

Critical code observations for continuation:
- `groups/storage.py` uses local `FileSystemStorage` under `PRIVATE_MEDIA_ROOT`; `url()` deliberately raises.
- Contribution/payout evidence views enforce owner/submitter/recipient access, then call `FieldFile.open("rb")` and return `FileResponse`. Preserve this privacy boundary exactly if storage is migrated.
- `accounts.User.profile_picture` is a standard `ImageField`; current default storage is local filesystem despite Cloudinary package/app being installed.
- PostgreSQL support exists, but current Django settings use separate `DB_*` environment variables and do not parse Prisma's pooled/direct connection strings.
- Existing reminder command: `python manage.py send_contribution_reminders`; target 20:00 Africa/Lagos = 19:00 UTC for Railway Cron.

### Next implementation sequence
1. Obtain owner approval for provider combination, domain, email service and expected budget; do not create provider-specific deployment files before this is clear.
2. Add and test Prisma/PostgreSQL connection configuration, then run migration checks, complete suite, lifecycle integration tests and critical transaction/concurrency tests against the actual PostgreSQL service.
3. Implement private R2 storage with authorization-preserving read semantics and a safe migration procedure for existing evidence.
4. Add deployment settings, static build and Gunicorn start command for the selected host.
5. Configure and validate daily reminder execution, live email, cache table, staging, backups/restores, monitoring and rollback.
6. Update this handover, phase tracker, production audit and worklog with actual test evidence after each step.

Never switch branches or touch `master`/`main`. All repository work remains on `feature/functional-audit-ui-ux-polish`.


## PostgreSQL compatibility CI continuation — 2026-12-06

A PostgreSQL 16 CI job has been added beside the existing MariaDB job. It runs the full Django suite with `DB_ENGINE=postgresql`, migration drift checks, Django system checks and collectstatic. The five transaction/concurrency tests are now explicitly database-agnostic and will execute when the backend provides `select_for_update`.

The test module filename `groups/test_mariadb_concurrency.py` is intentionally retained so previously documented commands continue to work; its test class and docstring now describe relational backend locking semantics.

**Next:** verify the new PostgreSQL job on the current branch head. Diagnose and fix any backend-specific issues with regression tests. Do not state that PostgreSQL or Prisma Postgres is verified until the workflow passes and a later staging run against the actual chosen managed service is successful. The MariaDB CI job remains required.


## Owner decision and deployment continuation — 2026-12-06

The owner has selected **Vercel + managed PostgreSQL + Cloudinary**. This supersedes the earlier Railway/R2 deployment recommendation. Read `docs/VERCEL_POSTGRES_CLOUDINARY_DEPLOYMENT_PLAN.md` before starting deployment work.

### Latest verified tests supplied by owner
- Local: `python manage.py check` clean; `makemigrations --check --dry-run` no changes; relational concurrency module 5/5; full suite 658/658; `git diff --check` clean; branch clean/synchronized at `26b7bda`.
- CI run #90 for the same commit: PostgreSQL 16 658/658 and MariaDB 11.4 658/658; both jobs green.
- Product owner confirms end-to-end functional flows remain operational.

### README
Root `README.md` is now a customer/user-facing product walkthrough. It explains AjoCircle's purpose, account entry, creating/joining groups, membership approvals, cycle setup, payout order, direct contributions, manual evidence verification, payouts, disputes, notifications, reports and optional existing-Ajo onboarding. It deliberately contains no cloning, installation or developer run commands.

### Deployment guardrails
- Current app is a Django WSGI project. Vercel's Python runtime supports Django but is documented as Beta; test on a Vercel preview before production.
- Vercel local filesystem is not durable. Move profile photos and private evidence to Cloudinary, with distinct public-vs-authenticated delivery policies.
- Cloudinary financial evidence must use authenticated delivery and remain behind Django's existing owner/submitter/recipient access checks. Never expose the API secret or use unsigned public upload presets for payment evidence.
- Current DB defaults to MySQL and uses `DB_*` settings; PostgreSQL support exists and now passes CI, but Prisma pooled/direct connection URL parsing is not implemented.
- Do not restore a MySQL SQL dump directly into PostgreSQL. Build schema via Django migrations, use a rehearsed portable fixture/ETL for rows, migrate each media file separately and verify financial totals/relationships.
- The reminder management command must be called by a protected Vercel Cron HTTP endpoint; use 19:00 UTC for the existing 20:00 Africa/Lagos target.

### Merge and next development
The feature branch is 256 commits ahead of `master` and has no divergence. A pull request to the default branch will be created after the product README/deployment-plan commit, and merge only after the pull-request CI is green. The current local checkout should remain on `feature/functional-audit-ui-ux-polish` until the owner pulls the merged default branch using their agreed branch workflow; no local branch switch is required for GitHub's PR merge.

Next work after merge: implement PostgreSQL connection URL support, then the Cloudinary storage adapter and data/file migration tools as separate reviewed slices. Only after those pass should we add Vercel-specific build/cron configuration and deploy a preview. Never perform the production database cutover before a rehearsal and rollback test.


## CineFlow Vercel reference findings — 2026-12-06

The owner asked to inspect [aalphablackk/Cineflow](https://github.com/aalphablackk/Cineflow) and reuse relevant Vercel deployment lessons. Detailed source comparison: `docs/CINEFLOW_VERCEL_DEPLOYMENT_REVIEW.md`.

Verified reference pattern:
- Root `manage.py`, `requirements.txt`, `WSGI_APPLICATION = "setup.wsgi.application"`, `STATIC_ROOT`.
- No committed `vercel.json`, `api/index.py`, `.vercelignore` or custom build script in the inspected CineFlow main tree.
- PostgreSQL configured through `dj_database_url.parse(DATABASE_URL, conn_max_age=600, ssl_require=True)`.
- Cloudinary config from three environment variables; public image storage is used for profile images and movie posters.
- Static files use `STATIC_ROOT`, `STATICFILES_DIRS` and standard `StaticFilesStorage`; Vercel currently documents automatic Django detection and `collectstatic` when `STATIC_ROOT` is set.
- No committed Vercel Cron configuration found.

AjoCircle already has the standard root Django/WSGI layout. Do not add an unnecessary `api/index.py` or web-routing config. Add URL-based PostgreSQL configuration and TLS, test pooled connections, and keep direct connections for migrations/backups.

Do not copy the CineFlow Cloudinary storage class for AjoCircle payment evidence: it stores public image assets using the default `upload` delivery type and does not implement remote read/open behaviour. AjoCircle profile pictures can use public Cloudinary storage, but contribution/payout evidence requires a separate authenticated-delivery storage service and protected retrieval following the current owner/submitter/recipient checks. PDF support/delivery must be tested explicitly.

The reference repository cannot reveal its Vercel dashboard's environment variables, deployment region, linked Git branch or build overrides. No Vercel configuration files were committed in its main tree; exact dashboard deployment settings remain unknown. Do not claim they were independently verified.

Next AjoCircle actions:
1. Implement `DATABASE_URL` pooled runtime parsing and direct migration connection with tested SSL.
2. Add public profile Cloudinary storage and authenticated evidence storage as separate backends.
3. Ensure evidence views preserve access checks and work with remote file retrieval.
4. Keep WhiteNoise static configuration until a Vercel Preview proves any change is required.
5. Add protected reminder endpoint and `vercel.json` Cron entry.
6. Validate all of this on a Vercel Preview before data cutover.

## 2026-12-06 — Vercel / PostgreSQL / Cloudinary implementation

Implemented on the feature branch:
- PostgreSQL `DATABASE_URL` parsing via `dj-database-url`; production requires a PostgreSQL URL and enforces TLS. The default Django persistent connection lifetime is zero for pooled serverless traffic. The provider's direct URL is reserved for local migration/backup work.
- Separate Cloudinary storage: public `upload` delivery for profile images and `authenticated` delivery for contribution/payout evidence. Private evidence is read only after the existing owner/submitter/recipient authorization checks and is streamed through Django using a short-lived signed Cloudinary download request.
- Production no longer requires a persistent local `PRIVATE_MEDIA_ROOT`; Vercel's ephemeral function disk is not used for financial evidence.
- Added a dry-run-first `migrate_local_media_to_cloudinary` command. It scans existing database references, checks that local files exist, uploads them to matching Cloudinary IDs, verifies byte size, and leaves file names stored in MySQL unchanged.
- Added a Bearer-protected Cron route that reuses the existing idempotent reminder service and a daily Vercel schedule at 19:00 UTC / 20:00 Africa/Lagos.
- Added Python 3.12 pin, Vercel Cron configuration, updated environment example and `docs/VERCEL_DEPLOYMENT_RUNBOOK.md`.

Owner tasks remaining:
1. Pull the feature branch and install the updated requirements.
2. Add Cloudinary credentials locally while MySQL is still connected; run the media command once as a dry run, then with `--execute`. Verify profile photos and permitted/denied private evidence access.
3. Export a native MySQL backup and a Django data fixture. Create the PostgreSQL schema with Django migrations and load the fixture using the provider's direct connection URL. Do not restore a MySQL SQL dump directly into PostgreSQL.
4. Configure Vercel environment variables with the pooled PostgreSQL URL, Cloudinary and SMTP credentials, Cron secret, actual hostname and HTTPS CSRF origins.
5. Deploy a Preview, test all workflows/static files/email/Cron/Cloudinary, perform DB and media restore drills, and cut over only after validation.

No database was migrated, no real provider credentials were supplied, no media was uploaded to Cloudinary, and no Vercel deployment was triggered by this code work.


### PostgreSQL transaction-pool compatibility — 2026-12-06

The PostgreSQL URL configuration now includes an explicit `DB_TRANSACTION_POOLING` mode. When enabled, it disables Django server-side cursors and Psycopg automatic prepared statements, which is the safe baseline for transaction-mode PgBouncer pools. It defaults to true in production and false in local development. The local PostgreSQL migration session should use the provider's direct URL with transaction pooling disabled; Vercel should use the provider's pooled URL with it enabled. This setting still requires a staging test against the actual provider.
