# Contribution arrears eligibility — test fixture correction (2026-12-05)

## Finding

The first post-fix run reported 8/9 eligibility tests passing. The only failure was
`test_one_members_prior_debt_does_not_block_another_member`.

The test created a verified-debt scenario for the member but left the owner with no
verified Round 1 payment. The rule correctly evaluates each participant's own
obligation: the owner also owed the Round 1 contribution, so the service correctly
rejected the owner's Round 2 submission. This was an invalid test premise, not a
cross-member arrears leak in the service.

## Correction

Updated the test to submit and owner-verify the owner's Round 1 contribution before
attempting the owner's Round 2 contribution. The member's Round 1 debt remains
unsettled. The test now isolates the intended invariant: one participant's arrears
must not block a different participant who has personally settled their earlier
round obligation.

No production service logic was relaxed or changed.

## Verification status

User-reported results before this fixture correction:
- Prior-round eligibility tests: 8 passed, 1 errored.
- Contribution service and round advancement tests: 82 passed.
- Full suite: 645 passed, 1 errored (646 total).
- Django system check: no issues.

After pulling this test-only correction, rerun:

```powershell
git pull --ff-only origin feature/functional-audit-ui-ux-polish
python manage.py test groups.tests.PriorRoundContributionEligibilityTests
python manage.py test groups.tests.ContributionServiceTests groups.tests.RoundAdvancementServiceTests
python manage.py test --timing
python manage.py check
python manage.py makemigrations --check --dry-run
git diff --check
git status
```

The arrears implementation remains unaccepted until the focused and full suites pass.
A passing Django suite alone does not close the broader lifecycle, MySQL concurrency,
browser, staging, or production-readiness gates.
