# End-to-End Lifecycle Audit — Source Review Checkpoint

- Review date: 2026-12-05
- Repository: `aalphablackk/ajo`
- Authorized branch: `feature/functional-audit-ui-ux-polish`
- Reviewed ref: `c0ce64f121cc38b386db53fe6bcb76d1923ceebc`
- Method: GitHub source inspection of group/account/API views and URLs, group services/models, notification email/reminder code, and the current Django test index.
- Scope limitation: source review only. No local execution, live browser session, real MySQL concurrency run, staging email/scheduler verification, or production configuration verification was performed during this checkpoint.

## Executive finding

The repository contains the main building blocks for the AjoCircle lifecycle. The workflow is not yet accepted end-to-end: relevant coverage is distributed across service, view, endpoint, API and notification test classes. The inspected test index does not show one integration test that creates a group, configures and activates a multi-round cycle, completes member contribution review and payout handling across rounds, and verifies the terminal cycle/report state in one connected scenario.

This is a coverage/evidence gap, not proof that the workflow is broken. The next implementation step is a lifecycle integration test suite and a traceable role/state acceptance matrix.

## Lifecycle traceability matrix

| Stage | Source entry points / authoritative logic | Existing test evidence found | Checkpoint |
|---|---|---|---|
| Account registration and verification | `accounts/views.py`, `accounts/urls.py`, account email verification services | Account test modules exist; this pass did not trace every registration/verification branch | Partial source review |
| Owner authorization and group creation | `groups/views.py:create_group`; creates group, owner membership, first cycle and optional owner participant atomically | `GroupCreationParticipationTests`, group creation tests | Source path identified; cross-stage integration pending |
| Invitation, join request and approval | `invitation_detail`, `request_to_join`, `approve_member`; approval is locked and adds a participant while the first cycle remains editable | `MembershipManagementTests`, notification tests | Isolated coverage present |
| Membership removal/rejoin | `remove_member`, `readd_member`; history and rotation invalidation paths | `MembershipRemovalTests`, `MembershipRejoinTests`, existing participant removal tests | Isolated coverage present |
| Cycle configuration and participants | `create_cycle`, participant management and cycle forms | `CycleCreationTests`, owner participation and existing-Ajo participant tests | Isolated coverage present |
| Rotation generation and confirmation | `manage_rotation`, `generate_random_rotation`, `confirm_rotation` | `RotationManagementTests` | Isolated coverage present |
| Activation and round creation | `activate_cycle` delegates to `activate_new_cycle` or existing-Ajo finalization; service locks group/cycle/participants and creates the full scheduled round set atomically | `NewCycleActivationTests`, `ActivateCycleViewTests` | Isolated coverage present |
| Contributions and evidence | `contribution_submit`, `submit_contribution`; service enforces participant ownership, approved membership, active collection, payment reference uniqueness and remaining obligation | `ContributionServiceTests`, contribution endpoint/API tests | Isolated coverage present |
| Contribution review and resubmission | `verify_contribution_submission`, `reject_contribution_submission`; review events and notifications are written; rejected amounts no longer count against the obligation | Contribution service/view/API tests | Rejection and partial-payment coverage present; one full-cycle retry path still needs integration proof |
| Payout funding and recording | `get_round_funding_summary`, `record_payout`; only verified contributions fund a payout and payout amount must equal the expected pool | `PayoutFundingServiceTests`, API payout workflow tests | Isolated coverage present |
| Recipient confirmation and dispute | `confirm_payout`, `dispute_payout`, `resolve_payout_dispute`; recipient/owner authorization and review events are enforced | `PayoutReviewServiceTests`, `PayoutEndpointTests`, API payout workflow tests | Isolated coverage present |
| Round advancement and final cycle state | `end_cycle_round` delegates to `advance_round`; owner-only, scheduled-date check, current/next round locks and notifications | `RoundAdvancementServiceTests`, `RoundProgressionEndpointTests`, notification tests | Isolated coverage present; policy decision below |
| Existing-Ajo onboarding | Standard start-tracking path; basic migration records already-paid participants without fabricated financial records; detailed import has separate review/finalization workflow | `ExistingAjoStartTrackingTests`, `BasicExistingAjoMigrationTests`, historical import suites | Separate paths have tests; connected journey pending |
| Notifications and reminders | `notification_email.py` sends after commit and logs delivery exceptions; `send_contribution_reminders` management command delegates to reminder service | Notification/reminder tests exist | Code path identified; persistent retry/outbox and deployed scheduler not verified |
| Reports and audit history | Group financial report, contribution/payout review-event models and history views | Report and history tests exist | Final-cycle report consistency needs integration assertion |

