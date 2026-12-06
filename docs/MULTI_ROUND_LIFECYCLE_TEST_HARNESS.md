# Multi-Round Lifecycle Integration Harness

- Repository: `aalphablackk/ajo`
- Authorized branch: `feature/functional-audit-ui-ux-polish`
- Implementation checkpoint: 2026-12-05
- Verification status: **locally verified by the project owner**

## Purpose

`groups/test_lifecycle_integration.py` adds connected acceptance coverage across three participants and three platform-managed rounds. It uses the production lifecycle services and database models in one Django test transaction; it does not mock contribution, payout, dispute, confirmation or advancement services.

## Connected scenario

The main test, `MultiRoundLifecycleIntegrationTests.test_complete_three_round_cycle_with_reviews_dispute_and_finalization`, covers:

1. Prepare three approved cycle participants with a confirmed rotation.
2. Configure and version the group's contribution payment destination.
3. Activate the cycle through `activate_new_cycle` and verify the three generated rounds and payout recipients.
4. Submit a partial contribution, reject it with a reason, then resubmit and verify two partial payments for the same member.
5. Verify partial contributions from another participant and a full contribution from the third participant.
6. Assert that only verified contributions fund the round and that the round collection closes when fully funded.
7. Record the first payout, reject confirmation by a non-recipient, let the designated recipient dispute it, let the owner resolve it as failed, record a replacement and confirm the replacement.
8. Reject a member's attempt to advance the cycle; advance as owner.
9. Verify that all participants can pay into Round 2 only after their own earlier-round obligations have been owner-verified; fund, record and confirm the payout.
10. Repeat contribution, payout and recipient confirmation for Round 3.
11. Complete the final scheduled round and assert terminal cycle state, no active/upcoming phantom rounds, complete verified funding, one confirmed payout per round, retained failed-attempt history, review events and lifecycle notifications.

The second test covers wrong-actor contribution submission and duplicate transaction-reference rejection.

## Business rules exercised

- Each participant's earlier-round obligations must be cleared by owner-verified contributions before that participant can submit to a later round.
- Verified partial payments aggregate; pending and rejected submissions do not settle an obligation.
- Rejected submissions remain in review history and do not prevent a valid resubmission.
- Only verified contributions count toward payout funding.
- A payout is recorded for the full expected round pool.
- Only the designated recipient may confirm or dispute a payout; only the owner may resolve a dispute.
- A failed payout attempt is retained when a replacement is recorded.
- Round progression remains owner-controlled and independent of payout settlement, matching the currently confirmed rotation-completion policy.
- The final scheduled round marks the cycle rotation completed. This integration path additionally confirms all three payouts, but does not change the existing policy that cycle completion and financial settlement are separate concepts.

## Local verification

Run from the repository root with the project's virtual environment active:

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

Expected focused coverage at this checkpoint: 2 integration tests. The full-suite count should increase from the previously reported 646 tests to 648 if both new tests are discovered and pass.

## Verification boundary

The code has been committed to the authorized feature branch. Until the user supplies local output, the tests are **implemented but unverified**. A passing serial Django suite still does not establish real MySQL concurrent-request behaviour, browser journeys at mobile/tablet/desktop widths, staging email delivery, scheduler execution, private evidence deployment or production recovery. Those remain separate release gates.

## Local verification result — 2026-12-06

The user pulled commit `34a4ca9` and reported the following local results:

- `python -m py_compile groups\test_lifecycle_integration.py`: passed.
- `python manage.py test groups.test_lifecycle_integration`: **2/2 passed** in 0.798s.
- `python manage.py test --timing`: **648/648 passed** in 31.443s; total run 35.436s including database setup/teardown.
- `python manage.py check`: no issues.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.
- `git status --short --branch`: clean and synchronized with `origin/feature/functional-audit-ui-ux-polish`.
- `git log -1 --oneline`: `34a4ca9 test: assert scheduled dates and per-member settlement`.

The full-suite count increased from the previously reported 646 to 648, with both new integration tests discovered and passing.

This is user-reported local Django test verification. It does not prove MySQL concurrent-request safety, browser/device workflows, staging email/scheduler delivery, private media deployment or production recovery.

## Current regression baseline — 2026-12-06

The original local verification section above records the harness checkpoint at 2/2 focused tests and 648/648 total tests. The owner subsequently reports the expanded current branch regression baseline after the MariaDB concurrency suite and Pillow 13.0.0 update:

- `groups.test_lifecycle_integration`: **2/2 passed** at the harness checkpoint.
- `groups.test_mariadb_concurrency`: **5/5 passed** in the later MariaDB-backed run.
- Full serial Django suite after Pillow 13.0.0: **653/653 passed** in 35.113s.
- Django system check: clean.
- Migration drift check: no changes.
- `collectstatic --noinput`: successful.
- `git diff --check`: clean.
- Local branch was clean and synchronized at `463ed50` before subsequent documentation-only commits.

These are owner-supplied local results. They do not replace PostgreSQL verification, browser/device walkthroughs, staging delivery, backup/restore or production operational acceptance.
