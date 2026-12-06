# Functional audit and UI/UX polish work log

## Branch

`feature/functional-audit-ui-ux-polish`

Base: `ab6c0ba8c2a40b51885d149026921907ee138632`

## Completed in the first implementation slice

### Guided public landing page
- Reworked the homepage as a step-by-step AjoCircle product tour.
- Added a compact lifecycle overview and clearer first-time visitor introduction.
- Explained owner, member and recipient responsibilities.
- Clarified that the owner records a payout and the recipient confirms receipt or raises a dispute.
- Explained that existing-Ajo history import is optional and that groups can start tracking from now.
- Added a plain-language financial-use disclosure: the group transfers money directly; AjoCircle does not receive, hold, safeguard or transfer group funds.
- Updated public navigation labels to make the product tour and role guide easier to discover.
- Added a dedicated responsive stylesheet for the landing page rather than adding more broad overrides to the main application stylesheet.
- Replaced hard-coded public logo paths with Django static template references.

### Audit documentation
- Added `docs/FUNCTIONAL_UX_SECURITY_AUDIT.md` with source-review findings, risk priorities, test/QA acceptance gates and limitations.
- The existing `docs/PRODUCT_AUDIT.md` remains useful historical context. The new audit should be updated as each finding is inspected and resolved.

## Commits

- `8876015` — feat(landing): turn homepage into guided AjoCircle tour
- `e16db4c` — style(landing): add responsive guided tour styles
- `8bee832` — style(landing): link tour styles and clarify public navigation
- `a1841b9` — docs(audit): add functional UX and security audit baseline

## Verification status

No local test suite or browser was run by the remote source-editing workflow. Do not treat the above commits as tested.

The developer should run the focused checks and full suite locally after pulling. The homepage must also be inspected at mobile, tablet and desktop widths, in both anonymous and authenticated states.

## Next implementation slices

1. Route/permission matrix and cross-group authorization tests.
2. Contribution/payout/round service invariant review and concurrency tests.
3. Dashboard actionable-task aggregation based on authoritative records.
4. Performance pass for dashboard, workspace, reports and long lists.
5. Template-by-template UI consistency, responsive and accessibility pass.
6. Production readiness evidence: private persistent storage, backups, scheduler, SMTP, CI and staging checks.

Do not merge until the test, manual QA and security acceptance gates in `FUNCTIONAL_UX_SECURITY_AUDIT.md` have been reviewed.


## Follow-up refinement — photographic hero and landing-page CSS

- Restored the existing community photograph at `static/images/landing/hero-community.jpg` in the first/hero section, matching the visual approach used by the previous landing page.
- Kept the new guided-tour message and call-to-action on the left, with the photo on the right on larger screens.
- Added two small floating labels over the photo to preview the group setup and round-tracking journey.
- Added an accessible image description, high fetch priority for the above-the-fold image, asynchronous decoding and a styled fallback if the image cannot load.
- Added responsive hero image, overlay, floating-card and caption rules to `static/css/landing-tour.css`.
- Confirmed that `templates/public_base.html` loads this dedicated stylesheet after the shared application and responsive stylesheets. The landing-page CSS is therefore included on the public homepage without adding page-specific rules to the global application stylesheet.
- Kept the image asset unchanged; it was already referenced by the pre-phase homepage at the baseline commit.

### Follow-up commits

- `4f7a62a` — feat(landing): restore community hero image in guided tour
- `9158b5a` — style(landing): add responsive photographic hero layout

### Verification status

The source edits are committed and pushed. The image path was confirmed from the pre-phase homepage source, but the image has not yet been visually checked in a browser on this branch. Run Django checks and inspect the homepage at desktop, tablet and mobile sizes before treating the visual work as verified.


## Follow-up refinement — clearer first-step onboarding

- Replaced the plain "START HERE" notice with a two-path onboarding panel.
- Added a clear path for people starting a group, with a direct account-creation link.
- Added a separate path for people who have been invited, explaining that they should sign in or register with the invited email and then open their invitation.
- Preserved the key product message that group membership does not require being a group owner.
- Added responsive card styling, restrained hover feedback and reduced-motion handling in `static/css/landing-tour.css`.
- Verified that the account registration and login URL names exist in `accounts/urls.py`.

### Follow-up commits

- `7bdf555` — Improve landing page first-step onboarding layout
- `b65c966` — Style clear landing page onboarding paths

### Verification status

The template and stylesheet updates are committed and pushed to the active feature branch. Django checks, automated tests and visual browser QA have not yet been run for this refinement.


## Follow-up refinement — preserve group invitations through authentication

### Expected user journey

- A visitor opens a group invitation link and chooses to sign in or create an account.
- The invitation URL is carried as a safe `next` destination through the login or registration form.
- If the account is not email-verified, the verification email link carries the same destination.
- After email verification, the user is returned to the sign-in page with the invitation destination intact.
- After successful sign-in, the user is redirected to the original invitation page and can submit their membership request.

### Implementation

