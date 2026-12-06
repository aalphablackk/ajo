# AjoCircle Functional, Security and Experience Audit

- Branch: `feature/functional-audit-ui-ux-polish`
- Baseline commit: `ab6c0ba8c2a40b51885d149026921907ee138632`
- Audit method: source review of the repository tree and selected Django settings, root URLs, account/group/API views and routes, core models/services, public templates, shared styles, and existing product audit/work log.
- This is a source-level review. It is not a penetration test, a full line-by-line review of every module, browser QA, load test, live email test, or production deployment verification.

## Product experience target

A first-time visitor should be able to understand, without assistance:

1. AjoCircle helps a group organise its rotational savings activity and records.
2. The group itself agrees on its rules and handles all transfers directly.
3. Owners set up the group, membership, cycle, participant list, payout order and dates.
4. Members follow the schedule, submit payment details/evidence and receive updates.
5. Owners review contributions and record payouts; recipients confirm receipt or raise a dispute.
6. Existing groups can start tracking from now. Importing detailed history is optional.
7. AjoCircle does not receive, hold, safeguard or transfer group funds.

## Existing capabilities confirmed in source

- Custom account model and account registration/login, email verification, password reset/change and profile management.
- Group creation, invitations, membership approval/removal/re-addition and membership history.
- Cycle setup, participant selection, rotation generation/confirmation, activation and scheduled rounds.
- Optional existing-Ajo onboarding, including start-tracking and basic migration paths, plus a more detailed historical import/review/dispute workflow.
- Group payment instructions with owner-controlled changes and version history.
- Contribution submission, evidence upload, owner review and contribution status history.
- Manual payout recording, recipient confirmation/dispute and owner dispute resolution.
- In-app notifications, email notification paths and scheduled contribution reminder management command.
- Role-scoped group reports and a session-authenticated versioned API.
- Public privacy, terms and support routes/templates.
- Existing automated Django test coverage is substantial; the developer separately reported 607 passing tests on the merged API baseline. That is a prior local result, not verification of this branch.

## Findings and work priorities

### P0 — Security and data integrity

- **Object-level permission audit:** test every group-scoped route with a user from another group, a removed member, a pending member, an unverified account and a non-owner. Verify both read and write access. Existing views often scope objects to group/owner/member, but this must be checked systematically.
- **Payout and contribution service invariants:** confirm every UI and API mutation uses the same service-layer rules, including idempotency, amount limits, valid status transitions and actor permissions.
- **Concurrency:** inspect locking and transaction boundaries for contribution verification, payout recording/confirmation/dispute resolution, round advancement, member removal and cycle changes. Test concurrent requests against the production database engine.
- **Evidence uploads:** validate actual file content, not only filename/extension; enforce file size and safe storage; test malformed and oversized uploads; ensure evidence download remains private and scoped to the right owner/submitter/recipient.
- **Sensitive data:** review bank details, payment references, personal data and uploaded evidence in templates, API serializers, logs and admin screens. Avoid exposing another member's private data to ordinary members.
- **Session/CSRF/security settings:** verify production HTTPS, secure cookies, CSRF trusted origins, host validation, proxy configuration, HSTS and debug-off behaviour using actual deployment configuration.

### P1 — Workflow completion and reliability

- **Authoritative task centre:** the existing dashboard attention logic includes pending membership requests and unread notifications. It must also derive open tasks from underlying records, so reading a notification does not hide a pending contribution review, payout confirmation/dispute, or historical review.
- **End-to-end workflow tests:** cover registration through completed cycle, existing-Ajo onboarding, partial contributions, rejected/re-submitted contributions, payout dispute/reversal/replacement and round progression.
- **Notification reliability:** reminder creation is scheduled through a management command. Deployment must schedule it and monitor results. Group notification email failures are logged; a persistent retry/outbox process remains a reliability improvement.
- **Error recovery:** ensure form validation, permission denial, missing evidence, invalid state and email delivery failures produce clear user messages without losing submitted data.
- **Workflow discoverability:** every pending item should have a direct route to the correct group tab/record; every important action should explain what happens next.

### P1 — Performance

