# AjoCircle — Master Phase Tracker

Last reconciled: 2026-12-06  
Authorized branch: `feature/functional-audit-ui-ux-polish`  
Latest code checkpoint: `9d46684a9f7ebcd0136c0c9b9309efc9ae2af537`

> **How to use this tracker:** This opening dashboard is the current source of truth for what is complete and what remains. The dated sections below are the evidence/history log. Older statements marked pending may be superseded by a later dated verification entry; do not treat an old pending paragraph as a current blocker without checking this dashboard.

## Latest verified checkpoint

- The owner last reported a clean local checkout synchronized at `7f48cdc`. Subsequent audit fixes have advanced the remote feature branch through `9d46684`; pull the latest remote commits before local continuation.
- The owner-reported focused authorization run passed: `MembershipManagementTests.test_membership_decisions_require_post` and `PayoutEndpointTests.test_resolution_endpoint_requires_post` — **2/2 passed in 1.396s**, with a clean Django system check.
- New CI-covered regression cases protect explicit POST email verification, honest registration/resend delivery feedback and requester isolation from internal support notes.
- GitHub Actions [run #77](https://github.com/aalphablackk/ajo/actions/runs/47658568858) passed on code checkpoint `9d46684`: dependency audit, Django checks, production deployment checks, rejection of non-delivering email backends, migration drift, all 658 MariaDB tests (18.813s) and production static collection (174 copied, 500 post-processed).
- Previously owner-verified local baseline after Pillow 13.0.0: **653/653 tests passed**, **5/5 MariaDB concurrency scenarios passed**, plus Django check, migration drift, collectstatic and diff checks. This is the owner's earlier local checkpoint; the later CI run #77 independently passed **658/658 tests**.
- Connected lifecycle integration scenario: **2/2 locally passed** for the documented three-participant/three-round scenario.
- Performance query-growth regression tests for reporting, dashboard actions, historical imports and payout workspace were reported passing. Exact SQL query totals and realistic production-like load results have not been recorded.

## Current phase dashboard

| Workstream | Current status | What is still required |
|---|---|---|
| Targeted source/security review | **Source review completed for inspected paths** | Finish adversarial route/object-scope review, staff/admin support permissions and browser authorization walkthroughs. This is not a penetration test or a full line-by-line review of every repository file. |
| Authorization regression tests | **Automated tests passed for inspected paths** | Complete any remaining adversarial cross-group/object-ID cases and confirm staff/admin support permissions and invitation-page disclosure are intentional. Browser authorization walkthrough remains open. |
| Financial invariants and lifecycle services | **Automated coverage verified for documented scenarios** | Extend coverage for failure/retry recovery as needed, and complete role-based browser and staging acceptance. |
| Three-round connected lifecycle | **2/2 integration tests locally verified** | Browser walkthrough for owner/member/recipient; separate start-tracking and basic-migration path verification. Detailed historical import remains optional. |
| MariaDB concurrency | **5/5 named races locally verified** | Deadlock/lock-timeout recovery, transient-failure idempotency and multi-process web-worker traffic. The five tests do not prove every possible interleaving. |
| Performance | **Identified query-growth optimizations verified** | Capture actual query counts/query plans and test realistic group/list sizes; review pagination and reminder-generation scale. |
| UI/UX consistency and responsive behaviour | **Template/source scan completed; browser acceptance open** | Static checks covered all 68 templates and found no missing POST CSRF tokens, upload multipart attributes, unresolved named route tags, placeholder links, missing image alt text or unsafe `safe` filters. Browser-check the rendered experience and mobile/tablet/desktop layouts. |
| Accessibility | **Not yet accepted** | Keyboard-only operation, focus visibility/order, semantic labels, contrast, reduced motion and screen-reader checks. |
| Notifications and email | **Application guard/copy checks passed in CI; operational delivery open** | Real SMTP delivery and SPF/DKIM/DMARC/inbox testing; deploy and verify reminder scheduler; decide/implement durable email outbox and retry. |
| Database compatibility | **MariaDB verified; PostgreSQL unverified** | Before adopting the intended PostgreSQL service, run migrations, full tests and critical concurrency scenarios against that actual PostgreSQL service. |
| Production operations | **Not approved** | Persistent private evidence storage, private access after redeploy, encrypted database/file backups and restore drill, production cache table, HTTPS/proxy/CSRF configuration, monitoring and rollback. |
| Final acceptance/release | **Open** | Complete and sign off the browser, staging, operations and release acceptance checklist. No merge/deployment approval is implied by the automated test results. |

## Remaining work — controlled execution order

### A. Close functional and authorization acceptance

1. Complete the residual test matrix for wrong-group object IDs, pending/removed members, non-recipient payout actions, contribution/payout evidence downloads, support-ticket requester isolation and staff/admin support permissions.
2. Confirm the public invitation page's exposed group name, owner name and contribution terms are an intentional product decision.
3. Keep state-changing GET requests side-effect-free. The two newly added membership-decision and payout-dispute GET-rejection tests are verified; do not rerun them without a relevant code change.

### B. Resolve lifecycle semantics and verify alternate paths

1. **Product decision required:** current behaviour allows a round to advance while contributions remain outstanding and allows the final scheduled round to complete the rotation cycle while payout settlement may still be open. The service behaviour is covered by existing tests. Confirm the intended wording/state model distinguishes **rotation schedule completed** from **financially settled**; do not change financial semantics without approval.
2. Walk the connected lifecycle in a browser as owner, member and payout recipient.
3. Separately verify the existing-Ajo **start tracking** and **basic migration** paths. Detailed historical import remains optional and must not be made a prerequisite for starting to track a group.

### C. Complete rendered UI/UX and accessibility QA

1. Check anonymous and authenticated experiences at phone, tablet and desktop widths.
2. Exercise registration/email verification/login, group invitation/join, owner membership decisions, cycle setup/activation, contribution upload/review/rejection/resubmission, payout confirmation/dispute/resolution, reports/history and final-cycle views.
3. Check all links/actions, forms, validation messages, upload feedback, loading/empty/error states, navigation, modal behaviour and browser console/network errors.
4. Complete keyboard, focus, labels, contrast, reduced-motion and screen-reader checks. Record results in a pass/fail checklist, with screenshots or issue references for failures.

### D. Complete staging and operational verification

1. Send real registration, password-reset and notification emails to controlled inboxes; verify SPF, DKIM and DMARC and confirm inbox delivery.
2. Deploy and observe the reminder command on the intended schedule; test failures and recovery.
3. Provision persistent private evidence storage and prove authorized access survives redeploy while unauthorized access remains denied.
4. Configure encrypted database and evidence backups; restore into a clean staging environment and verify the restored workflow.
5. Create the production database cache table, validate HTTPS/host/proxy/CSRF settings, and test monitoring, alerting and rollback.
6. Verify PostgreSQL only when the actual target database is selected; MariaDB results must not be represented as PostgreSQL compatibility evidence.

### E. Record reliability and scale follow-ups

- Test deadlock/lock-timeout and transient retry/idempotency recovery; test multiple web workers.
- Measure realistic query counts, query plans and page response behaviour; inspect pagination and reminder-generation scale.
- Plan durable email outbox/retry and stronger PDF parsing/malware controls. Track these as release blockers or post-launch hardening according to the accepted risk decision, not as silently completed work.

## Product roadmap items — keep separate from audit closure

The product audit also lists a fuller dashboard task centre, phone OTP verification, export formats and notification preferences/delivery observability. These are product-scope decisions, not automatically blockers for this functional/security audit. Keep them in the product backlog unless the current MVP or launch requirements explicitly require them.

## Release decision

**AjoCircle is not yet approved for production.** Automated local and CI regression evidence is strong for the documented MariaDB and lifecycle scenarios. Final acceptance still depends on authorization edge-case review, rendered browser/device/accessibility checks, lifecycle alternate-path walkthroughs, the product wording decision, and staging/operational evidence.

The only authorized work branch remains `feature/functional-audit-ui-ux-polish`. Never switch to, merge into, or push to `master` or `main` without explicit authorization.

---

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


## Historical import performance and validation verification — 2026-12-05

User-reported local results on `feature/functional-audit-ui-ux-polish`:
- `python manage.py test groups.tests.HistoricalContributionServiceTests groups.tests.HistoricalPayoutServiceTests groups.tests.HistoricalImportViewQueryGrowthTests` — 20 tests passed in 3.956s.
- `python manage.py test` — 636 tests passed in 369.172s.
- `python manage.py check` — no issues.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `git diff --check` — clean.
- `git status` — clean working tree; branch up to date with origin.
- Both historical query-growth tests passed. The supplied output does not print the actual one-round/five-round SQL counts; no exact query totals or reduction are claimed.
- These are user-reported local results, not independent CI, browser, MySQL concurrency or production/staging verification.

## End-to-end operational acceptance — mandatory release gate

AjoCircle must be demonstrated as one connected workflow, not merely a collection of passing unit tests. Acceptance starts with a new user registering and creating a group and ends only when the last scheduled round is correctly settled and the cycle is visibly and persistently marked complete. It must prove the full lifecycle for owner, member and payout recipient, including:

1. Registration, email verification, login and profile readiness.
2. Group creation, owner controls, invitations/join requests, approvals, removals/re-additions and correct participant eligibility.
3. Cycle configuration: contribution amount/frequency, dates/deadlines, participant order, payout order, rules and activation/rotation confirmation.
4. Correct creation and display of every scheduled round, with the correct recipient, due date and current state.
5. Contributions from every eligible participant, including partial payments where supported, evidence submission, owner review, rejection with reason and re-submission, verification and outstanding-balance accuracy.
6. Payout recording and evidence, recipient confirmation, dispute raising and resolution, with permissions and immutable history intact.
7. Round advancement only when all required business conditions are met; no skipped, duplicated or prematurely advanced rounds; retries must not duplicate financial records or notifications.
8. Final-round settlement, terminal cycle completion, no phantom next round, correct reports/history and a clear completed state for all roles.
9. Existing-Ajo paths: start tracking without detailed history and optional basic migration; detailed historical import remains optional.
10. Operational reliability: in-app/email notifications, scheduled reminders, failure visibility, private evidence access, audit trail, responsive browser usability and recovery from failed/retried requests.

Evidence must include full lifecycle integration tests, real MySQL transaction/concurrency checks, role-based browser walkthroughs, staging email/scheduler checks and a signed-off acceptance matrix. Passing the Django suite alone is necessary but not sufficient. If any required step is unimplemented, ambiguous, manually recoverable only by database edits, or lacks evidence, record it as a release blocker rather than claiming 100% operational readiness.


## Group workspace payout funding summaries — implementation pending local verification

- Source review confirmed the payouts tab calculated funding separately for each displayed round. Each summary performed a cycle participant count plus separate verified and pending contribution aggregates; the view also ordered the prefetched payout-attempt relation again, bypassing its prefetch cache.
- Added `get_round_funding_summaries(rounds=...)` to aggregate active participant counts by cycle and verified/pending contribution totals by round in bounded queries. The existing `get_round_funding_summary(round_id=...)` interface remains available and delegates to the batched implementation.
- Updated the payout workspace to evaluate the round queryset once, build all funding summaries in one batch and prefetch payout attempts in recorded-date order together with their review events. The template-facing summary keys and funding calculations are preserved.
- Added `test_payout_workspace_query_count_does_not_grow_with_rounds`, comparing the owner payouts tab with one versus five rounds and asserting all five expected/outstanding/verified/pending funding values.
- Implementation commits: `955af93c8710598044176ed61c4619bf9ac87c47` (service), `265cd0bdcc05d7eefa0ee4a155a25d3ae0fd55f4` (view), `da11b5e65dc23354f0efa7586dfe2a520e61a5e5` (regression test).
- **Verification pending:** the new focused test, full suite, Django check, migration drift check and `git diff --check` have not yet been run locally. Do not mark this optimization accepted until the user supplies those results.
- This performance slice does not itself prove the end-to-end lifecycle release gate. The lifecycle matrix, multi-round integration path, MySQL concurrency checks, browser walkthroughs and staging operations checks remain outstanding.


## Test-suite runtime optimization — implementation pending measurement

User-reported baseline on 2026-12-05:
- Focused `groups.tests.PayoutFundingServiceTests`: 56 tests in 16.771s.
- Full suite: 637 tests in 532.773s (8m 52.773s).
- Django system check and migration drift check passed; `git diff --check` clean; working tree clean before this optimization.

Source review found that `GroupTestBase.setUp()` recreated three users, a group, two memberships, a cycle and an owner participant for every test method across 40+ group test classes. `ContributionServiceTests.setUp()` also recreated its approved participant, active round and payment destination for every test method, including inherited payout and round-progression suites.

Changes on the authorized feature branch:
- Moved the stable shared group fixtures to Django `TestCase.setUpTestData()`.
- Moved the shared contribution workflow fixtures to `ContributionServiceTests.setUpTestData()`.
- Kept per-test client login in `setUp()`; Django's TestCase deep-copies class-level model fixtures for each test method, preserving per-test object mutation isolation and transaction rollback.
- No tests were removed, skipped or weakened. No production runtime code was changed.

**Verification pending:** run the focused contribution/payout/round tests and the full suite. Compare the new full-suite duration against the 532.773s baseline. The exact speedup is not yet known. If tests expose shared-state leakage or on-commit differences, revert or refine the fixture move rather than weakening assertions.

For diagnosis, also capture Django's `--timing` output and compare an optional `--parallel 4` run only after serial tests pass. Parallel mode is a measurement/CI option, not a default requirement; verify the configured test database supports cloned test databases before adopting it.
## Test-suite runtime optimization — local verification closure (2026-12-05)

User-reported local results after pulling the shared-fixture optimization:
- Focused command covering group, membership, contribution, payout and round-progression classes: 276 tests passed in 64.943s.
- Full suite: 637 tests passed in 222.105s (3m 42.105s), compared with the immediately preceding 637-test baseline of 532.773s (8m 52.773s). This is a measured 58.3% reduction in full-suite wall time on the user's machine.
- python manage.py check: no issues.
- python manage.py makemigrations --check --dry-run: no changes detected.
- git diff --check: clean.
- git status: clean working tree; branch synchronized with origin.
- No tests were removed, skipped or weakened. No production runtime code changed in this optimization.

Parallel benchmark attempt python manage.py test --parallel 4 --timing failed during MySQL test-database cloning, before tests ran, with Windows FileNotFoundError: [WinError 2] while Django attempted to launch the MySQL database clone executable. This is an environment/tooling failure, not a test failure. Keep serial execution as the verified path; do not enable parallel mode until the required MySQL client executable is available on PATH and cloning is verified.

A dedicated optional serial profiling runner has been added at config/test_runner.py (commit 09ea28210c4c20a05ebbd12fbff786c1b8666b36). It reports the 20 slowest test classes and 30 slowest individual test methods. Profiling execution is pending; the next command is:

    python manage.py test --testrunner=config.test_runner.ProfilingDiscoverRunner

The 222.105s result is the current verified full-suite baseline. Per-class hotspots have not yet been measured; do not optimize further based on guesses.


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


## End-to-end lifecycle source audit — 2026-12-05

- Added `docs/END_TO_END_LIFECYCLE_AUDIT.md` at source-review checkpoint `c0ce64f121cc38b386db53fe6bcb76d1923ceebc`.
- Mapped the account/group/membership/cycle/rotation/activation/contribution/payout/advancement/existing-Ajo/notification/report paths to their source entry points and existing test classes.
- The repository has broad isolated service, view, endpoint and API coverage. The inspected test index does not identify one connected multi-round, multi-actor lifecycle integration test; this is an evidence gap, not proof the flow is broken.
- Flagged a material product policy decision: the current code intentionally permits underfunded round advancement and marks the final cycle complete without payout settlement. Existing tests assert this. Do not change financial semantics until the intended meaning of cycle completion is confirmed.
- Persistent notification retry/outbox, deployed reminder scheduler, real MySQL concurrency, browser walkthroughs and staging evidence remain unverified.
- No application code or tests were changed in this source-audit checkpoint. The next implementation slice is the connected lifecycle integration test harness.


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


### Final local verification — contribution arrears — 2026-12-05

User pulled the corrected test file and reported successful verification:
- Python compilation: passed.
- `PriorRoundContributionEligibilityTests`: 9/9 passed.
- `ContributionServiceTests` + `RoundAdvancementServiceTests`: 82/82 passed.
- Full serial Django suite: 646/646 passed (73.219s test execution; 80.119s total).
- `manage.py check`: clean; migration check: no changes; `git diff --check`: clean; working tree clean and branch synced.

The contribution-arrears implementation/test gate is now locally verified. This supersedes the earlier pending-verification notes above. Broader lifecycle acceptance remains open: multi-round end-to-end coverage, real-MySQL concurrency evidence, browser role walkthroughs, and staging/production operational checks are not established by this test run.

## Multi-round lifecycle integration harness — 2026-12-05

- Added `groups/test_lifecycle_integration.py` with two connected integration tests covering the real activation, contribution, verification/rejection, payout, dispute/resolution, recipient confirmation and round-advancement services across three participants and three rounds.
- The main scenario asserts verified funding and zero outstanding amounts per round, prior-round arrears eligibility, recipient-specific payout review, replacement payout history, notification/review records and final cycle completion with no phantom rounds.
- Added `docs/MULTI_ROUND_LIFECYCLE_TEST_HARNESS.md` with scope, business rules and local commands.
- **Verification pending:** run the focused module, full serial suite, Django system check, migration drift check and diff check. Expected full-suite count is 648 if both tests are discovered.
- This does not close the overall release gate: actual MySQL concurrency, browser walkthroughs and staging/production operational evidence remain outstanding.

## Multi-round lifecycle integration — verified locally (2026-12-06)

- User ran `python -m py_compile groups\test_lifecycle_integration.py`: passed.
- Focused lifecycle integration module: **2/2 passed** in 0.798s.
- Full serial suite: **648/648 passed** in 31.443s; total 35.436s including DB setup/teardown.
- `manage.py check`: no issues.
- `makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.
- Git status: clean, synchronized with authorized branch.
- Verified HEAD: `34a4ca9`.

The two new tests are discovered by the full suite; the suite total is now 648, up from 646. Automated local lifecycle verification is complete for the scenario covered. Remaining acceptance gates: MySQL concurrency, browser walkthroughs at mobile/tablet/desktop, staging email and scheduler, private evidence access, backup/restore and production monitoring.


## MariaDB concurrency tests — implementation checkpoint (2026-12-06)

- User confirmed MariaDB 12.3.2; READ-COMMITTED isolation; autocommit on; all five inspected financial/lifecycle tables use InnoDB.
- Added `groups/test_mariadb_concurrency.py` with four concurrent-transaction scenarios using TransactionTestCase and separate worker connections: participant over-contribution cap, duplicate payment reference, single open payout attempt, and no round skipping under competing advance requests.
- Added `docs/MARIADB_CONCURRENCY_TESTS.md` with commands and explicit verification boundaries.
- **Tests have not yet been run by the user.** Do not describe concurrency as verified until the focused tests pass against the MariaDB test database. The previous 648-test suite remains the latest verified full-suite result before this new module.


## MariaDB concurrency regression — locally verified (2026-12-06)

- Environment reported by user: MariaDB 12.3.2 through Django's MySQL backend; READ-COMMITTED; autocommit enabled; InnoDB on the five inspected group/cycle/round/contribution/payout tables.
- Focused module `groups.test_mariadb_concurrency`: **4/4 passed** in 2.826s. Django found four tests and all four passed (no skips shown).
- Full serial Django suite: **652/652 passed** in 58.380s; 62.353s total including test DB setup/teardown.
- Python compilation, `manage.py check`, migration drift check and `git diff --check`: passed.
- Git status clean and synchronized on `feature/functional-audit-ui-ux-polish`; verified HEAD before this docs update: `be7042a`.
- The four covered races are now locally verified: contribution cap, duplicate payment reference, one open payout attempt, and competing round advancement.
- This supersedes the preceding pending-execution note for the concurrency module. Remaining work: contribution-verification/payout race, deadlock/timeout and retry recovery, multi-process traffic, browser role/device walkthroughs, staging notifications/scheduler, private media access, backup/restore and production monitoring.


## Follow-up concurrency case added — verification versus payout (2026-12-06)

- Added a fifth concurrent transaction scenario to `groups/test_mariadb_concurrency.py`: owner verification of the final pending contribution races with payout recording.
- Both valid lock orderings are asserted: payout succeeds only if it observes committed full funding; otherwise it must reject, with no payout record. The verified contribution must persist and the round must end fully funded.
- This is a new test added after the previously verified 4/4 focused and 652/652 full-suite checkpoint. **The fifth test is pending local execution.**
- After pull, expected discovery is 5 focused tests and 653 total tests. Do not describe the expanded concurrency suite as verified until actual output is supplied.


## Expanded MariaDB concurrency regression — verified locally (2026-12-06)

- User pulled and tested commit `a30cee6` on `feature/functional-audit-ui-ux-polish`.
- Focused `groups.test_mariadb_concurrency`: **5/5 passed** in 2.789s; all five tests discovered and no skips reported.
- Full serial Django suite: **653/653 passed** in 41.756s; total 45.578s including DB setup/teardown.
- Python compilation, `manage.py check`, migration drift check and `git diff --check`: all passed.
- Git working tree clean and synchronized with origin.
- The fifth case (contribution verification racing with payout recording) is now verified in addition to the four prior races.
- This supersedes the previous pending-execution note for the fifth test. Remaining: deadlock/lock-timeout recovery, retry/idempotency under transient failures, multi-process traffic, browser role/device walkthroughs, staging notifications/scheduler, private evidence access, backup/restore and production monitoring.


## Production-readiness checkpoint — 2026-12-06

- Added `.github/workflows/ci.yml` with MariaDB 11.4, dependency consistency, Django checks, migration drift, full-suite and collectstatic steps. Workflow is active in GitHub; no successful workflow run has yet been observed.
- `PRIVATE_MEDIA_ROOT` is now configurable by environment and required to be explicitly configured as an absolute path when `ENVIRONMENT=production`. This prevents production from silently using the default application-directory path. A real persistent volume and backup/restore test are still required.
- Added `docs/PRODUCTION_READINESS_AUDIT.md` as the current launch-gate checklist.
- The previous owner-reported local baseline remains 5/5 MariaDB concurrency tests and 653/653 full tests. These results predate the settings and CI changes in this checkpoint.
- Production remains blocked on host/domain selection, persistent-volume provisioning, CI execution, staging/browser lifecycle walkthrough, live SMTP, scheduler, cache-table setup, backup/restore, monitoring and release rollback.


## Production-readiness verification update — 2026-12-06

Owner-run local verification after pulling the production storage guard and CI workflow:
- Python compile: passed.
- Django system check: clean.
- Migration drift: none.
- MariaDB concurrency tests: 5/5 passed (3.143s).
- Full Django suite: 653/653 passed (54.466s; 58.513s total including setup/teardown).
- collectstatic: 6 copied, 168 unchanged, 453 post-processed.
- git diff --check: clean.

GitHub Actions run #6 passed on MariaDB for the original CI workflow. Follow-up run #7 on commit `a9d9ce5` adds `pip-audit` and a production-like `check --deploy`; result is pending at this checkpoint.

The remaining production gates are infrastructure and operational acceptance: actual host/domain, persistent private volume, SMTP delivery, scheduler, cache-table provisioning, backup/restore, staging browser lifecycle walkthrough, monitoring and rollback. See `docs/PRODUCTION_READINESS_AUDIT.md`.


## Production-readiness CI and dependency update — 2026-12-06

- User-reported local verification on the pre-Pillow-update checkout (`c710a9d`): MariaDB concurrency 5/5; full suite 653/653; Python compilation, Django check, migration drift check, collectstatic and diff check passed.
- CI dependency audit found known vulnerabilities in resolved Pillow 12.3.0. Requirement changed to `Pillow>=13,<14` in commit `a17fcc3eeb74e82091dab1d80ef26d5ae1743ba5`.
- GitHub Actions run #11 for `a17fcc3` passed all steps: dependency audit, Django checks, production `check --deploy`, migration drift, full MariaDB suite and collectstatic.
- Local test rerun after installing Pillow 13 remains pending; do not conflate the earlier 653-test run with the upgraded dependency.
- Production readiness remains blocked on provider/persistent private storage, backup and restore, live SMTP, reminder scheduler, cache-table setup, staging role walkthrough, monitoring and rollback.


## Pillow 13 upgrade — locally and remotely verified (2026-12-06)

The owner pulled the update and installed Pillow 13.0.0. User-reported local results: MariaDB concurrency 5/5; full Django suite 653/653 in 35.113s; Django check clean; migration drift none; collectstatic successful (174 unchanged, 451 post-processed); diff check clean; branch clean and synchronized at `463ed50`.

GitHub Actions run #14 for commit `463ed50923a98a97651ee91013d0312616343620` passed all steps, including `pip-audit`, production `check --deploy`, migration drift, the full MariaDB suite and collectstatic.

The Pillow security-update verification gate is now closed. This is not production approval: provider/persistent private media, backup/restore, live SMTP, reminder scheduler, cache-table setup, staging role walkthroughs, monitoring and rollback remain open.

## Consolidated phase status — 2026-12-06

This is the current status summary and supersedes older table rows or pending notes above when they conflict with later evidence.

| Workstream | Current status | Evidence / remaining acceptance |
|---|---|---|
| Core functional and authorization source review | Source review completed for inspected account, group, evidence and API paths | Route/object scopes and role rules documented in `FUNCTIONAL_UX_SECURITY_AUDIT.md`; browser authorization walkthrough remains open |
| Financial invariants and contribution arrears | Implemented and locally verified | Nine arrears tests and lifecycle coverage; retain verified-only settlement semantics |
| Connected multi-round lifecycle | Automated scenario locally verified | 2/2 integration tests passed; full suite subsequently reached 653/653 |
| MariaDB concurrency | Locally verified for five named races | 5/5 passed; deadlock/retry and multi-process behaviour remain open |
| Performance improvements | Implemented and locally verified for identified dashboard, reporting, historical import and payout-workspace hotspots | Query-growth tests passed; exact SQL query counts and realistic load tests are not recorded |
| Dependency and CI security checks | Verified on CI run #14 | `pip-audit`, production `check --deploy`, MariaDB suite, migration drift and collectstatic passed for commit 463ed50 |
| Local regression baseline | Verified by owner after Pillow 13.0.0 | 653/653 tests; concurrency 5/5; system/migration/static/diff checks clean |
| Notification reliability | Partially complete | In-app records persist; email exceptions are logged; durable outbox/retry and deployed scheduler remain open |
| UI/UX responsive and accessibility | Not yet accepted | Requires browser walkthroughs and keyboard/screen-reader/contrast review |
| PostgreSQL compatibility | Not yet verified | Settings support PostgreSQL, but current test evidence is MariaDB; verify against the intended PostgreSQL service before database adoption |
| Production readiness | Not approved | SMTP, scheduler, private media persistence, backup/restore, cache table, staging, monitoring and rollback remain |
| Final acceptance | Open | Requires browser and staging evidence; do not merge/deploy without owner authorization |

### Current technical checkpoint

- Authorized branch: `feature/functional-audit-ui-ux-polish`.
- Latest local code verification reported at `463ed50`; later commits through `f06fb42` are documentation updates.
- Latest documentation checkpoint: `f06fb42`.
- Latest CI run independently verified: run #14 for commit `463ed50923a98a97651ee91013d0312616343620`. No CI success is claimed for the later documentation-only HEAD unless a run is explicitly observed.
- The project owner's intended later deployment components are Vercel, Cloudinary and Prisma Console/PostgreSQL. Deployment is deliberately out of scope until the audit and staging plan are accepted. Prisma Console is not Prisma ORM; Django's ORM remains the application data layer unless a separate architecture decision is made.

### Audit closure rule

The source-level audit and automated regression checkpoint can be considered complete for the inspected code paths. The overall product acceptance and production-readiness phases remain open until browser, PostgreSQL and staging/operational gates have evidence.

## Production email configuration hardening — 2026-12-06

The production email-backend configuration gap found in the source audit has been addressed in `config/settings.py`: production now rejects Django console, dummy and locmem backends. The CI workflow includes a negative configuration assertion, and `.env.example` documents the development-only console backend.

Commits: `a67aa01`, `9f686c2`, `0682ebd`, `fef10ff`.

Status: **implemented; latest CI execution pending**. Do not mark the guard verified until CI and owner-side checks run. Live provider delivery remains a staging requirement.

## Final branch and CI status — 2026-12-06

Latest application/configuration checkpoint: `fef10ff5d7e099fc6a4e246236e8aa28e13a1d90` on `feature/functional-audit-ui-ux-polish`; subsequent commits update documentation only. The production email-backend fail-fast guard and its CI negative configuration check are now committed. CI run #29 was cancelled by a subsequent push; run #34 for the latest checkpoint was pending at the time of review. No CI pass is claimed for this change yet.

The owner-reported 653/653 local suite and CI run #14 remain valid evidence for the preceding Pillow 13 code checkpoint, but must not be attributed to the newly changed settings/CI files. Re-run the relevant local checks and wait for a successful workflow before closing this small configuration-hardening verification item.


## Latest user-reported verification — 2026-12-06

On the authorized branch after pulling `bb66e59`, the user reported:
- `python manage.py check`: clean.
- `python manage.py makemigrations --check --dry-run`: no changes.
- `python manage.py test groups.test_mariadb_concurrency`: 5/5 passed.
- `python manage.py test --timing`: 653/653 passed.
- `python manage.py collectstatic --noinput`: successful.
- `git diff --check`: clean; working tree clean and synchronized.
- Production-mode negative configuration check with console email backend raised the expected `ImproperlyConfigured` message rejecting console/dummy/locmem email backends. This verifies the guard locally; it does not prove real SMTP delivery.

### Email verification UX follow-up

- Registration success, unverified login, resend success and resend-throttle feedback now explicitly tell users to check Spam/Junk as well as Inbox; successful-delivery messages advise marking the email "Not spam".
- Password-reset completion already includes spam-folder guidance.
- Regression assertions were added for registration, unverified login and resend feedback.
- Latest code commits: `1c1a48f`, `816729c`, plus the resend-throttle copy follow-up.
- These latest copy/test edits still require local focused account tests and a full suite run. GitHub Actions run #42 was observed in progress for the test commit; its final result must be checked.


## Route authorization inventory update — 2026-12-06

Added `docs/ROUTE_AUTHORIZATION_MATRIX.md` after reviewing the registered account, group and API URL configurations and the corresponding access-sensitive view paths. The document records authentication boundaries, owner/member/recipient scopes, public invitation data, requester-scoped support tickets, verified-active API permissions and the remaining adversarial/browser checks. It also records a low-priority design consideration: email verification currently uses a token-bearing GET endpoint, which automated email link scanners may prefetch.


## CI closure — email guard and verification-email UX

GitHub Actions run [#47](https://github.com/aalphablackk/ajo/actions/runs/47648696731) passed for code commit `5c735c424f4bacba8d32804727cf573fe79fd2f8`. The job completed successfully for dependency installation/audit, Django system checks, production settings and `check --deploy`, the explicit negative assertion that production rejects console/dummy/locmem email backends, migration drift, the full Django suite against MariaDB and production static asset build.

The full CI suite includes the new account-message assertions for Inbox and Spam/Junk guidance. This verifies the copy and template-message regression in CI; it does not establish live SMTP deliverability or inbox placement. Subsequent commits add documentation only.

### 2026-12-06 authorization follow-up
- Rechecked the state-changing group HTML handlers and API role/object scoping against the route authorization matrix.
- Confirmed multi-action form handlers write only in POST branches; dedicated state-changing endpoints use POST protection.
- Added regression tests for GET rejection on membership approve/reject and payout-dispute resolution. These tests are pending local/CI execution.
- No new authorization defect confirmed in this targeted source pass. Browser, staff/admin support and staging acceptance remain open.


## Authorization regression verification — 2026-12-06

The owner reports the following local command completed successfully after pulling the latest feature-branch updates:

```text
python manage.py test groups.tests.MembershipManagementTests.test_membership_decisions_require_post groups.tests.PayoutEndpointTests.test_resolution_endpoint_requires_post
Ran 2 tests in 1.396s
OK
System check identified no issues (0 silenced).
```

This verifies that membership approve/reject and payout-dispute resolution endpoints reject GET requests for the targeted cases. The working tree was reported clean and synchronized with `origin/feature/functional-audit-ui-ux-polish` immediately afterward. This is focused local evidence only; broader authorization, browser and staging acceptance remains open.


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


## Deployment architecture phase — 2026-12-06

- Owner-reported end-to-end functional workflow testing: **completed; owner confirms the application remains operational and reports no current workflow issue**.
- Latest documentation-head CI: GitHub Actions run #84 for commit `4bbf4bd80bd50e3083f3e89517e2c3cabe257eb0` completed successfully.
- Added `docs/DEPLOYMENT_ARCHITECTURE_DECISION.md` to record current-state code findings, hosting options, storage boundaries, region and scheduler implications.
- Proposed (not approved/provisioned): Railway web + Cron in Singapore, Prisma Postgres in Singapore, Cloudflare R2 private evidence bucket, optional Cloudinary for profile images and live SMTP provider.
- Vercel remains technically feasible but requires a serverless-oriented reminder trigger and durable external storage; its Python runtime is still documented as Beta.
- No deployment file, provider account, production database, object bucket, domain, live email credential or storage migration was created.
- Production readiness remains **OPEN / NOT APPROVED**. Functional acceptance does not establish live-provider, infrastructure, backup/restore, PostgreSQL, monitoring or rollback acceptance.
- Next: obtain approval of provider combination/domain/email/budget, then implement PostgreSQL connection compatibility and private object storage in separately tested slices. Preserve the current evidence access checks and `FileResponse` semantics.


## PostgreSQL compatibility CI — 2026-12-06

- Added a separate PostgreSQL 16 job to the existing GitHub Actions workflow while preserving the MariaDB job.
- The PostgreSQL job runs dependency installation/consistency, Django checks, migration drift check, the full suite and collectstatic under `DB_ENGINE=postgresql`.
- Renamed/documented the locking race test class as database-agnostic; it runs on backends supporting `select_for_update`, including PostgreSQL, and skips SQLite-like backends without that feature.
- **Status: implemented; CI result pending.** Do not mark PostgreSQL support verified until the new job passes against the exact branch-head commit.
- This is platform-neutral preparation; no provider was selected, no production DB was provisioned and no data was migrated.


## Local and CI acceptance checkpoint — 2026-12-06

- Owner-reported local checks on `26b7bda`: Django check clean; migration drift none; MariaDB concurrency suite 5/5; full suite 658/658; collectstatic was not rerun in this local report; diff check clean; branch clean and synchronized.
- GitHub Actions run [#90](https://github.com/aalphablackk/ajo/actions/runs/47666795286): PostgreSQL 16 full suite 658/658 and MariaDB 11.4 full suite 658/658; all jobs green.
- Owner confirms the end-to-end product workflows have been exercised and are still functioning normally.
- Added a product-facing root README that walks users through owner/member workflows. It is not a developer installation guide.
- Owner selected Vercel + managed PostgreSQL + Cloudinary. The earlier Railway/R2 direction is superseded.
- New implementation runbook: `docs/VERCEL_POSTGRES_CLOUDINARY_DEPLOYMENT_PLAN.md`.
- **Current phase:** product functional acceptance and cross-database CI baseline green; deployment engineering remains open.
- Remaining: Vercel serverless/WSGI/static validation, PostgreSQL URL handling, MySQL data/file migration rehearsal, Cloudinary authenticated evidence storage, protected Vercel Cron endpoint, real SMTP, restore testing, monitoring and rollback.
- Do not mark production ready or cut over until all of these have evidence.


## CineFlow Vercel reference analysis — 2026-12-06

- Inspected CineFlow `main` settings, WSGI, storage backend, model upload fields, requirements, root files and deployment-related commit history.
- Confirmed its code uses the standard Django root layout and does not commit `vercel.json` or `api/index.py`; current Vercel guidance auto-detects Django from `manage.py` / WSGI settings and runs `collectstatic` when `STATIC_ROOT` exists.
- Confirmed CineFlow uses `dj_database_url` to parse `DATABASE_URL` with SSL and `conn_max_age=600`; AjoCircle should use pooled/direct URLs but evaluate connection lifetime under serverless rather than copying 600 seconds automatically.
- Confirmed CineFlow's Cloudinary storage uses public image upload delivery; suitable for posters/profile photos but unsafe for AjoCircle payment evidence.
- AjoCircle should implement separate public profile-picture and authenticated financial-evidence storage; preserve existing Django evidence authorization and remote read/download behaviour.
- CineFlow repo contains no committed Vercel Cron schedule; AjoCircle needs a protected HTTP reminder endpoint and explicit Cron configuration.
- Detailed review: `docs/CINEFLOW_VERCEL_DEPLOYMENT_REVIEW.md`.
- No AjoCircle app code, provider credentials, Cloudinary settings or deployment resources changed in this review. This is an architecture/source-learning checkpoint only.

## 2026-12-06 — Deployment code checkpoint

- Implemented PostgreSQL `DATABASE_URL` parsing, production TLS enforcement, and serverless-safe default connection lifetime. Direct DB connections are reserved for local migrations/backups.
- Implemented public Cloudinary storage for profile pictures and authenticated Cloudinary storage for financial evidence. Existing evidence download authorization and private/no-store response headers remain in place.
- Added a dry-run-first legacy media migration command that preserves existing database file names and verifies Cloudinary uploads.
- Added a protected HTTP endpoint for the existing idempotent reminder service plus a Vercel Cron schedule at 19:00 UTC each day.
- Added the owner deployment runbook with Windows commands, environment settings, MySQL fixture export, PostgreSQL import, Cloudinary media migration, Preview tests and cutover checks.
- CI on the exact implementation commit is still a release gate. Live Cloudinary, PostgreSQL provider, Vercel runtime, SMTP and data/media cutover remain unverified.


### Transaction-mode PostgreSQL pool compatibility — 2026-12-06

- Production URL connections default to transaction-pool-compatible mode: `DISABLE_SERVER_SIDE_CURSORS=True`, Psycopg `prepare_threshold=None`, and zero persistent connection lifetime.
- The PostgreSQL CI job now exercises the `DATABASE_URL` parsing branch and transaction-pool compatibility options.
- Local development defaults to direct/unpooled mode, appropriate for the owner's local database migration/import session.
- Validate against the selected managed provider's actual pooler before production cutover.