- Added same-site redirect validation using Django's `url_has_allowed_host_and_scheme`; external redirect targets are rejected.
- Preserved the destination in login and registration forms and between the login/register links.
- Added optional destination support to verification email generation and queued delivery.
- Kept email verification as a separate step; verifying an address does not silently authenticate the user or submit a membership request.
- Updated the invitation page's account-creation link to carry its own invitation URL.
- Added tests for successful return navigation, unverified login email delivery, verification return navigation and rejection of external destinations.

### Verification status

The implementation and regression tests are committed and pushed. The tests have not yet been executed locally or in CI for this branch. Manual browser/email verification is also outstanding.

### Invitation redirect test assertion correction
- The focused auth test and full suite exposed a test-only failure: Django's `assertRedirects` followed a placeholder invitation URL and expected HTTP 200, although the test's purpose is to verify the login redirect target.
- Updated the test to use `fetch_redirect_response=False`, retaining assertions for the redirect response and exact destination without requiring a real invitation record.
- Local verification pending after pulling this commit; this is not evidence that the tests pass.

## Full source-audit pass — 2026-12-05

- Confirmed latest previously tested baseline on the user's local checkout: 42 API tests and 621 full-suite tests passed; Django system check and migration drift check passed; git diff --check was clean. These results predate the new withdrawn-cycle visibility fix below.
- Reviewed current branch settings/root URLs, group/account/API route inventories, group and account view paths, API serializers/permissions, major model constraints, contribution/payout services, historical import services, reminder scheduling, email notification handling, dashboard actions and selected templates.
- Found and fixed a member-visibility inconsistency in cycle_overview: ordinary members must have an active cycle participation, not merely an approved group membership. Added a regression test for a withdrawn participant.
- Added source-review findings to FUNCTIONAL_UX_SECURITY_AUDIT.md: historical date validation inconsistency, dashboard/historical-import/workspace query hotspots, synchronous best-effort email delivery, production media storage requirements and missing repository CI workflow.
- The new code and regression test have not yet been run locally. Do not treat this work as accepted until focused and full-suite checks pass.
- Audit remains in progress. Remaining source areas include a complete route-by-route authorization matrix, all model/service invariants and constraints, the remaining templates/static JavaScript and accessibility/responsive checks, query-count measurements, deployment/security configuration, dependency review and end-to-end browser/staging verification.


## Reporting query-growth optimization — 2026-12-05

### Scope
- Targeted `groups/reports.py`, the report tests in `groups/tests.py`, and this worklog plus the security audit.
- All changes are confined to `feature/functional-audit-ui-ux-polish`. Do not switch to or modify `master` or `main`.

### Implementation
- Added a shared batched active-round data loader using `select_related`, filtered `Prefetch`, and grouped contribution aggregates. It supports both one-member and owner-wide report contexts.
- Batched owner open-round verified/pending contribution totals.
- Batched owner member verified/pending/rejected totals and confirmed historical contribution totals by membership.
- Batched payout-round existence lookup for the not-recorded payout count.
- Added `test_owner_report_query_count_does_not_grow_with_approved_members`, which compares query counts before and after adding three approved active members.

### Verification and next steps
- GitHub source updates are present on the authorized feature branch.
- Local execution has **not** yet been performed. No claim of passing tests or measured query reduction is made.
- Pull the latest feature branch, run the focused report tests first, inspect the query-count assertion and exact output totals, then run the full test suite and Django/migration/diff checks.
- If the query-count test fails, diagnose the SQL captured by `CaptureQueriesContext` before relaxing the threshold. Do not weaken the test merely to make it pass.
- Record actual baseline/expanded query counts and the focused/full-suite results here after local verification.


## Reporting verification closure and dashboard performance audit — 2026-12-05

### Reporting verification (user-executed local results)
- User confirmed the focused command `python manage.py test groups.tests.ContributionServiceTests`: 38 tests passed in 9.863s; Django system check reported no issues.
- User confirmed `python manage.py test`: 628 tests passed in 203.652s; Django system check reported no issues.
- User confirmed `python manage.py check`: no issues.
- User confirmed `python manage.py makemigrations --check --dry-run`: no changes detected.
- User confirmed `git diff --check`: clean.
- User confirmed the local branch was up to date with `origin/feature/functional-audit-ui-ux-polish` and the working tree was clean at the checkpoint.
- The query-growth regression test is present in `groups/tests.py` and was included in the reported 628-test suite. The test compares baseline and expanded query counts after adding three approved active participants, with a maximum allowance of two additional queries.
- Actual baseline and expanded query counts were not printed or separately captured in the supplied test output. No numeric query reduction is claimed.
- These are user-executed results, not tests run by the remote GitHub editing session.

### Dashboard performance source audit
- Inspected `accounts/dashboard_actions.py`, `accounts/views.py`, and the relevant group view paths on the authorized feature branch.
- Confirmed two query-growth hotspots in `get_dashboard_actions(user)`:
  1. The overdue-round loop runs one grouped contribution aggregate and one approved-active-participant query for each overdue round, then iterates those participants.
  2. The active-cycle progression loop retrieves the current active round and next upcoming round separately for each active cycle.
