# AjoCircle — Product Implementation Audit

Repository: aalphablackk/ajo  
Audited ref: feature/contribution-workflow-hardening  
Audited commit: 2ffc478bc2e89d3e12ebb754a21677fa25f2786c  
Audit date: 4 December 2026  
Related branch log: docs/BRANCH_WORKLOG.md

## 1. Executive summary

AjoCircle is a server-rendered Django application for managing rotational group savings. The repository contains substantial implementation for account access, group membership, cycle setup, payout rotation, existing-Ajo onboarding, contribution submissions and review, manual payout recording/confirmation/disputes, notifications, and role-specific financial reports.

The developer reported a clean local full-suite run of **522/522 tests** on commit 2ffc478, plus successful Django system and migration checks. This is strong automated coverage for implemented backend workflows. It does not establish production readiness, third-party email delivery, browser/device compatibility, or operational resilience.

The next development phase should close operational and product gaps rather than rebuild existing workflows.

Status legend:
- **Implemented in source:** routes, models/services, templates and relevant automated tests are present.
- **Partially implemented / verify:** core source exists, but broader workflow coverage or live environment validation remains.
- **Not found in audited repository:** no implementation was identified in the inspected tree. Confirm product requirements before treating it as a committed feature.
- **Intentional manual workflow:** current design uses human confirmation rather than automation; not automatically a defect.

## 2. Product capability inventory

| Area | Current implementation found | Audit status |
|---|---|---|
| Accounts | Custom email-based user model, registration, login/logout, profile editing, email verification, resend throttle, password reset/change, login and reset throttling | Implemented in source; email-provider verification remains |
| Phone identity | Nigerian number normalization and uniqueness; phone_verified field exists | Partial; no phone OTP/verification flow found |
| Group creation/settings | Group form, owner membership, status controls, invitation activation, publish/close/reopen, edit and delete restrictions | Implemented in source |
| Invitations/membership | Token-based invitation detail/request, approval/rejection, removal/re-addition, membership history, leave rules | Implemented in source |
| Cycle setup | New/existing cycle types, participant selection, owner participation preference, manual/random rotation, confirmation, first payout date | Implemented in source |
| Schedule calculation | Daily, weekly, biweekly and monthly date calculation, including month-end/leap-year handling | Implemented in source |
| Round progression | Owner-triggered POST action advances to the next scheduled round; final round completes the cycle; outstanding contributions may remain open | Implemented, intentionally manual |
| Existing Ajo migration | Start tracking without importing history; basic migration marks previously paid participants without fake financial records; detailed history import, member review, dispute and correction paths | Implemented in source; manual end-to-end QA still needed |
| Group payment details | Nigerian bank details, owner-only changes, account-change reason, immutable version history and notifications | Implemented in source; no bank-account ownership verification found |
| Contributions | Member submission, payment reference, private evidence upload, owner verification/rejection, partial submissions and outstanding/funding calculations | Implemented in source; human bank-transfer verification |
| Payouts | Owner records transfer/evidence; recipient confirms or disputes; owner resolves dispute as failed/reversed before replacement; history retained | Implemented in source; human bank-transfer workflow |
| Notifications | Persistent in-app notifications, unread status endpoint/polling, mark-read/read-all, event-specific destinations, email dispatch on transaction commit, optional browser chime | Implemented in source; task aggregation is incomplete |
| Dashboard attention | Per-group pending membership requests and unread notifications listed with counts and direct workspace links | Implemented in source; not a complete task engine |
| Financial reporting | Owner/member scoped report summaries and print/save-as-PDF browser flow | Implemented in source; export formats and accounting reconciliation are limited |
| Public site | Landing page and registration/login entry points | Basic public presence found |
| API | Django REST Framework is installed, but no API routes were found in the inspected URL configuration | Not found in audited repository |
| Automated payments | No Paystack, Flutterwave, bank API, direct debit or webhook integration found | Not implemented; consistent with current manual-confirmation MVP decision |
| SMS | No SMS provider or SMS dispatch integration found | Not implemented; previously treated as optional/future |
| Background jobs | No Celery/RQ/worker configuration or scheduled reminder task found; round progression is owner-triggered | Not found in audited repository |
| Legal/support content | No privacy policy, terms of service, or dedicated support/help workflow found in inspected route/template tree | Not found; launch-readiness gap |
| Browser E2E/CI | No browser automation suite or GitHub Actions workflow files appeared in the audited repository tree | Not found in audited repository |
| Deployment runbook | .env.example and production-oriented settings exist; no complete deployment/backup/restore runbook was found | Partial |

## 3. Prioritized gaps and recommended work

### P0 — Before public launch