## Material lifecycle policy decision: progression versus financial settlement

The current service explicitly documents that payout settlement is independent of round progression. The source and existing tests confirm:

- An owner may advance a round even when the previous round is underfunded.
- Outstanding contribution collection can remain open after a round is marked completed.
- Late contributions may still be submitted to a completed round while its collection remains open.
- The final scheduled round can mark the cycle completed without payout settlement.

Relevant tests include:
- `RoundAdvancementServiceTests.test_round_advances_even_when_previous_round_is_underfunded`
- `RoundAdvancementServiceTests.test_member_can_submit_late_contribution_to_completed_open_round`
- `RoundAdvancementServiceTests.test_final_round_completes_cycle_without_payout_settlement`

This is deliberate behaviour in the current code, not an accidental inference. It must be reconciled with the product's desired meaning of “cycle completed” before release acceptance. Two distinct concepts may be needed:
1. **Rotation completed:** all scheduled recipient turns have been opened/closed.
2. **Financially settled:** all contribution obligations and payout confirmations/disputes are resolved.

Do not change this behaviour until the product rule is confirmed. A strict financial-settlement gate would be a material workflow change and needs explicit requirements, migration/backward-compatibility consideration and dedicated tests.

## Additional reliability observations

- Notification emails are dispatched from `transaction.on_commit`; exceptions are logged and do not roll back the Ajo record. This protects financial writes but does not provide durable retry/outbox delivery.
- The reminder management command documents a daily 8:00 PM Africa/Lagos schedule. The repository source does not prove that a production scheduler is configured or monitored.
- Service methods use database transactions and a consistent group/cycle/round lock order in several critical contribution, payout and advancement paths. This is not equivalent to a successful concurrent-request test on the production MySQL engine.
- Existing test coverage is extensive, but independent unit/service/view/API tests do not prove a complete multi-actor browser journey.

## Release-critical work remaining

1. Confirm the business meaning of cycle completion versus financial settlement.
2. Add one connected multi-round integration test covering owner/member/recipient roles, contribution partial payment, rejection and resubmission, verification, payout recording, recipient confirmation, a dispute/resolution branch, round advancement, final-round state and reports/history.
3. Add negative-path assertions: unauthorized actors, removed/pending members, duplicate references, repeated actions, wrong group/cycle/round object IDs, premature activation/advancement and retry/idempotency.
4. Assert round count/order/recipient/date/status, contribution totals/outstanding balances, payout attempt uniqueness, review events, notifications and final state.
5. Exercise locking/concurrency against MySQL; SQLite or ordinary sequential TestCase runs are not substitutes.
6. Walk through the workflow in real browsers as owner, member and payout recipient at mobile, tablet and desktop widths.
7. Verify staging email delivery, reminder scheduler execution, private evidence access, failure visibility and recovery.
8. Keep production readiness and final acceptance blocked until evidence is recorded.

## Next implementation slice

Start with the lifecycle integration test harness using the existing test fixtures and service contracts. Keep tests on the authorized feature branch. Do not weaken or delete existing tests, change financial semantics, or claim release readiness without the evidence above.


## Contribution eligibility policy update — 2026-12-05