- These patterns are source-confirmed N+1 risks. Runtime query counts and performance impact have not yet been measured.
- Next implementation: batch overdue-round contribution totals by round/participant, load approved active participants for all overdue cycles in one query, and prefetch active/upcoming platform rounds for all active cycles. Preserve the three-day overdue rule, daily-frequency exclusion, contribution status inclusion, participant eligibility, cycle status, round ordering and read-only behaviour.
- Add query-growth regression coverage before considering the dashboard performance item complete.

### Current verification boundary
- Reporting optimization: implementation present and included in the user's reported passing 628-test suite; query-count test passed by inclusion, but exact query totals remain unmeasured.
- Dashboard optimization: source audit complete; implementation and regression tests not yet applied.
- GitHub source inspection checkpoint: `c3a50ccd3e60eba40d91389633290ef045817756`.
- Branch remains `feature/functional-audit-ui-ux-polish`. No merge or protected-branch operation performed.


## Documentation continuity established — 2026-12-05

- Created `docs/PROJECT_HANDOVER.md` to centralize architecture, branch safety, verified results, known risks and exact next tasks. Commit: `751661ee0878e585dbb55f0516f9d8f87e41dda8`.
- Created `docs/PROJECT_PHASE_TRACKER.md` to track phase status and acceptance evidence. Commit: `4a5728876a2b1cb0bf49f9b011b0e6cbcc90d92b`.
- Updated the security audit and worklog to supersede the stale reporting-verification-pending note with the user's later 628-test verification.
- Dashboard source audit identified overdue-round and active-cycle progression query-growth patterns. No dashboard code has been changed and no dashboard tests have been run in this documentation pass.
- All GitHub writes targeted `feature/functional-audit-ui-ux-polish`; no protected branch was modified and no merge was performed.


## Dashboard action query batching — implementation and regression coverage — 2026-12-05

### Implementation
- Updated `accounts/dashboard_actions.py` to batch overdue contribution data:
  - Fetch overdue platform rounds for active owner cycles in one query.
  - Exclude daily-frequency cycles and apply the existing three-day threshold in the database filter.
  - Fetch all approved active participants across overdue cycles in one query.
  - Group pending and verified submission totals by round and participant in one aggregate query.
  - Preserve outstanding balance calculation, action payload fields, priorities and workspace destinations.
- Updated round progression preview:
  - Fetch active owner cycles with their groups in one query.
  - Fetch active/upcoming platform rounds for those cycles in one query with participant/user relations selected.
  - Preserve the first active round, first upcoming round after it, scheduled-date gate, final-round label and read-only behaviour.
- No financial mutation, reminder sending, payout processing or round advancement was introduced.

### Regression coverage added
- Added tests in `accounts/test_dashboard_actions.py` for:
  - Three-day overdue boundary and a two-day-not-yet-overdue case.
  - Daily-frequency exclusion.
  - Approved active participant inclusion and withdrawn participant exclusion.
  - Future next-round scheduled-date gate.
  - Stable dashboard query count when active cycles grow from one to five, while confirming five progression and five overdue actions are still produced.
- Existing action-centre tests continue to cover pending/verified submission balance semantics, member/owner visibility and final-round behaviour.

### Verification boundary
- GitHub implementation and tests are committed on `feature/functional-audit-ui-ux-polish`.
- The code has not been executed in the user's local Windows environment in this session.
- Focused dashboard tests, full suite, Django system check, migration drift check and `git diff --check` are still required before acceptance.
- The query-growth test asserts a constant total query count between one and five active cycles. Actual baseline/expanded counts will be recorded only after the user runs the test output.
- Implementation checkpoint: `ab827a48110620c733cc3f2fccb9058b2160ce85`.
- Regression test commits: `096985cd1700c3afd6cf41a4985bf4796dbdd494`, `9f5b390547468951076d74d4d769f219b8c4e2a7`.


## Dashboard action query batching — local verification closure (2026-12-05)

The user pulled the latest `feature/functional-audit-ui-ux-polish` branch and supplied the following local results:

- `python manage.py test accounts.test_dashboard_actions` — 18/18 passed in 4.051s.
- `python manage.py test` — 632/632 passed in 192.721s.
- `python manage.py check` — no issues.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `git diff --check` — clean.
- `git status` — clean working tree and branch up to date with origin.
- `git log -8 --oneline` confirmed the dashboard implementation, regression tests and documentation commits are present through `7702cb1`.

The query-growth assertion passed within the test runs, but the test output did not expose the actual SQL query counts. This closes the dashboard implementation's local functional-test gate; it does not constitute CI, browser, load or production verification.

### Next bounded slice
Inspect the historical import management view and supporting forms/services/models. Trace the per-round payout and contribution lookups, then add query-growth and validation regression tests before changing implementation. Preserve historical import optionality, permission boundaries, transaction safety, duplicate prevention, review/dispute events and financial semantics.


## Historical import query batching and service validation — implementation (2026-12-05)

### Source findings
- manage_historical_import repeated payout lookups multiple times per historical round, queried contribution records once per round, and rendered active participant choices independently for each contribution form.
- The review-readiness POST branch queried active participants and contribution existence inside nested historical-round/participant loops.
- Historical payout/contribution forms already rejected future dates, and correction services rejected future dates, but the initial record services did not enforce the same rule. Direct service callers could therefore bypass the form restriction.