- Inspect dashboard, group workspace, report and notification queries for N+1 access and repeated counts.
- Add pagination to potentially unbounded group, member, contribution, payout, notification and historical-record lists where needed.
- Add indexes only after checking actual filters/orderings and query plans; avoid speculative indexes.
- Measure page response/query counts with realistic groups and records before introducing caching.
- Check static asset size, image dimensions, third-party CDN dependence and production static manifest behaviour.

### P1 — UI/UX consistency

- Establish a consistent page heading, action hierarchy, form help/error pattern, status labels, confirmation pattern and empty state.
- Ensure mobile navigation, tables, modals, upload controls and long group names work on narrow screens.
- Use plain English and explain Ajo terms the first time they appear.
- Clearly distinguish pending, verified, rejected, disputed, confirmed, failed and historical records.
- Keep financial-use disclosures visible at onboarding and around contribution/payout actions.
- Test keyboard focus, labels, contrast, reduced motion and screen-reader names.

### P2 — Operational readiness

- Select persistent production storage for profile images and private evidence; test backup and restore.
- Define database/media backup frequency, encryption, retention and recovery objectives.
- Verify production scheduler, SMTP, DNS/domain, monitoring, error reporting and deployment rollback.
- Add CI checks for dependencies, Django checks, migration drift and full test suite; add browser smoke tests.
- Perform dependency vulnerability review and establish a reproducible lock/deployment process.

## Landing page tour delivered in this phase

The homepage is being reshaped as a guided tour rather than a generic marketing page. It now explains:
- the visitor's first step and the group lifecycle;
- which actions belong to owners, members and payout recipients;
- the existing-Ajo options, explicitly describing detailed history as optional;
- direct group-to-group payment handling and AjoCircle's record-keeping role;
- clear navigation to the tour, role guide, features and account entry points.

The landing page must be manually checked at phone, tablet and desktop widths, including all links, static assets, keyboard navigation and authenticated/anonymous states.

### Landing-page implementation note

The first hero section retains the existing community photograph from `static/images/landing/hero-community.jpg`, as used by the pre-phase homepage. The image is paired with the guided-tour introduction and responsive floating labels. Its dedicated stylesheet is `static/css/landing-tour.css`, linked by `templates/public_base.html`. Browser verification of the actual image load, responsive crop, contrast and layout remains outstanding.

## Acceptance gates before this branch is considered complete

- [ ] All routes inventoried and classified by authentication, role and object scope.
- [ ] Cross-group and cross-role authorization tests added for sensitive endpoints.
- [ ] Contribution, payout and round transition invariants verified in services and APIs.
- [ ] Critical lifecycle workflows covered by integration tests.
- [ ] Query hotspots measured and high-impact N+1/pagination issues addressed.
- [ ] All public and authenticated templates checked for consistent language, responsive behaviour and accessible controls.
- [ ] No dead links, non-functional buttons, missing templates or broken form submissions in manual browser QA.
- [ ] Production configuration, private media, backups, scheduler and SMTP verified in a staging environment.
- [ ] Django checks, migration drift check, focused tests and full test suite pass on the final branch head.
- [ ] Work log and release notes distinguish local test results, CI results and manual/production checks.

## Known limitation

No source review can establish that the application is "perfect" or guarantee that it has no defects. Completion requires local test execution, browser/device testing and staging/production checks. Items not tested must remain explicitly marked as unverified.


## Audit update — API cycle visibility (P0)

- Finding: the internal API cycle list, cycle detail and round list endpoints allowed any approved group member to read cycles and participant/recipient information for cycles they had not joined. The server-rendered group workspace already restricted members to cycles in which they were active participants, so the API had a broader disclosure boundary than the browser UI.
- Fix: introduced a shared cycle-access lookup. Owners retain group-wide visibility; ordinary members can retrieve only cycles where their membership is approved and their cycle participation is active. The cycle list uses the same filter.
- Regression coverage: added tests for member list filtering, denial of non-participating cycle detail and round access, and owner access to all group cycles.
- Verification status: implementation and tests committed; local test execution and CI verification are pending.


## Source-review update — withdrawn participant cycle visibility (P1)

