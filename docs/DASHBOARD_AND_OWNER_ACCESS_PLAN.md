# AjoCircle — Owner Access and Role-Based Dashboard Plan

**Branch:** `feature/owner-approval-dashboard-workflow`  
**Base:** `master`  
**Status:** Core implementation and local automated verification complete; browser and live email acceptance pending  
**Created:** 4 December 2026

## 1. Product objective

Make AjoCircle a controlled, role-aware savings platform. Every verified account starts as a member. Group creation is a privileged capability granted only after the platform administrator reviews and approves an owner-access request.

The dashboard should surface the next useful actions for the signed-in user's role instead of encouraging everyone to create groups or showing generic, duplicated activity.

## 2. Account and owner-access lifecycle

1. A new account registers and verifies its email. Registration does not grant group-creation rights.
2. The account can join existing groups through their invitation/join flow, subject to the group's membership approval.
3. The member can open **Become an Ajo Owner** from the dashboard or sidebar.
4. The request form displays the account's current name, email and phone number and collects a short explanation of the proposed Ajo activity and relevant experience.
5. A member can have only one pending owner-access request at a time. Submission locks the user's database row inside a transaction before checking for another pending request. A rejected request may be resubmitted; request history is retained. This is enforced by the service and transaction, not a conditional unique constraint, because the local MySQL database does not reliably support that constraint.
6. The platform administrator receives an email with the applicant's details and a link to the protected review screen.
7. Only a platform superuser can approve or reject a request. Approval records who reviewed it and when, and grants the applicant the group-creation capability. Rejection records the reviewer and time without granting the capability.
8. Only approved owners (and platform superusers) can create groups. The permission is enforced on the server, not merely by hiding the UI.
9. Existing users who already own groups are grandfathered through a data migration so the change does not break existing groups or their owners.

## 3. Permission boundaries

- **Member:** may join groups, participate in approved memberships, contribute, and view member-appropriate information.
- **Approved Ajo owner:** retains member capabilities and can create/manage groups they own.
- **Platform administrator:** Django superuser; can review owner-access requests and perform platform administration.
- Django `is_staff` is not the Ajo-owner permission. Staff access and business-level owner access must remain separate.
- The public registration form must not accept role, staff, superuser, owner, or group-creation permission fields.
- Group creation must be protected at the view/service boundary to prevent direct POST requests from bypassing the UI.

## 4. Identity and bank-account consistency

- Registration must collect the member's correct full legal name, including at least a first and last name.
- Members should use the same name shown on the bank account they intend to use for their Ajo group's contribution destination.
- When an owner adds or changes group payment details, the account holder name must match the owner's saved AjoCircle full name. The check is enforced in the form and service layer.
- Name matching is a consistency check, not proof of bank-account ownership. A bank-account name enquiry through a supported payment provider is required before displaying a verified-account status.

## 5. Admin review and email

Use the existing protected Django Admin as the first owner-request review surface rather than building a second administration system.

- Email active platform superusers when a new request is committed. The message includes the applicant's contact details, reason, experience, submission time and a direct protected admin review link.
- Send the applicant an immediate receipt email after submission, then a separate decision email after approval or rejection.
- The email should include applicant identity, phone, reason/experience, submission time, and a direct link to the admin request record.
- Do not expose approval through a public or token-only email link. The administrator must authenticate to the admin panel and explicitly approve/reject.
- Keep the request and decision history in the database.
- Email dispatch should happen after transaction commit. Email failure must not roll back a valid request; it must be logged and visible for operational follow-up.
- If no active superuser email is configured, log a clear error rather than silently pretending an email was sent.

## 6. Dashboard information architecture

### Member view
- Welcome/profile summary.
- Membership and active-cycle summaries.
- **Become an Ajo Owner** panel with clear eligibility explanation and a request action.
- Request status: not requested, pending review, approved, or rejected (with resubmission option).
- Existing group activity and member actions.

### Approved owner view
- Show the groups the owner manages and a clear group-creation action.
- Show how many people are waiting to join.
- Keep contribution reviews, payout issues and cycle setup inside each group's workspace for now. Add dashboard shortcuts only after confirming the exact actions owners need most.

### Platform administrator view
- Use the protected Django Admin request list to review applications.
- Send active platform superusers an email when a new request arrives.
- Do not build a second admin dashboard for this first version.