### Implementation
- Batched historical payout loading into one query and mapped records by ajo_round_id; batched contribution loading into one query and grouped records by round.
- Reused one evaluated participant-choice list across all contribution entry/edit forms while retaining the cycle-scoped ModelChoiceField queryset for validation.
- Replaced nested review-readiness existence queries with one completed-round load, one active-participant load, one recorded-pair query and one payout-ID query; retained the previous all-payout count comparison semantics.
- Added future-date validation to record_historical_payout and create_historical_contribution so direct service calls enforce the same rule as forms and correction services.
- No contribution/payout amount calculations, historical partial-payment support, payout uniqueness, permission rules, review workflow, notifications or financial transfer behaviour were intentionally changed.

### Regression tests
- Added direct-service tests rejecting future historical payout and contribution dates.
- Added query-growth tests for the historical import workspace GET and review-readiness POST, comparing one round with five rounds and reporting the actual counts in assertion messages if the limit is exceeded.

### Verification boundary
- Implementation and tests are committed on feature/functional-audit-ui-ux-polish.
- Focused and full local test execution is pending. Do not mark this slice verified until the user runs the commands in the phase tracker.
- Next, verify the tests, inspect any captured SQL on failure, and then proceed to the group workspace payout funding-summary hotspot.


## Historical import verification and expanded end-to-end acceptance target — 2026-12-05

### User-reported local verification
- Pulled `feature/functional-audit-ui-ux-polish` from `7702cb1` to `631f73d` with fast-forward-only.
- `python manage.py test groups.tests.HistoricalContributionServiceTests groups.tests.HistoricalPayoutServiceTests groups.tests.HistoricalImportViewQueryGrowthTests` — 20 passed in 3.956s.
- `python manage.py test` — 636 passed in 369.172s.
- `python manage.py check` — no issues.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `git diff --check` — clean.
- `git status` — clean working tree; branch up to date with origin.
- Historical workspace and review query-growth assertions passed. Exact query counts were not printed, so no numerical reduction is claimed.
- These are user-reported local results. They do not substitute for browser walkthroughs, MySQL concurrency tests, staging email/scheduler checks or production verification.

### New overarching acceptance requirement from the product owner
The next phases must explicitly assure the entire workflow works from group creation through successful completion of every cycle round. This is now a release-critical workstream, not a late optional smoke test. We must trace and test registration, group creation, invitations/approvals, cycle setup and activation, correct round generation and recipients, contribution submission/partial payments/evidence/review/rejection/re-submission, payout recording/evidence, recipient confirmation/dispute/resolution, safe progression, final-round settlement and terminal cycle completion. Include optional existing-Ajo start-tracking/basic migration paths.

For each transition, document actor/role, preconditions, authoritative service, state changes, balance/recipient invariants, notification/audit side effects, idempotency/retry behaviour and negative cases. Build full lifecycle integration tests across multiple rounds; test critical concurrency/transaction behaviour on MySQL; walk through owner/member/recipient accounts in browsers; verify email and scheduled reminders in staging. A cycle must never advance early, skip or duplicate a round, pay the wrong recipient, remain stuck after valid settlement, or finish without the required evidence/confirmations. The final round must reach a stable completed state with no phantom next round.

A passing unit/full Django suite alone is not proof of 100% operational readiness. No 100% claim or release sign-off until the lifecycle acceptance matrix, integration tests, MySQL concurrency checks, role-based browser walkthroughs and staging operations checks are all evidenced. Document any remaining blocker explicitly.


## Group workspace payout funding-summary batching — implementation (2026-12-05)

### Source findings
- The payouts tab called `get_round_funding_summary` once per displayed round. Each call queried active participant count and separately aggregated verified and pending contributions.
- The view prefetched payout attempts and review events, but calling `.order_by()` on the related manager for every round caused a new query instead of consuming the prefetched cache.

### Changes
- Added a multi-round summary service that groups active participant counts by cycle and contribution totals by round/status. Only verified contributions count toward available payout funds; pending totals and outstanding balance semantics are unchanged.
- Kept the existing single-round service function and response shape for other callers.
- The payouts tab now batches summaries for all visible rounds and uses an ordered `Prefetch` for payout attempts plus review events.
- Added a regression test comparing owner payouts-tab query counts at one and five rounds, with explicit financial summary assertions for all five rounds.

### Verification boundary
- Source and test changes are committed on `feature/functional-audit-ui-ux-polish`: `955af93`, `265cd0b`, `da11b5e`.
- Local test execution has not yet been reported. Focused test, full suite, Django check, migration drift check and `git diff --check` remain required.
- The test asserts constant query count but does not print exact query counts unless it fails; record measured totals only if explicitly captured.
- End-to-end group-to-cycle lifecycle assurance remains a P0 release gate and is not satisfied by this optimization.


## Test runtime audit and shared-fixture optimization — implementation (2026-12-05)

### Baseline supplied by user
- `python manage.py test groups.tests.PayoutFundingServiceTests`: 56 tests in 16.771s.
- `python manage.py test`: 637 tests in 532.773s.
- `python manage.py check`: no issues.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.

