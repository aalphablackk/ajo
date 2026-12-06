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


## Follow-up correction — malformed test-file line joins (2026-12-05)

The first fixture-correction commit accidentally joined adjacent source lines at two
locations in `groups/tests.py`, causing a SyntaxError during test-module import:
- The `activate()` helper's closing dictionary brace and `data.update(overrides)`.
- A test's `force_login(self.member)` call and following `self.client.post()`.

Both exact joins have now been separated into valid Python statements. A fresh
readback of the complete `groups/tests.py` file was scanned for the same patterns
of adjacent statements and found no further matches. This is a text-level repository
inspection, not a substitute for Python compilation or the user's local test run.

Correction commits:
- `8eff9f2` — restore the `activate()` helper line break.
- `4441150` — restore the adjacent test statement line break.

After pulling, validate syntax before creating a test database:

```powershell
python -m py_compile groups\tests.py
python manage.py test groups.tests.PriorRoundContributionEligibilityTests
```

Only continue to the related and full test suites if compilation and all nine focused
eligibility tests pass. The previous 133-test discovery run failed at import time and
must not be treated as a valid test result.


## Final verification — user-reported local run (2026-12-05)

After pulling commit `550d339` on `feature/functional-audit-ui-ux-polish`, the user confirmed:
- `python -m py_compile groups\\tests.py` — passed.
- `PriorRoundContributionEligibilityTests` — 9/9 passed (2.051s).
- `ContributionServiceTests` and `RoundAdvancementServiceTests` — 82/82 passed (15.608s).
- Full Django suite via `python manage.py test --timing` — 646/646 passed (73.219s test execution; 80.119s total including database setup/teardown).
- `python manage.py check` — no issues.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `git diff --check` — clean.
- `git status` — clean working tree; branch up to date with origin.

The initial invocation before activating `venv` failed because Django was not installed in the system Python environment. The same focused test command passed after activating the project virtual environment; this is an environment activation issue, not a project failure.

The contribution-arrears implementation and its regression tests are now verified by the user's local full-suite run. This closes the code/test verification item for this policy change. It does **not** close the broader end-to-end lifecycle acceptance gates, including real-MySQL concurrency, browser walkthroughs, staging notification/media operations, and production-readiness checks.