## 7. Database and query-efficiency principles

- Store durable business facts (owner requests, status, reviewer and timestamps); do not store duplicate dashboard task rows that can become stale.
- Derive dashboard actions from the authoritative membership, contribution, payout and cycle records.
- Use `select_related`, `prefetch_related`, filtered aggregates, `Exists` and bounded result sets where appropriate.
- Avoid per-card/per-row queries and repeated `.count()` calls when a single aggregate can provide the same result.
- Keep each role's dashboard query scoped to the signed-in user and only load action types relevant to that role.
- Do not combine unrelated one-to-many joins into a single aggregate if they multiply counts; use subqueries or separate focused aggregate queries where correctness requires it.
- Strict query-count regression budgets are deferred for this first version; add them when dashboard action requirements and representative data volumes are defined.

## 8. Implementation sequence and status

1. Add owner-access request model, status constraints, indexes and migration — implemented.
2. Backfill approval for existing Ajo group owners and owner memberships — implemented in the migration; target-environment browser/data verification remains.
3. Add request form, member submission/status page, duplicate-pending protection and email notification — implemented; live provider delivery remains to be verified.
4. Add superuser-only Django Admin review actions with reviewer/timestamp audit fields — implemented; browser verification remains.
5. Enforce approved-owner permission on group creation and hide/replace create-group links for members — implemented; browser verification remains.
6. Add the **Become an Ajo Owner** sidebar and dashboard panel — implemented.
7. Refactor dashboard data loading into role-scoped, query-efficient selectors — implemented to the agreed lightweight dashboard scope.
8. Add broad dashboard task sections using authoritative records, direct links and deduplication — deferred; not part of this branch's agreed first-version scope.
9. Add tests for permission bypasses, email, duplicate requests, approval/rejection, legacy-owner migration and dashboard query behaviour — automated suite passes locally (549 tests); strict query-count regression coverage is deferred.
10. Update the branch work log and product audit; run focused tests, migration checks, full suite and browser QA before opening/merging a PR — documentation and local automated checks updated; browser QA and live email delivery remain.

## 9. Acceptance criteria

- A newly registered and email-verified user cannot create a group through either GET or POST until approved.
- A normal member can still join existing groups and use member workflows.
- A member can submit one pending request and sees its current status.
- Duplicate pending requests are prevented by a transaction that locks the applicant's user row before checking for an existing pending request. There is no conditional unique database constraint because the project uses MySQL locally.
- Active platform superusers receive a notification email after a request commits, and the applicant receives a receipt email.
- The applicant receives a clear decision email after approval or rejection.
- Only a platform superuser can approve/reject requests.
- Approval grants group creation immediately; rejection does not.
- Reviewer, decision timestamp and request details remain auditable.
- Existing group owners retain the ability to create/manage groups after migration.
- Dashboard actions are role-specific, use simple language and link to the right workflow. The first version focuses on groups, join requests and owner-access status rather than trying to show every possible task.
- Local automated tests and Django/migration checks pass. Browser permission/workflow checks and real email delivery must be completed before merge.
- Strict dashboard query-count regression budgets are deferred; avoid claiming they are covered by the current test suite.

## 10. Out of scope for this branch unless separately agreed

- Automated bank transfers, Paystack/Flutterwave integrations or custody of funds.
- SMS notifications.
- Public self-service admin registration or emailed approval links that bypass admin authentication.
- Replacing all existing group lifecycle workflows or introducing a general-purpose workflow engine before the real action requirements are mapped.
- Broad dashboard task aggregation and strict query-count regression budgets.

## 11. Local verification record

Developer-reported local results on 4 December 2026:

- `python manage.py test accounts.tests.DashboardSimplificationTests` — 2 passed.
- `python manage.py test groups.tests.GroupCreationParticipationTests` — 2 passed.
- `python manage.py test` — 549 passed in 46.947 seconds.
- `python manage.py check` — no issues (0 silenced).
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `python manage.py migrate --plan` — no planned migration operations.
- `git diff --check` — no whitespace errors reported.
- `git status` — clean; branch up to date with origin.

These are local results, not GitHub Actions results. Browser acceptance and live Gmail/Google Workspace delivery remain outstanding.