- Evidence: `groups/views.py`, `cycle_overview()`, filtered ordinary members' cycles by membership but did not require `CycleParticipant.Status.ACTIVE`. The workspace and API cycle access checks do require active participation.
- Risk: a member who withdrew from a cycle while retaining approved group membership could still see that cycle in the separate cycle overview, including participant and round information.
- Change: the cycle overview now applies the active-participant condition for ordinary members. Group owners retain access to all group cycles.
- Regression test: added coverage that withdraws the current member from a cycle and asserts that the cycle is no longer present in the member's overview.
- Verification: pending local focused and full-suite test execution on the updated branch head.

## Additional source-review observations (verification/follow-up required)

- Historical import creation accepts future `contribution_date` and `payout_date` values, while the corresponding correction services explicitly reject future dates. This is an inconsistent historical-data rule and should be aligned, with service and form tests.
- The dashboard action aggregator performs per-round contribution aggregates and participant queries while iterating overdue rounds; its round-progression section also issues per-cycle current/next-round queries. This is a likely query-growth hotspot and needs query-count tests plus batching/aggregation.
- The historical import management view repeatedly queries payout records inside its round loop and performs nested contribution lookups. This is another likely N+1 hotspot.
- The group workspace payout tab calls the funding-summary service separately for each displayed round. The service runs multiple database queries per round. Measure and optimize this path for groups with long histories.
- Notification email is sent synchronously from an `on_commit` callback. Failures are logged and swallowed, so the Ajo record remains safe, but there is no durable retry queue or delivery state. This is a reliability limitation, not a failed data transaction.
- Production uses local filesystem storage for profile media and private evidence. Private evidence is not exposed through Django's public media route, which is good, but production must provide persistent storage, backups and a private-media serving strategy. Profile media also needs an explicit production serving/storage configuration.
- The repository tree currently has no `.github/workflows/` CI workflow. The reported local test results are useful but are not a repeatable GitHub CI gate.

These are source-review findings/observations. Query growth, production media behaviour, email delivery and deployment configuration still require runtime/staging verification.

- Shared authenticated layout (`templates/base.html`) still hard-codes `/static/...` logo paths instead of using Django's `{% static %}` tag. This bypasses manifest URL resolution and should be corrected for consistent cache-busted production assets.
- `templates/groups/group_overview.html` still uses the legacy `Digital Ajo` browser title while the rest of the product uses AjoCircle. This is a low-severity branding consistency issue.
- Template review has started with shared layouts, dashboard, group workspace and contribution/payout panels. It is not yet a complete review of every template, stylesheet or JavaScript interaction; responsive/accessibility conclusions remain pending browser checks.

- `groups/reports.py` contains the clearest confirmed query-growth risk: owner reports aggregate contribution totals inside the active-round loop, perform payout-existence checks per round, then iterate approved members and call a helper that queries each participant's open rounds and contribution totals. This can grow roughly with rounds × members. It needs a batched query rewrite and query-count tests before larger groups are supported.
- The authenticated base template loads Bootstrap CSS/JS from a public CDN without Subresource Integrity. This is a third-party availability/supply-chain dependency; decide whether to pin with SRI or self-host the assets.
- `static/js/app.js` polls the unread-notification endpoint every 30 seconds on authenticated pages. It handles fetch failures, but does not prevent overlapping polls when a request takes longer than the interval. Low priority unless telemetry shows slow responses.
- Global context processors run notification-count and owner-access queries on authenticated page renders. These are simple indexed existence/count queries today, but their aggregate impact should be included in page query measurements.


## Reporting performance implementation — 2026-12-05

- Reworked active member-round report data loading to prefetch eligible platform rounds for all relevant participants and aggregate verified/pending submissions by participant and round in one grouped query. The member report uses the same batched helper with its membership scope retained.
- Replaced the owner report's per-round contribution aggregate queries with one grouped aggregate over the eligible open rounds.
- Replaced the owner report's per-member verified/pending/rejected and historical contribution aggregate queries with grouped aggregates keyed by membership.
- Replaced the per-round payout existence checks used by `payouts_not_recorded_count` with one lookup of payout round IDs.
- Added a query-count regression test that compares the owner report query count before and after adding three approved active participants. The intended guard is that query count does not grow with the number of approved members.
- Financial calculations, round eligibility, historical review filtering, owner/member scoping, and report output keys are intended to remain unchanged.
- **Verification status: pending.** The implementation and regression test have been pushed to this feature branch through GitHub edits, but they have not yet been executed in the local Windows environment. Do not mark the performance finding resolved until the focused report tests, full suite, Django checks, migration check and diff check pass locally. Record actual before/after query counts after the test runs.