### Findings and changes
- The shared `GroupTestBase` fixture created three users, a group, two memberships, a cycle and an owner participant in `setUp()` for every test method in more than 40 derived group test classes.
- The contribution workflow base additionally created an approved participant, active round and payment destination in `setUp()` for every test in its own and inherited test classes.
- Moved both stable fixture layers to Django `TestCase.setUpTestData()`. The client login remains per test. Django deep-copies class-level TestCase data onto each test instance, preserving normal mutation isolation and rollback semantics.
- No test methods were removed or skipped, no assertions were relaxed, and no production code was changed.

### Verification boundary
- Implementation committed on `feature/functional-audit-ui-ux-polish`; focused and full test execution is pending.
- Compare full-suite runtime against the 532.773s user-reported baseline. Do not claim a speedup until measured.
- If the move changes callback behaviour, leaks mutable state, or fails tests, investigate and correct it.
- Consider Django `--timing` for database-setup/runtime breakdown and benchmark `--parallel 4` separately; do not enable parallel execution by default until the MySQL test database supports cloning and the run is stable.
## Test-suite runtime optimization — user verification and profiling instrumentation (2026-12-05)

### User-executed verification
- Focused group/contribution/payout/round-progression command: 276 tests passed in 64.943s.
- Full suite: 637 tests passed in 222.105s, compared with the prior 637-test baseline of 532.773s. This is a 58.3% wall-time reduction on the user's local environment.
- Django system check: clean.
- Migration drift check: no changes detected.
- git diff --check: clean.
- git status: clean; authorized feature branch synchronized with origin.
- All 637 tests remain enabled. No production code was changed by the shared-fixture optimization.

### Parallel runner investigation
- The optional python manage.py test --parallel 4 --timing attempt failed before executing tests, during Django's MySQL test database clone.
- Windows raised FileNotFoundError: [WinError 2] from subprocess.Popen in Django's MySQL database creation backend. The missing executable must be identified from the local MySQL client installation/PATH before retrying.
- Serial execution remains the only verified test-runner configuration. Parallel mode is not enabled or recommended as the default.

### Per-test profiling utility
- Added config/test_runner.py, an opt-in DiscoverRunner subclass that times each test method and prints the 20 slowest test classes plus the 30 slowest methods.
- It does not change test discovery, assertions, database setup, fixture semantics or production settings.
- Commit: 09ea28210c4c20a05ebbd12fbff786c1b8666b36 (test(perf): add serial test timing profiler).
- Profiling has not yet been executed locally. Run:
  python manage.py test --testrunner=config.test_runner.ProfilingDiscoverRunner
- Use the measured output to select the next optimization target. The current verified full-suite baseline is 222.105s; do not infer slow classes from cumulative suite runtime alone.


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

Reviewed the current feature-branch source for account/group entry points, membership transitions, cycle creation and participant configuration, rotation confirmation, activation, contribution submission/review, payout recording/recipient review/dispute resolution, round advancement, existing-Ajo onboarding, notification email and scheduled reminders.

The main lifecycle building blocks exist and have dedicated service/view/API test coverage. Coverage is currently distributed across test classes (including `GroupCreationParticipationTests`, `MembershipManagementTests`, `RotationManagementTests`, `NewCycleActivationTests`, `ContributionServiceTests`, `PayoutFundingServiceTests`, `PayoutReviewServiceTests`, `RoundAdvancementServiceTests`, `PayoutEndpointTests`, `ExistingAjoStartTrackingTests` and `BasicExistingAjoMigrationTests`). The inspected test index does not show one connected multi-round integration test spanning the complete lifecycle and final reports. This is an acceptance evidence gap; it does not establish that the application workflow is broken.

Important product rule flagged for sign-off: `advance_round` explicitly permits advancing an underfunded round and allows outstanding contribution collection to remain open. The final scheduled round marks the cycle `COMPLETED` even if its payout remains unsettled. Existing tests assert these behaviours. The product must define whether “completed” means rotation completed or financially settled. No code change was made because changing this rule would alter financial workflow semantics.

Operational follow-ups: notification email runs after commit and logs delivery exceptions, but no durable retry/outbox was identified in the inspected path; the reminder command documents a daily 8:00 PM Africa/Lagos schedule, but deployment scheduling is not proven by repository source. Real MySQL concurrency, browser role journeys, staging email/scheduler and private evidence checks remain outstanding.

Detailed source mapping, existing test classes, policy decision and acceptance gates are recorded in `docs/END_TO_END_LIFECYCLE_AUDIT.md`. Next work: build the connected multi-round lifecycle integration test without weakening existing tests or changing financial semantics before policy sign-off.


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


## MariaDB concurrency verification — 2026-12-06

The user ran the new concurrency module and full regression suite on the authorized feature branch:

- Python compilation of `groups/test_mariadb_concurrency.py`: passed.
- Focused concurrency tests: **4/4 passed** in 2.826s; four tests discovered, no skips reported.
- Full serial Django suite: **652/652 passed** in 58.380s (62.353s total including database setup/teardown).
- Django system check: clean.
- Migration drift check: no changes detected.
- `git diff --check`: clean.
- Working tree clean and synchronized with origin at `be7042a` before this documentation update.