The product owner confirmed that a new round may start while individual members still owe money, but each member must clear their own earlier-round contribution obligations before submitting to a later round. Settlement is per member and per cycle; one member's debt does not block another member.

Implementation added to `groups/services.py`:
- The authoritative `submit_contribution` service checks completed earlier rounds in the same cycle before accepting a submission for a later round.
- Only `VERIFIED` live contribution submissions count toward earlier-round settlement. Pending and rejected submissions do not.
- Verified partial payments aggregate toward the round's required contribution amount.
- A member can still submit against an earlier completed round while that round's collection remains open.
- Reviewed detailed historical imports in READY/COMPLETED state use their recorded historical contribution amounts. Basic migration is excluded because it intentionally does not collect per-member historical contribution amounts.
- The check is server-side and runs under the existing group/cycle/round transaction lock sequence. Round advancement remains independent of an individual member's arrears.

Regression coverage added in `PriorRoundContributionEligibilityTests`: pending does not clear debt, rejected does not clear debt, owner verification clears debt, multiple verified partial payments aggregate, one member's debt does not block another, and an unpaid earlier round blocks a later round.

Verification is pending local execution. Do not mark the lifecycle gate complete until focused tests, the full suite, system/migration checks, and the wider lifecycle acceptance evidence are recorded.


### Implementation checkpoint and verification handoff — 2026-12-05

- Service implementation: `1c3d4f6343319c296c9de574248607c505b7f4cb`.
- Eligibility regression tests: `543b7ea1f5b51a090ff4979ad6adba76c6f102b6` (with fixture-isolation and multi-round setup commits immediately preceding it).
- The live-only path avoids querying historical import state when the cycle has no historical rounds.
- Added explicit coverage for reviewed detailed historical records counting toward settlement, unpaid detailed historical rounds blocking later contributions, and basic migration not inventing contribution debt.
- Local test execution has not been performed by this assistant. Focused tests, full suite, Django system check, migration check and diff check remain pending user-side verification.
- The repository returned no push-triggered workflow runs for the service checkpoint; do not infer CI success.


### Focused-test harness correction — 2026-12-05

The first local run of `PriorRoundContributionEligibilityTests` reported 6 errors because the new test class used `self.submit()` without defining that helper after being based directly on `GroupTestBase`. This was a test-harness error; the existing 82 contribution/round-advancement tests passed in the separate run (user-reported). Added the missing helper in `groups/tests.py` (commit `ef3b6c241ab18294f01e61594415cae01a10409e`). The nine focused tests must be rerun before treating the policy implementation as verified. No claim of full-suite verification is made.


### Contribution arrears verification result — 2026-12-05

The user-reported local verification is complete: `groups.tests.PriorRoundContributionEligibilityTests` passed 9/9; `ContributionServiceTests` plus `RoundAdvancementServiceTests` passed 82/82; full serial Django suite passed 646/646 (73.219s test execution). Python compilation, Django system check, migration check, `git diff --check`, and clean/synced branch status also passed. The earlier pending-verification note above is superseded for this arrears policy slice. This does not close the overall lifecycle audit: end-to-end multi-round acceptance, actual MySQL concurrency, browser walkthroughs, and staging/production operational evidence are still required.

## Connected multi-round lifecycle harness — implementation checkpoint (2026-12-05)

Added `groups/test_lifecycle_integration.py` with two connected integration tests. The primary scenario activates a three-participant, three-round cycle; exercises rejected contribution resubmission and verified partial payments; validates per-member prior-round eligibility; funds each round; records a disputed payout, owner resolution and replacement; confirms recipient payouts; advances all rounds; and asserts the terminal cycle state, funding summaries, payout/review history and notifications. A second test covers wrong-actor contribution submission and duplicate transaction references.

Added `docs/MULTI_ROUND_LIFECYCLE_TEST_HARNESS.md` with the scenario, commands and verification boundary.