## Verification update — reporting query optimization (2026-12-05)

The earlier reporting section marked verification pending. That status is superseded by the user's subsequent local test report:

- `python manage.py test groups.tests.ContributionServiceTests`: 38 passed; Django system check clean.
- `python manage.py test`: 628 passed; Django system check clean.
- `python manage.py check`: clean.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.
- User-reported local Git state: authorized feature branch up to date with origin; working tree clean.

The owner-report query-growth regression test exists and was included in the 628-test run. It compares the report query count before and after adding three approved active participants, allowing at most two additional queries. The test's assertion passed as part of the reported suite. The test does not emit actual baseline/expanded query counts, so no exact query reduction is asserted here.

**Updated assessment:** reporting optimization implementation is present and locally verified by the user through the full suite. Exact query-count measurement remains a follow-up, not a release blocker for the current test result.

## Dashboard action aggregation — source-confirmed performance findings (2026-12-05)

Inspected `accounts/dashboard_actions.py` and `accounts/views.py` on `feature/functional-audit-ui-ux-polish`.

### Confirmed query-growth patterns

1. **Overdue contribution actions:** `get_dashboard_actions()` iterates overdue rounds. For each round it separately aggregates pending/verified submissions by participant and retrieves approved active participants for that cycle. Query count therefore grows with overdue rounds.
2. **Round progression actions:** the function iterates active cycles and separately fetches the current active round and next upcoming round for each cycle. Query count grows with active cycles.

### Correctness constraints for the optimization

- Preserve the existing three-day overdue threshold and `reminder_stage_for_round()` decision.
- Preserve the intentional exclusion of daily-frequency overdue reminders.
- Preserve inclusion of pending and verified submissions in outstanding calculations; rejected submissions must not reduce the outstanding amount.
- Preserve approved, active cycle participants only.
- Preserve active-cycle filtering, platform-round filtering, round ordering and the existing next-round scheduled-date gate.
- Keep the dashboard action aggregator read-only; do not call round-advancement or mutation services.
- Preserve action labels, priorities, group/member details and destination URLs.

### Status and verification boundary

- Source audit: complete for these two hotspots.
- Implementation: not yet applied.
- Query-count regression tests: pending.
- Runtime query measurements: pending.
- Do not mark dashboard performance resolved until batching, tests and local verification are complete.


## Dashboard action batching implementation update — 2026-12-05

The earlier status stating that implementation and regression tests were pending is superseded.

### Changes now present
- `accounts/dashboard_actions.py` batches overdue-round loading, approved active participant loading and grouped pending/verified contribution totals.
- Daily cycles remain excluded from overdue owner follow-ups; the database cutoff preserves the three-day threshold.
- Active-cycle progression now loads active cycles once and their relevant active/upcoming platform rounds once, selecting participant and user relations.
- Existing action keys, copy, priorities, group/member data, links, scheduled-date gate and read-only semantics are retained.
- Regression coverage added in `accounts/test_dashboard_actions.py` includes the threshold boundary, two-day exclusion, daily exclusion, withdrawn-member exclusion, future next-round gate and query-count stability from one to five active cycles.

### Updated status
- Source audit: complete for the two identified dashboard hotspots.
- Implementation: present on the authorized feature branch.
- Regression tests: present; **execution pending**.
- Runtime query counts: **not yet measured**.
- Acceptance: pending local focused tests and full-suite verification. Do not describe this optimization as test-passed until the user reports successful execution.


## Dashboard action batching — local verification (2026-12-05)

- User ran `python manage.py test accounts.test_dashboard_actions`: 18 tests passed in 4.051s.
- User ran `python manage.py test`: 632 tests passed in 192.721s.
- User ran `python manage.py check`: no issues.
- User ran `python manage.py makemigrations --check --dry-run`: no changes detected.
- User ran `git diff --check`: clean.
- User confirmed the authorized feature branch is synchronized with origin and the working tree is clean.
- The dashboard query-growth regression test passed as part of the focused and full suites. Exact baseline/expanded SQL query totals were not included in the supplied output; no numeric query reduction is claimed.
- Verification evidence is user-reported local execution, not independent CI or production evidence.