#### P0.1 Production deployment and operations verification
Settings include production security checks, HTTPS redirect, secure cookies, HSTS, explicit hosts, SMTP configuration and database cache requirements. Source configuration alone does not prove the deployed environment is correct.

Work required:
- Select and document the production host/platform and database.
- Verify HTTPS, domain/ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, proxy SSL header behaviour and HSTS policy.
- Create and verify the database cache table if database cache is used.
- Configure and test SMTP with a verified sender and public HTTPS SITE_URL.
- Run collectstatic and verify WhiteNoise/static manifest behaviour.
- Define database, uploaded-media and private-evidence backups; test restoration.
- Confirm DEBUG=False and that secrets are supplied through deployment environment variables.
- Add a deployment checklist and rollback procedure.

Acceptance evidence: deployment checklist, successful staging/production smoke tests, backup/restore evidence, and no secrets committed.

#### P0.2 Persistent and private file storage
Contribution and payout evidence uses a private FileSystemStorage rooted at PRIVATE_MEDIA_ROOT and blocks public URL generation. Profile images use the default file storage. This is appropriate for local development, but a single-instance local disk can be lost on redeploy or unavailable across multiple app instances.

Work required:
- Choose persistent production storage for profile pictures and private financial evidence.
- Keep evidence private; authorize every download by group owner/record submitter/recipient as appropriate.
- Define encryption, retention, backup, malware/content scanning and deletion policies.
- Test storage behaviour across deploy/restart and, if applicable, multiple instances.

Acceptance evidence: private files remain accessible to authorized users after redeploy; unauthorized users cannot retrieve them; backups can restore them.

#### P0.3 Privacy, terms and financial-use disclosures
The application handles names, email addresses, phone numbers, bank account details, payment references and evidence files. No dedicated privacy policy, terms of service or financial-use disclosure pages were found in the audited tree.

Work required:
- Publish privacy policy, terms of use, data retention/deletion policy and support/contact route.
- Explain that AjoCircle records and organizes group activity; manual confirmation is not proof that a bank transfer settled unless the owner/recipient confirms it.
- Explain platform limitations, dispute handling and that AjoCircle does not hold or custody funds under the current manual-transfer model.
- Define account closure and personal-data export/deletion procedures, including retention constraints for financial/audit records.

Acceptance evidence: public pages linked from registration/footer and reviewed for the actual product/payment model.

#### P0.4 End-to-end release QA
The reported 522 tests are Django tests. No browser automation suite or CI workflow was present in the inspected repository tree, and external SMTP/production infrastructure has not been validated.

Work required:
- Add a repeatable CI pipeline for dependency install, Django checks, migration drift and full tests.
- Add browser E2E smoke tests for registration, group creation, join request, approval, cycle setup, contribution, payout, notification and report.
- Test phone/tablet/desktop layouts, keyboard navigation, form validation, upload errors and loading states.
- Verify real email delivery and logo rendering using the selected SMTP provider.

Acceptance evidence: green CI for the merge commit, E2E run report and browser/device QA checklist.

### P1 — Next product development branch

#### P1.1 Complete role-specific attention/task engine
The dashboard attention section currently includes pending membership requests for groups the user owns and unread group notifications addressed to the user. It does not independently query every unresolved business action. For example, an owner may read a contribution-submitted notification without reviewing the pending submission; that group can then disappear from the unread-notification-based attention list while the submission remains pending.

Work required:
- Define actionable tasks by role: owner, member and payout recipient.
- Include pending contribution reviews, payout confirmations/disputes/resolutions, historical-record reviews/disputes, incomplete group setup where appropriate, and membership requests.
- Derive task state from authoritative records, not only notification read state.
- Link each task to the exact relevant tab/record and avoid duplicate counts when both a notification and underlying task exist.
- Add tests for read-notification-but-pending-task cases, multi-group counts, role scoping and task resolution.

#### P1.2 Reminders and due-date communication
Schedule dates are calculated and round advancement checks the scheduled date, but no recurring background reminder system was found.

Work required:
- Decide whether reminders are needed for upcoming contribution due dates, overdue contributions, upcoming payout turns and unresolved payout confirmations.
- If approved, introduce a background scheduler/worker or a reliable scheduled management command.
- Add per-user/group reminder preferences, idempotency keys, retry handling and quiet-hour rules.
- Keep reminders separate from financial confirmation; never mark a contribution paid automatically.

#### P1.3 Phone verification
The user model has phone_verified, but no OTP provider, OTP model, verification endpoint or phone-verification UI was found.

Work required: decide whether verified phone numbers are required for account trust or future SMS. If yes, add provider abstraction, OTP expiry/rate limits, resend throttles and tests. If not required for MVP, remove the misleading verification affordance/flag or clearly defer it.

