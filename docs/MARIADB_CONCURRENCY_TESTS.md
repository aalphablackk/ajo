# MariaDB concurrency regression tests

## Environment confirmed by the project owner — 2026-12-06

The local application database reports:

- MariaDB 12.3.2 through Django's MySQL backend.
- Transaction isolation: `READ-COMMITTED`.
- Autocommit: enabled.
- InnoDB for `groups_ajogroup`, `groups_ajocycle`, `groups_ajoround`, `groups_contributionsubmission`, and `groups_payout`.
- `python manage.py check`: no issues.

These are the conditions required to exercise the application's row-level locking strategy. The default database probe alone does not prove a test database uses the same server, so the test run must be performed with the configured MariaDB backend and its generated test database.

## New test module

`groups/test_mariadb_concurrency.py` uses Django `TransactionTestCase`, a two-worker thread pool, a synchronization barrier, and separate thread-local database connections. It is guarded by Django's `has_select_for_update` database feature, so it is not presented as a meaningful SQLite locking test.

Scenarios:

1. Two concurrent partial contribution submissions for one participant must not exceed that participant's round obligation.
2. Two concurrent contribution submissions using the same group payment reference must result in only one accepted submission.
3. Two concurrent payout recordings for one fully funded round must not create two open payout attempts.
4. Two concurrent round-advance requests must not skip the next scheduled round.

The test module deliberately tests the service entry points rather than mocking locks. A pass is evidence for these specific races on the database used by the test runner; it is not proof of every possible production interleaving.

## Local verification commands

Run from the activated project virtual environment:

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

Expected focused discovery: four tests. Record the actual database vendor/version for the test environment if possible. If tests are skipped, investigate why the configured backend does not advertise `has_select_for_update`; do not count skipped tests as passed concurrency verification.

## Scope still not covered

- Contribution verification racing with payout recording.
- Deadlock recovery, retry/idempotency under injected transient failures, and lock timeout behaviour.
- Real multi-process / multi-worker web-server traffic.
- Browser walkthroughs, staging delivery, backup/restore, and production monitoring.

Do not mark the concurrency gate complete until the owner reports the focused and full-suite results from MariaDB. Keep all work on `feature/functional-audit-ui-ux-polish`; do not switch to or push to `master` or `main`.


## Local MariaDB concurrency verification — passed (2026-12-06)

The project owner reports the following commands completed successfully on the authorized feature branch:

- `python -m py_compile groups\\test_mariadb_concurrency.py`: passed.
- `python manage.py test groups.test_mariadb_concurrency`: **4/4 passed** in 2.826s. Django discovered four tests and reported no skips.
- `python manage.py test --timing`: **652/652 passed** in 58.380s (62.353s total including database setup/teardown).
- `python manage.py check`: no issues.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.
- Git status: clean and synchronized with origin.
- Verified local HEAD before this documentation update: `be7042a`.

This is successful local concurrency regression evidence for the four specified races using the configured MariaDB-backed Django test setup. It does not prove every production interleaving or establish production readiness.

The implementation and focused-test gate is now **locally verified**. Remaining concurrency/reliability work includes contribution-verification racing with payout recording, deadlock and lock-timeout recovery, transient-failure retry/idempotency, and multi-process web-server traffic. Browser role/device walkthroughs and staging/production operational checks also remain open.


## Additional race coverage — pending local verification

After the four-test checkpoint above, added a fifth scenario:
5. Contribution verification racing with payout recording. The test starts with one pending contribution and two verified contributions. Depending on which transaction acquires the shared group/cycle/round locks first, payout recording must either observe the fully verified pool and create one valid payout, or reject the still-underfunded round. It must never create a payout against an underfunded pool.

The original four scenarios remain locally verified (4/4; full suite 652/652). The new fifth test has **not yet been run**. After pulling the latest branch, run:

```powershell
python -m py_compile groups\test_mariadb_concurrency.py
python manage.py test groups.test_mariadb_concurrency
python manage.py test --timing
```

Expected discovery is now five focused concurrency tests and 653 total Django tests, subject to actual discovery and results. Do not count the fifth test as verified until the user reports a successful MariaDB-backed run.


## Expanded MariaDB concurrency verification — passed (2026-12-06)

The user pulled commit `a30cee6` and reports:

- `python -m py_compile groups\\test_mariadb_concurrency.py`: passed.
- Focused concurrency module: **5/5 passed** in 2.789s; Django discovered five tests and all passed without skips.
- Full serial Django suite: **653/653 passed** in 41.756s (45.578s total including test database setup/teardown).
- `python manage.py check`: clean.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.
- Working tree clean and synchronized on `feature/functional-audit-ui-ux-polish`.
- Verified HEAD for this run: `a30cee6`.

The fifth scenario (contribution verification racing with payout recording) is now locally verified alongside the four original concurrency cases. The expanded local automated concurrency gate is **5/5 passed**, and the full regression suite is **653/653 passed**.

This is evidence from the configured MariaDB-backed Django test environment; it does not prove every production interleaving. Still outstanding: deadlock/lock-timeout and retry recovery, transient-failure idempotency, multi-process web-server testing, browser role/device journeys, staging notifications/scheduler, private evidence access, backup/restore and production monitoring.

## Current verified concurrency baseline — 2026-12-06

The fifth race described in the earlier section is no longer pending. The owner reports the expanded module was run against the configured MariaDB-backed Django test database:

1. Concurrent participant contribution cap — passed.
2. Duplicate contribution reference — passed.
3. Single open payout attempt — passed.
4. Competing round advancement without skipping — passed.
5. Contribution verification racing with payout recording — passed.

Focused module: **5/5 passed** in 2.533s after Pillow 13.0.0 was installed. The owner also reports the full serial Django suite **653/653 passed** in 35.113s, with Django system check, migration drift check, collectstatic and diff check clean.

This supersedes the earlier paragraph saying the fifth test was pending. It verifies these five races only; it does not cover every possible interleaving, PostgreSQL behaviour, deadlock/lock-timeout recovery, transient-failure injection or multi-process web-server traffic.