This verifies the four implemented concurrent scenarios against the configured MariaDB-backed Django test setup: participant contribution cap, duplicate payment reference, single open payout attempt and competing round advancement. It supersedes the earlier pending-verification entry in the concurrency test workstream.

Next: test the contribution-verification versus payout-recording race, then review deadlock/timeout recovery, transient retry/idempotency and multi-process traffic. Browser, staging and production operational gates remain outstanding.


## Follow-up MariaDB race test added — 2026-12-06

Added a fifth concurrency regression test for contribution verification racing with payout recording. It exercises the shared transaction lock path with one pending final contribution. The valid outcomes are explicit: payout may be created only if verification commits first and the payout sees full funding; otherwise payout recording must reject and leave no payout row. In either case the contribution verification must persist and the round must be fully funded after both workers finish.

The prior four concurrency tests and 652-test suite had passed before this addition. This fifth test is **pending user-side local execution**; expected expanded discovery is five focused tests and 653 total tests. No pass is claimed yet.


## Expanded MariaDB concurrency verification — 2026-12-06

The user reports successful local execution after pulling `a30cee6`:

- Focused concurrency module: **5/5 passed** in 2.789s, all five discovered with no skips reported.
- Full serial suite: **653/653 passed** in 41.756s (45.578s including database setup/teardown).
- Python compilation, Django system check, migration drift check and `git diff --check`: passed.
- Working tree clean and synchronized on the authorized feature branch.

The fifth test covers contribution verification racing with payout recording. It verifies that the payout transaction cannot create a payout against a pool that is not yet fully verified. All five current concurrency scenarios are now locally verified. Remaining reliability investigation: deadlock/lock-timeout recovery, retry/idempotency under transient failures and multi-process behaviour; browser/staging/production acceptance remains separate.

## 2026-12-06 — consolidated audit and handover reconciliation

- Re-inspected current-branch account/group/API routes, object-scope checks, API permissions and serializers, evidence storage/validation/download paths, lifecycle services, notification/reminder code, production settings and CI workflow.
- Confirmed the inspected API uses authenticated, active, email-verified session users; group/cycle/financial records are scoped by owner, approved membership, active participation or designated recipient as appropriate.
- Confirmed evidence downloads are authenticated and role-scoped; private evidence storage does not expose public URLs.
- Reconciled historical pending notes against the owner-reported 653/653 local suite, 5/5 MariaDB concurrency run, Pillow 13.0.0 and CI run #14.
- Recorded open findings: production email backend should fail fast for console/dummy/locmem; PostgreSQL must be tested before adoption; email retry/outbox, PDF hardening, reminder/list scale and browser accessibility remain follow-up gates.
- Updated the functional/security audit, lifecycle audit, test harness notes, MariaDB concurrency notes, production audit, phase tracker and project handover. Existing historical entries were retained; new sections explicitly supersede stale pending statements.
- No application code or financial behaviour was changed in this documentation checkpoint.
- Deployment remains out of scope. Owner's intended later stack is Vercel, Cloudinary and Prisma Console/PostgreSQL; do not add Prisma ORM to Django by assumption.
- Authorized branch only: `feature/functional-audit-ui-ux-polish`.

## 2026-12-06 — production email backend fail-fast guard

- Closed the source-level configuration gap that allowed a non-delivering email backend to be selected in production.
- Added fail-fast rejection for Django console, dummy and locmem backends when `ENVIRONMENT=production`.
- Added a CI negative configuration assertion and clarified the local-only console backend in `.env.example`.
- Commits: `a67aa01`, `9f686c2`, `0682ebd`, `fef10ff`.
- CI execution for the latest code/config checkpoint is pending; no local pass is claimed.
- No changes to financial semantics or database schema.


## Email verification delivery guidance — 2026-12-06

- Updated the post-registration success message to tell users to check both Inbox and Spam/Junk for the verification link.
- When a verification email is sent or a resend is rate-limited, the feedback message now explicitly points users to Spam/Junk. Where the message confirms delivery, it also advises marking the message as "Not spam" so future AjoCircle messages can reach the inbox.
- The unverified-login flow includes the same spam-folder guidance.
- Password-reset completion already tells users to check the inbox and spam folder; retained that behaviour.
- Added regression assertions for registration, unverified login and authenticated resend feedback.
- Implementation commits: `1c1a48f` (registration/login/resend copy), `816729c` (regression assertions), plus the resend-throttle copy follow-up.
- Verification: pending local focused account tests and full regression suite on the updated branch. GitHub Actions run #42 was observed in progress for the test commit; check its final result before marking CI verified.


### CI verification — Spam/Junk guidance and production email guard