**Status: implementation committed; local verification pending.** Do not count these tests as passing until the user runs the focused module and full suite. Expected full-suite discovery count is 648 (646 previously reported + 2 new tests), subject to confirmation. Real MySQL concurrency, browser role walkthroughs and staging/production operational evidence remain open release gates.

## Multi-round lifecycle harness — local verification passed (2026-12-06)

The user reports successful local execution on the authorized feature branch:

- Focused `groups.test_lifecycle_integration`: **2/2 passed**.
- Full serial Django suite: **648/648 passed** in 31.443s (35.436s total including database setup/teardown).
- Python compilation passed.
- Django system check reported no issues.
- Migration drift check reported no changes.
- `git diff --check` clean.
- Working tree clean and synchronized with origin at `34a4ca9`.

The 648 result supersedes the previous 646-test baseline. The connected multi-round scenario is now locally verified. This closes the automated Django test checkpoint for the covered scenario, not the entire end-to-end release gate. Real MySQL concurrency, browser role/device walkthroughs and staging/production operational checks remain open.


## MariaDB concurrency test implementation — 2026-12-06

The user confirmed MariaDB 12.3.2, READ-COMMITTED isolation, autocommit enabled, and InnoDB for the group, cycle, round, contribution-submission and payout tables. Django system check is clean. Added `groups/test_mariadb_concurrency.py`, a TransactionTestCase suite using independent thread connections and synchronization barriers. It covers concurrent over-contribution attempts, duplicate contribution references, duplicate open payout attempts, and competing round advancement. Added `docs/MARIADB_CONCURRENCY_TESTS.md` with scope and commands.

**Verification status: pending user execution.** These are implemented tests, not passing tests yet. Run the focused module and full suite against the configured MariaDB test database. Contribution-verification/payout races, deadlock/retry recovery, multi-process traffic, browser and staging checks remain open.


## MariaDB concurrency regression — locally verified (2026-12-06)

The user reports the configured database is MariaDB 12.3.2 through Django's MySQL backend, with READ-COMMITTED isolation, autocommit enabled, and InnoDB confirmed for the group, cycle, round, contribution-submission and payout tables. The new `groups/test_mariadb_concurrency.py` module was then executed successfully:

- Focused concurrency suite: **4/4 passed** in 2.826s; Django discovered four tests and showed no skips.
- Full serial suite: **652/652 passed** in 58.380s (62.353s total including database setup/teardown).
- Python compilation, Django system check, migration drift check and `git diff --check`: passed.
- Working tree clean and synchronized with `origin/feature/functional-audit-ui-ux-polish`.
- Verified HEAD for this run: `be7042a`.

This closes the local automated concurrency gate for the four tested races: concurrent contribution cap enforcement, duplicate payment-reference rejection, single open payout-attempt enforcement, and competing round advancement without skipping. It is not proof of all possible production interleavings.

Still open: contribution verification racing with payout recording; deadlock/lock-timeout and transient failure recovery; multi-process web-server traffic; browser owner/member/recipient walkthroughs at mobile, tablet and desktop widths; staging email and reminder scheduler delivery; private evidence access; backup/restore; and production monitoring/logging. Do not claim full operational or production readiness until these are evidenced.


### Additional concurrency coverage — pending local execution (2026-12-06)

A fifth race test was added after the four-case MariaDB concurrency checkpoint: contribution verification and payout recording now execute concurrently against a round with one final pending contribution. The invariant is that payout recording can create a payout only if it observes committed, fully verified funding; if it checks first, it must reject without creating a payout. The contribution verification must persist in either ordering. The original four concurrency scenarios remain user-verified; this fifth case and the expanded 653-test suite are pending a fresh local run.


### Expanded MariaDB concurrency regression — locally verified (2026-12-06)

After adding the contribution-verification versus payout-recording race, the user reports:

- Focused `groups.test_mariadb_concurrency`: **5/5 passed** in 2.789s, with all five discovered and no skips shown.
- Full serial Django suite: **653/653 passed** in 41.756s (45.578s total including database setup/teardown).
- Python compilation, Django system check, migration drift check and `git diff --check`: passed.
- Working tree clean and synchronized with `origin/feature/functional-audit-ui-ux-polish`; verified HEAD `a30cee6`.

All five current concurrency scenarios are now locally verified: concurrent contribution cap enforcement, duplicate payment-reference rejection, one open payout attempt, competing round advancement without skipping, and contribution verification racing with payout recording. The latter asserts that a payout can be created only after the final verification commits and full funding is visible.

This closes the current five-scenario local concurrency test gate, not all possible concurrency/recovery paths. Still open: deadlock/lock-timeout recovery, retry/idempotency under transient failures, multi-process traffic, browser role/device walkthroughs, staging email and scheduler, private evidence access, backup/restore, and production monitoring/logging.

## Consolidated lifecycle and concurrency status — 2026-12-06

This checkpoint supersedes earlier pending-execution notes in this document for the same implementation/test slices.

### Verified implementation and local test evidence

- Contribution arrears eligibility is enforced in the authoritative submission service. Earlier-round obligations are per member and per cycle; only owner-verified live contributions count; verified partial payments aggregate; pending/rejected submissions do not settle debt; reviewed detailed historical imports count; basic migration does not fabricate debt.
- The owner reports `PriorRoundContributionEligibilityTests`: **9/9 passed**, contribution/round advancement focused set: **82/82 passed**, and the full suite at that checkpoint: **646/646 passed**.
- `groups/test_lifecycle_integration.py` provides a connected three-participant/three-round scenario covering activation, payout order, rejected and partial contribution resubmission, verification, payout dispute/resolution/replacement, recipient confirmation, progression, notifications, review history and terminal state. The owner reports focused integration tests **2/2 passed** and the full suite **648/648 passed** at the harness checkpoint.
- `groups/test_mariadb_concurrency.py` covers five independent-connection races: contribution cap, duplicate payment reference, one open payout attempt, competing round advancement, and contribution verification racing with payout recording. The owner reports **5/5 passed** against the configured MariaDB-backed test database.
- Latest owner-reported post-Pillow-13 local regression: full serial Django suite **653/653 passed in 35.113s**; focused MariaDB concurrency suite **5/5 passed in 2.533s**; Django check clean; migration drift absent; collectstatic successful; diff check clean.
- GitHub Actions run #14 passed dependency audit, Django checks, production-mode `check --deploy`, migration drift, full MariaDB suite and collectstatic for commit `463ed50923a98a97651ee91013d0312616343620`.

### Financial completion semantics — retain this distinction

Round progression is intentionally independent of payout settlement. The final scheduled round can complete the rotation cycle even if a payout remains unsettled. The three-round integration test confirms all payouts in its successful scenario, but does not alter the wider service policy. User-facing status and reports must distinguish **rotation schedule completed** from **financially settled**. Do not silently change this policy.

### Remaining acceptance gates

1. Owner/member/recipient browser walkthroughs on phone, tablet and desktop, including accessibility and recovery states.
2. Separate end-to-end start-tracking and basic-migration walkthroughs in the browser; detailed historical import remains optional.
3. PostgreSQL migration, regression and concurrency verification before adopting the intended PostgreSQL service. Current local/CI evidence is MariaDB.
4. Real SMTP delivery, reminder scheduler execution and failure/recovery checks in staging.
5. Private evidence access/persistence, encrypted backup and restore, operational monitoring and rollback in staging.
6. Deadlock/lock-timeout recovery, injected transient failure/idempotency and multi-process web-worker testing beyond the five current race scenarios.

**Status:** automated lifecycle and MariaDB regression gates are locally verified for the documented scenarios. The overall browser/staging/production lifecycle acceptance gate remains open.