#### P1.4 Reporting and exports
The current report is role-scoped and printable through the browser. No CSV/XLSX export or formal reconciliation export was found.

Work required: decide which exports users need (CSV/PDF, date filters, cycle filters, member ledger, payout ledger, outstanding obligations) and define accounting semantics before implementation. Browser print-to-PDF is available now; do not describe it as a generated server-side PDF export.

#### P1.5 Notification preferences and delivery observability
The optional sound preference is stored in browser localStorage, so it is device/browser-specific. Email failures are logged and do not roll back committed financial records.

Work required:
- Decide whether sound/email preferences should be account-level and synchronized across devices.
- Add delivery status/retry visibility or a safe operational queue for failed email delivery.
- Add notification retention/archive policy and avoid sending unnecessary duplicate notifications.

#### P1.6 API and integration strategy
Django REST Framework is in requirements and INSTALLED_APPS, but no API endpoints were found in the inspected URL configuration.

Work required: decide whether mobile apps, partner integrations or a separate frontend are planned. If not, remove unused API dependencies; if yes, define authenticated, permission-scoped, versioned APIs and API tests.

### P2 — Later / optional capabilities

- Payment-provider integration (Paystack/Flutterwave/bank transfer verification) only after product, fees, compliance and reconciliation decisions. The current manual confirmation flow is a valid MVP choice.
- SMS notifications, only if user demand and delivery economics justify them.
- Group analytics, downloadable statements, CSV/XLSX and richer owner/member dashboards.
- Account self-service data export and account closure workflows.
- MFA/passkeys or stronger account recovery controls if the threat model and user base require them.
- Admin support tooling for investigating disputes, abusive accounts and failed notification delivery, with audited staff access.
- Localization and accessibility improvements as the audience expands.

## 4. Important workflow rules already present

These are not gaps to rebuild:
- Existing-Ajo onboarding is optional. A group can start tracking without importing historical records.
- Basic migration can identify participants who have already received a turn without fabricating old contribution or payout amounts.
- Detailed historical import is available for groups that want full historical records and member review.
- Live contributions and payouts are separated from historical records.
- Contributions are manually submitted and owner-verified.
- Payouts are manually recorded and recipient-confirmed; disputed attempts must be resolved before a replacement is recorded.
- Round progression is owner-triggered and date-gated. Outstanding contributions can remain open after a round advances.
- Payment account changes have versioned history and require a reason.
- Evidence files are intended to remain private.

These rules should be preserved unless product requirements are deliberately changed.

## 5. Security and data integrity review notes

Positive controls found in source:
- Unique user email and phone number, with phone normalization.
- Unique membership per group, cycle participant per cycle and payout position per cycle.
- Owner-only management operations and membership-scoped report/evidence access paths.
- POST-only controls for sensitive actions such as leave/delete, contribution review, payout actions and round advancement.
- Transactional service functions and row locking in sensitive historical import and round advancement paths.
- Immutable historical review/payment-detail history protections in model methods.
- Private evidence storage rejects public URL generation.
- Payout dispute resolution preserves the previous attempt and review events.

Still requiring targeted verification:
- Run authorization tests against every object-level endpoint, including malformed/cross-group IDs and staff/admin paths.
- Review all model/service writes for use of full_clean/database constraints where appropriate; Django model save does not automatically call full_clean.
- Confirm transaction/locking behaviour against the actual production database engine and isolation level.
- Test upload MIME/content validation, size limits, malicious files and storage cleanup.
- Confirm database/media backup encryption and access logging.
- Perform dependency vulnerability review and pin/lock a reproducible deployment dependency set.

## 6. Verification record and limitations

Developer-reported local results on audited branch head 2ffc478:
- Full Django suite: **522/522 passed** in 108.188 seconds.
- Dashboard attention tests: 5/5 passed.
- Account tests: 39/39 passed.
- python manage.py check: passed with no issues.
- python manage.py makemigrations --check --dry-run: no changes detected.
- git diff --check: clean.
- git status --short: empty.

The audit reviewed the repository tree, key Django models/services/views/routes, core templates, static JavaScript, environment example, requirements and existing branch work log. This is a source-level audit, not a penetration test, complete manual browser run, live SMTP test, production deployment inspection or independent execution of the 522 tests.

## 7. Recommended branch sequence after this PR merges

1. Merge PR #2 only after its final review and required manual/release checks. Do not create the next feature branch from the unmerged feature branch if the intention is to keep PR boundaries clean.
2. Update local master from origin after merge.
3. Create the next branch from the updated master, for example: feature/actionable-attention-center.
4. Implement role-specific tasks with clear acceptance tests and no duplicate notification/task counting.
5. Follow with a separate feature/production-readiness branch for persistent private storage, CI/E2E, operational runbooks and legal/support pages if those are not handled before launch.