### Next audit target: historical import

- Review the historical import management view and its related forms/services/models for repeated per-round payout lookups and nested contribution lookups.
- Verify historical contribution/payout date and amount validation consistently at form, view and service boundaries, including future-date rejection where applicable.
- Preserve import permissions, transaction boundaries, duplicate prevention, confirmation/dispute workflow and immutable review-event history.
- Add regression tests for validation and query growth before applying a batching change.


## Historical import performance and date-validation update — implementation pending verification

Source review confirmed query growth in `manage_historical_import`:
- The workspace fetched payout records repeatedly inside the historical-round loop (including repeated `.first() and `.exists() calls) and fetched contributions separately for every round.
- Each contribution form independently rendered active participant choices, creating repeated participant lookups as the number of forms increased.
- The `request_review` readiness check queried active participants and contribution existence from nested round/participant loops.

Implementation on the authorized feature branch:
- Preload historical payout rows once and map them by round; preload historical contribution rows once and group them by round.
- Evaluate the active participant choice list once and reuse it across contribution forms while retaining each form's participant queryset for submitted-value validation.
- Preload completed historical rounds and active participants once for review readiness; fetch recorded round/participant pairs once and compare in memory.
- Fetch all batch payout round IDs in one query and preserve the previous comparison against the total payout count, including any unexpected extra records.
- Add service-layer rejection of future payout/contribution dates to match the existing form-level and correction-service validation.

Regression coverage added:
- Historical workspace GET query count as records grow from one to five rounds.
- Review-readiness POST query count as records grow from one to five rounds.
- Direct service calls reject future historical payout and contribution dates and persist no records.

Verification status: implementation and tests are committed, but local execution is pending. The previous source finding that creation services accepted future dates is superseded by the new service-level guards; keep the item unverified until the focused tests and full suite pass. Preserve historical import permissions, partial contributions, payout uniqueness, transaction boundaries, duplicate prevention and review/dispute event history.


## End-to-end operational assurance — mandatory P0 release gate

The desired acceptance outcome is a complete, reliable AjoCircle lifecycle from group creation to successful completion of the final cycle round. Do not infer this from isolated unit tests or from the current 636-test suite alone.

### Lifecycle path to prove
1. **Account and group:** registration, email verification, login, profile; group creation; owner permissions; invitations/join requests; member approval and participant eligibility.
2. **Cycle setup:** contribution amount and frequency, schedule/deadlines, participant list, payout order, rotation generation and confirmation, cycle activation.
3. **Round generation:** all rounds exist exactly once, in the right order, with correct recipient, scheduled date and state. Active/upcoming/completed transitions must be consistent.
4. **Contribution operations:** each eligible member can submit the correct amount and evidence; partial contributions are handled as designed; owner review, rejection reasons and re-submission work; verified totals and outstanding balances remain correct.
5. **Payout operations:** owner records the correct payout and evidence; only the intended recipient can confirm or dispute; owner resolves disputes; all events and evidence access are permission-scoped and auditable.
6. **Progression:** the next round becomes actionable only after its actual business preconditions are met. Concurrent/retried requests cannot duplicate payouts, skip rounds, advance early or corrupt balances.
7. **Cycle completion:** the last round settles, the cycle reaches a stable completed terminal state, no phantom next round is created, and all roles see consistent history/reports.
8. **Existing groups:** start tracking from now and basic migration both work without requiring detailed historical import. The detailed history workflow remains optional.
9. **Operational support:** task-centre actions remain visible until the underlying task is resolved, reminders and email/in-app notifications behave as expected, private media is protected, and failures are diagnosable/recoverable.