GitHub Actions [run #47](https://github.com/aalphablackk/ajo/actions/runs/47648696731) passed for code commit `5c735c424f4bacba8d32804727cf573fe79fd2f8`. The successful MariaDB job included dependency auditing, Django checks, production `check --deploy`, the negative production email-backend assertion, migration drift, the full Django suite and collectstatic. The full suite includes the new Spam/Junk guidance assertions. Real SMTP delivery and inbox placement remain staging checks.


## 2026-12-06 — POST-only authorization regression tests verified

- The owner ran the focused membership decision and payout-dispute resolution GET-rejection tests.
- Result: 2 tests passed in 1.396s; Django system check reported no issues.
- The local working tree was reported clean and synchronized with the authorized feature branch afterward.
- This confirms the two newly added regression tests; comprehensive browser, adversarial and staging acceptance remains outstanding.


## 2026-12-06 — consolidated source audit and regression verification

- Changed email verification so GET only renders a confirmation page and POST performs the account-state change; added regression tests for GET non-mutation, valid/invalid token handling and safe redirect handling.
- Corrected registration and verification-resend feedback to report actual delivery failure; resend failure releases the throttle.
- Added support privacy regression proving requester sees public staff replies but not internal notes.
- Replaced remaining hard-coded static logo paths in the shared/public/auth templates, added explicit button type in cycle overview, and corrected `extends` tag order after CI exposed the template syntax regression.
- Changed button loading indicator construction to treat the label as text instead of an HTML fragment.
- Static review covered all 68 templates and the principal production Python modules; no missing POST CSRF tokens, broken named template route references or listed dangerous dynamic execution/raw-SQL patterns were found in the inspected scope.
- GitHub Actions run #77 passed 658/658 tests in 18.813s against MariaDB; dependency audit, Django checks, production deployment checks, email-backend guard, migration drift and collectstatic also passed.
- Scope limitation: no live browser/device, screen-reader, SMTP/provider, scheduler, PostgreSQL, persistent media, backup/restore, monitoring or rollback test was available in this source-only audit pass. Overall release approval remains open.


## 2026-12-06 — deployment architecture assessment

- Owner confirmed end-to-end application workflows have been exercised and remain operational; no current functional issue reported. Existing manual workflows are not being repeated without a new defect.
- Reviewed current `config/settings.py`, `requirements.txt`, `groups/storage.py`, evidence download views and account/group upload fields on the authorized feature branch.
- Confirmed the current private evidence implementation is local FileSystemStorage rooted at `PRIVATE_MEDIA_ROOT`; evidence views authorize owner/submitter/recipient before opening files and returning FileResponse.
- Confirmed Cloudinary is installed but not configured as default storage; profile pictures still use a normal Django ImageField and local default storage.
- Confirmed Django PostgreSQL backend/psycopg are present, but the current settings read individual DB_* variables rather than Prisma's pooled/direct connection strings.
- Evaluated Railway, Vercel, Prisma Postgres and Cloudflare R2 using current official provider documentation.
- Recommended (pending owner approval): Railway Django web service + Cron in Singapore; Prisma Postgres in Singapore; private R2 object storage for contribution/payout evidence; Cloudinary only as a separate optional profile-image integration.
- Calculated the existing 20:00 Africa/Lagos reminder target as 19:00 UTC for Railway Cron.
- Documented the full proposal, alternatives, security constraints, current repository gaps and implementation sequence in `docs/DEPLOYMENT_ARCHITECTURE_DECISION.md`.
- No provider accounts were provisioned, no deployment code was written, no secrets were collected and no production data/storage was migrated.
- Production remains not approved until provider choice, PostgreSQL/storage migration, live email, scheduler, backup/restore, staging, monitoring and rollback are evidenced.


## 2026-12-06 — PostgreSQL CI compatibility coverage

- Added an independent PostgreSQL 16 service job to `.github/workflows/ci.yml`; the existing MariaDB 11.4 job and dependency audit remain in place.
- PostgreSQL job uses Django's existing `DB_ENGINE=postgresql` settings and runs `pip check`, Django system checks, migration drift, full test suite and collectstatic.
- Updated the locking/concurrency test module documentation and class naming because its `skipUnlessDBFeature("has_select_for_update")` guard is not MariaDB-specific; these scenarios can also execute on PostgreSQL.
- No production database, hosting provider, credentials, object bucket or user data was changed.
- PostgreSQL CI result is pending; database compatibility must not be claimed until that exact job passes, followed by staging validation against the chosen managed PostgreSQL service.


## 2026-12-06 — product README, local acceptance and owner-selected deployment stack

- Owner-reported local verification after pulling `26b7bda`: system check clean; migration drift none; five concurrency tests passed in 9.964s; full Django suite 658/658 passed in 174.243s (186.842s including DB setup/teardown); diff check clean; branch clean and synchronized.
- GitHub Actions run #90 passed both database jobs for `26b7bda`: PostgreSQL 16 658/658 (17.203s) and MariaDB 11.4 658/658 (19.670s). MariaDB job also passed pip-audit, production checks, email backend negative guard, migration drift and collectstatic; PostgreSQL job passed system checks, migration drift, full suite and collectstatic.
- Added root `README.md` as a user-facing product walkthrough, not a developer setup/clone guide.
- Owner selected Vercel + managed PostgreSQL + Cloudinary. The former Railway + Prisma/R2 proposal is superseded.
- Added `docs/VERCEL_POSTGRES_CLOUDINARY_DEPLOYMENT_PLAN.md` to cover serverless constraints, pooled/direct PostgreSQL URLs, MySQL migration, file migration, Cloudinary authenticated financial evidence, Vercel Cron, staging and rollback.
- Reaffirmed that financial evidence must remain authenticated/private and continue to be protected by existing Django owner/submitter/recipient authorization. Cloudinary default public delivery is unsuitable for payment evidence.
- Reaffirmed that MySQL SQL dumps are backups, not directly portable PostgreSQL restore artifacts; data migration needs a rehearsed Django fixture/ETL into a schema created by Django migrations.
- No provider credentials, Vercel project, Cloudinary media, target database or production deployment was created during this documentation stage.


## 2026-12-06 — CineFlow Vercel deployment reference review

- Reviewed the public `aalphablackk/Cineflow` main branch, including `setup/settings.py`, `setup/wsgi.py`, `setup/storage.py`, `requirements.txt`, root files and every application model module.
- Reviewed deployment-related history: `b5c14ed` production settings, `c09fdeb` static configuration, `b594522` Cloudinary storage, and `0c7b8c0` profile image support.
- Confirmed the reference source has root `manage.py`, `WSGI_APPLICATION`, `STATIC_ROOT`, PostgreSQL `DATABASE_URL` parsing through `dj-database-url` with SSL required, and a custom Cloudinary public image storage class.
- No `vercel.json`, `api/index.py`, `.vercelignore`, `.python-version`, `.env.example` or GitHub Actions workflow was found in CineFlow's inspected `main` tree. Its README lists a Vercel demo URL, but Vercel dashboard configuration and deployment health could not be verified from source.
- Current Vercel Django guidance supports auto-detection from root `manage.py`, reading `WSGI_APPLICATION`/`ASGI_APPLICATION`, and auto-running `collectstatic` when `STATIC_ROOT` is present. AjoCircle has these root Django/WSGI/static elements already.
- Confirmed CineFlow's custom storage uploads `resource_type="image"` without authenticated delivery type, so its profile/poster images are public. It does not provide private receipt storage or remote file-open handling.
- Recommended database URL parsing with pooled runtime URL and direct migration URL; flagged CineFlow's `conn_max_age=600` for explicit testing, not blind reuse.
- Recommended separate Cloudinary policies: public profile images versus authenticated private contribution/payout evidence with protected retrieval and existing Django role checks. PDF delivery requires explicit account-level testing.
- Confirmed no Vercel Cron configuration in the reference repository. AjoCircle's protected reminder route and `vercel.json` schedule remain separate work.
- Added `docs/CINEFLOW_VERCEL_DEPLOYMENT_REVIEW.md` and updated the deployment runbook, handover, phase tracker, production audit and worklog.
- No AjoCircle application code, cloud resources, environment secrets, uploaded assets or production database was changed.

## 2026-12-06 — Vercel deployment implementation

- Added PostgreSQL URL parsing and production TLS through `dj-database-url`; Vercel should use the provider's pooled `DATABASE_URL`, while local migration/backup sessions use the direct URL.
- Cloudinary is integrated as two separate storage paths: public profile image delivery and authenticated private contribution/payout evidence. Private evidence is proxied through authorized Django views, which continue to add `Cache-Control: private, no-store` and existing role restrictions.
- Removed the requirement for a persistent local private-media disk in production.
- Added the `migrate_local_media_to_cloudinary` management command with dry-run default, path-traversal protection, missing-file preflight, deterministic public IDs, authenticated receipt uploads, Cloudinary byte-size verification and rerun-safe conflict checks.
- Added protected Vercel Cron endpoint and schedule (daily 19:00 UTC), reusing the existing idempotent reminder service.
- Added `.python-version`, `vercel.json`, updated `.env.example`, CI production-check fixtures and `docs/VERCEL_DEPLOYMENT_RUNBOOK.md`.
- No user secrets, provider accounts, production database, Cloudinary assets or Vercel deployments were changed. CI and provider-backed Preview verification are pending.


### Pooled PostgreSQL settings — 2026-12-06

Added explicit transaction-pool compatibility for the production serverless connection: disable server-side cursors and Psycopg auto-prepared statements unless the provider confirms support. PostgreSQL CI now exercises the database URL parsing branch with pooling compatibility enabled. Local direct migrations use unpooled mode. Actual managed-provider verification remains open.


### Backup artifact protection — 2026-12-06

- Added `deployment-backups/`, `*.sql`, `*.dump` and `*.bak` to `.gitignore`.
- Added `.vercelignore` to prevent local media/private evidence, deployment backups and build artifacts from entering the Vercel bundle.
- Expanded the deployment runbook with a password-prompting Windows `mysqldump` command and local secret-generation commands. No backup files or secrets were generated or committed.


### Local PostgreSQL cache-table preparation — 2026-12-06

- Made the database cache backend configurable in development as well as production, while preserving production's fail-closed requirement for shared database caching.
- The PostgreSQL rehearsal runbook now instructs setting `CACHE_BACKEND=database` locally before creating `django_cache`, and specifies `createcachetable django_cache`.
- Added Cloudinary PDF delivery verification to the media checklist. Keep authenticated evidence protected; do not resolve PDF delivery restrictions by making assets public.