## 8. Suggested first next-branch acceptance criteria

- Owner sees pending join requests per group.
- Owner still sees pending contribution reviews even after reading the notification.
- Recipient sees payout awaiting confirmation even after reading the notification.
- Disputed payout appears for the owner until resolved.
- Historical review/dispute appears for the relevant owner/member.
- Member sees only their own required actions.
- Each action opens the exact group and relevant tab/record.
- Resolving an action removes it from the queue without deleting its audit history.
- Counts are deterministic, scoped and not duplicated by multiple unread notifications.
- Dashboard remains useful with many groups and works at mobile and desktop widths.

---
**Audit conclusion:** The core rotational Ajo lifecycle is substantially implemented in source and has strong Django test coverage. The most important next product improvement is a true role-aware task engine; the most important launch risks are production operations/storage, privacy/legal disclosures, and external/browser verification.

## 9. Reminder and email delivery update — 4 December 2026

### Implemented in source on the working branch; verification pending
- Gmail SMTP configuration now validates that the authenticated account and visible From address match when `smtp.gmail.com` is selected.
- The example environment file documents Gmail SMTP on port 587 with TLS and a Google App Password.
- Contribution reminders are persisted in a dedicated model with a unique round/participant/stage constraint.
- Daily cycles have a single scheduled-date reminder. Weekly, biweekly and monthly cycles have reminders two days before, on the scheduled date and once three days after.
- Reminders are created only for active participants with approved memberships in active cycles and active/upcoming platform rounds whose contribution window remains open.
- A member with pending plus verified submissions equal to or above the per-member contribution amount is not reminded.
- A management command is available: `python manage.py send_contribution_reminders`. It should be scheduled daily for 8:00 PM in `Africa/Lagos`.
- The command does not automatically create a cloud scheduler, Windows Task Scheduler task or cron entry. Deployment configuration remains an operator responsibility.

### Deliverability limitations
- SMTP acceptance and successful delivery to a mailbox do not guarantee inbox placement.
- A consumer `gmail.com` address is not a DNS domain controlled by the application owner. SPF, DKIM and DMARC records cannot be edited for `gmail.com`.
- For a custom domain, authenticate the sending domain with the selected provider and publish the provider-issued SPF/DKIM records; introduce DMARC carefully after alignment is confirmed.
- Gmail App Password SMTP is suitable for an initial low-volume setup but does not guarantee inbox placement or provide the full bounce/complaint telemetry of a transactional email provider.
- Real Gmail SMTP authentication, inbox/spam placement, scheduled execution and retry/monitoring behaviour still require operational verification.

### Outstanding verification before merge
- Run the reminder tests and full Django suite.
- Apply migration 0030 and verify `makemigrations --check --dry-run`.
- Verify Gmail SMTP credentials using a dedicated test recipient and inspect both inbox and spam.
- Configure and test the daily 8:00 PM scheduler in the target deployment environment.
- Confirm log monitoring and operational alerting for failed scheduled command runs.


## 10. Final branch verification update — 4 December 2026

The earlier verification record above described commit `2ffc478` and the 522-test suite. It is superseded for the final feature-branch head by the developer-reported local run at `f129032ec2ed1d84045738850dda9bca82c8138c`:

- `python manage.py test groups.test_reminders`: **9/9 passed**.
- `python manage.py test`: **533/533 passed** in 246.588 seconds.
- `python manage.py check`: no issues.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `git diff --check`: clean.
- `git status`: clean working tree and up to date with the remote feature branch.
- Gmail sign-in verification email: developer confirmed receipt in the test inbox.

The local test result is developer-reported evidence, not a GitHub Actions run. The pull-request-run lookup for the audited head commit returned no runs, so CI is not independently verified here.

### Final reminder and email verification interpretation

Automated tests cover reminder date rules, exclusions, creation and repeat-run idempotency. The Gmail test verifies receipt of the sign-in verification email in the tested environment. Neither result proves that every notification/reminder template reaches every provider or that a production scheduler is configured.

Still required after deployment:
- Schedule the reminder management command daily at 8:00 PM `Africa/Lagos` and verify an actual run and logs.
- Validate reminder delivery with real active groups, outstanding member contributions and verified recipient addresses.
- Monitor SMTP failures; a persistent email outbox/retry worker is not included.
- Complete the P0 deployment/storage, privacy/legal, browser E2E and release QA items in this audit.

These operational and launch-readiness gaps do not invalidate the automated branch checks, but they must remain visible in the release plan.