### Required evidence before calling the platform fully operational
- A requirements-to-test acceptance matrix covering every state transition and role, including negative/unauthorized paths.
- Full integration tests that create a group, add/approve members, configure/activate a cycle, complete at least two rounds, exercise rejected/re-submitted contribution evidence, payout confirmation and dispute resolution, and complete the final round.
- Explicit assertions for round count/order/recipient/date/status, contribution totals/outstanding amounts, payout uniqueness, cycle status, event/audit records and notification creation.
- Tests proving a cycle cannot advance or complete while required contributions/payout confirmations/disputes remain unresolved, and that it completes exactly once when all conditions are satisfied.
- Transaction and concurrency tests against MySQL, not SQLite alone, for critical mutations and simultaneous requests.
- Browser walkthroughs using separate owner, member and recipient accounts at mobile, tablet and desktop widths; keyboard/accessibility checks included.
- Staging verification of SMTP/email, scheduled reminder runner, persistent private media, backups/restore, logs/monitoring and production settings.
- A documented list of any manual steps and known limitations. A workflow requiring direct database repair is not accepted as operational.

### Release rule
A passing Django test suite is necessary but not sufficient. Do not describe AjoCircle as 100% operational, complete or release-ready until every required lifecycle gate above has passed with evidence. Any missing transition, wrong round recipient/order, duplicate/early advancement, stuck cycle, inaccessible evidence, incorrect final state or unverified critical integration is a release blocker. The user-reported 636/636 suite is recorded as regression evidence only; it is not represented as end-to-end or production proof.


## Group workspace payout query hotspot — implementation pending verification

The payout workspace source audit found per-round funding summary queries and an ordered related-manager query that bypassed the payout-attempt prefetch cache. The authorized feature branch now contains a batched funding-summary service, ordered payout-attempt/review-event prefetch, and a one-round-versus-five-round query-growth regression test. The existing single-round service API and financial definitions are retained: verified contributions alone fund payouts; pending submissions remain separately reported; outstanding is expected minus verified, floored at zero.

Commits: `955af93`, `265cd0b`, `da11b5e`. Local execution is pending. Keep this item unverified until the focused test, full suite, Django check, migration drift check and diff check pass. This does not close the end-to-end operational assurance gate.


## Test runtime — baseline and optimization checkpoint

The user reported 637 tests passing in 532.773 seconds. A source audit found repeated shared fixture creation in `GroupTestBase` and `ContributionServiceTests`. Stable fixtures have been moved to Django `setUpTestData()` while per-test client login remains in `setUp()`. This changes test setup only, not application behaviour or assertions. Local verification and measured speedup are pending. Preserve test isolation; do not remove or skip tests to reduce runtime.

## Consolidated source-audit checkpoint — 2026-12-06

This section supersedes earlier pending-status notes in this document where later verification is recorded. Reviewed the current authorized branch source at the latest code checkpoint preceding the documentation-only handover updates.

### Source areas re-inspected

- Root, account, group and versioned API route declarations.
- Account registration, login, verification, password-reset throttling and support-ticket access.
- Group workspace/report membership checks and group-scoped lifecycle views.
- API permissions, serializers, group/cycle access helpers and contribution/payout actions.
- Contribution/payout evidence storage, validation and download views.
- Financial lifecycle service entry points, notification email dispatch and reminder generation.
- Production settings, database backend selection, static storage and CI workflow.

### Confirmed controls

- All group routes other than the public invitation-detail page require authentication. The invitation page is read-only; membership requests are authenticated and POST-only.
- State-changing group actions are POST-gated, either with `require_POST` or explicit POST handling in the view.
- API views inherit a common permission class requiring an authenticated, active, email-verified account. Session authentication is configured, so authenticated unsafe API requests remain subject to Django REST Framework's CSRF enforcement.
- API group queries are scoped to owned groups or approved memberships. Ordinary members see only their own membership, contribution and payout records; cycle/round access additionally requires active cycle participation. Owner-only review/recording/resolution operations and recipient-only payout confirmation/dispute are checked in views and authoritative services.
- Group workspace and financial report require approved membership. Member report data is filtered to the member's own records; owner reports are group-wide.
- Contribution evidence is stored using a private filesystem storage class that refuses public URLs. Download endpoints require authentication and limit access to the group owner and original submitter. Payout evidence is limited to the group owner and designated payout recipient. Responses use private/no-store, nosniff and controlled content types.
- Evidence upload validation enforces a 5 MB cap, accepted JPG/PNG/PDF extensions, image format/content checks and a 40-megapixel ceiling. PDF validation currently checks header/trailer markers; it is not a full structural or malware scan.
- API serializers expose operational fields but do not expose evidence storage paths or group bank account numbers.
- Registration lowercases email addresses, validates passwords, normalizes Nigerian phone numbers and handles uniqueness races. Login and password-reset attempts are throttled using the configured cache. Email-verification tokens are time-limited and invalidated when verification state changes.
- The core contribution, payout and round transitions are routed through transactional services. The owner-reported MariaDB concurrency suite covers five specific financial races; see `docs/MARIADB_CONCURRENCY_TESTS.md`.

### Findings and remaining hardening

1. **P1 — Production email backend is not strictly enforced by settings.** Production settings reject a missing SMTP host only when the configured backend is SMTP; they do not currently reject console, dummy or locmem email backends in production. Before launch, require an approved real delivery backend and verify real inbox delivery. Do not treat CI's SMTP-shaped placeholder configuration as deliverability evidence.
2. **P1 — PostgreSQL execution is not yet verified.** Settings contain a PostgreSQL backend option and the owner intends to use Prisma Console for the later database phase. The current full local and CI evidence is MariaDB/MySQL. Run migrations, the full suite and critical transaction/concurrency tests against the actual PostgreSQL service before switching databases. Prisma Console is a database platform/dashboard reference here; this audit does not introduce Prisma ORM into the Django application.
3. **P1 — Browser, responsive and accessibility acceptance remains open.** Source inspection cannot prove rendered behaviour. Owner/member/recipient journeys still need real browser checks at phone, tablet and desktop sizes, including keyboard/focus, labels, contrast, modal behaviour, loading/error/empty states and navigation.
4. **P1 — Production operational integrations remain unverified.** Real SMTP/DNS, scheduled reminders, private evidence persistence, backup/restore, monitoring and rollback require staging evidence.
5. **P2 — Notification email has no durable outbox/retry.** Delivery exceptions are logged after the financial transaction commits; in-app notifications persist, but failed email delivery is not automatically retried.
6. **P2 — Reminder generation and several record lists need scale review.** Reminder processing currently performs per-round aggregate/participant work. Query-growth/load measurements and pagination review for large contribution, payout, notification and historical lists remain follow-up work; do not add speculative caching/indexes without measurements.
7. **P2 — Upload hardening can be strengthened.** PDF checks are basic signature checks rather than full parser validation. Profile-picture handling has a separate validation path from financial evidence. Consider malware scanning/content disarm and safer PDF download defaults before scale.

### Current audit classification

- Core Django route/API authorization source review: **completed for the inspected account, group, evidence and API paths**; automated role/object tests exist.
- Financial lifecycle source review and automated lifecycle coverage: **completed for the covered paths**, with known business semantics documented.
- MariaDB concurrency scenarios: **locally verified 5/5** by the owner.
- Full Django regression suite: **locally verified 653/653** by the owner after Pillow 13.0.0.
- Dependency and production-mode CI checks: **passed in GitHub Actions run #14** for commit `463ed50923a98a97651ee91013d0312616343620`.
- Rendered UI, browser/device, accessibility, PostgreSQL, staging and production acceptance: **not verified**.

The audit is therefore a completed source-review and automated-regression checkpoint with explicit remaining acceptance gates. It is not a claim that every template has been reviewed line by line, that the application has passed a penetration test, or that it is production-ready.

## Production email-backend guard — implementation checkpoint (2026-12-06)

The P1 configuration gap identified in the consolidated source audit has been addressed:

- `config/settings.py` now rejects Django's console, dummy and locmem email backends whenever `ENVIRONMENT=production`.
- A production deployment must select a real delivery backend; SMTP configuration checks remain in place when SMTP is selected.
- `.env.example` now documents that local console output is development-only.
- `.github/workflows/ci.yml` includes a negative configuration check that expects production settings to reject the console backend.

Commits: `a67aa01` (settings guard), `9f686c2` and `0682ebd` (CI assertion), `fef10ff` (.env example).

**Verification status:** implementation is committed; no push-triggered workflow run has yet been returned for the latest code/config commit. Treat the new CI negative test as pending until an actual workflow result and owner-side local checks are supplied. This closes the source/config implementation finding, not live SMTP delivery.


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
