# AjoCircle — Owner Access and Dashboard Work Log

**Branch:** `feature/owner-approval-dashboard-workflow`  
**Base:** `master`  
**Started:** 4 December 2026  
**Status:** Implementation, automated verification, browser acceptance and live owner-access email checks completed; ready for merge.

## 1. Owner access requests

- Added `AjoOwnerAccessRequest` to the accounts app.
- Requests store the applicant's name, email, phone number, reason, experience, status, reviewer, review time and admin note.
- Members must verify their email before submitting a request.
- Members can have only one pending request. The submission service locks the account row in a database transaction before checking for another pending request. This avoids relying on a conditional unique constraint that is not supported consistently by the project's local MySQL database.
- Rejected requests remain in the database. The member can submit a new request, so the request history is kept.
- The form starts with the member's account details but allows them to correct the contact details included in the request.

## 2. Existing owners and group creation

- Migration `accounts.0003_ajo_owner_access_request` creates the request table and marks current `AjoGroup.owner` accounts as approved.
- This preserves existing group owners when the new permission check is introduced.
- The group creation view checks for an approved request before showing the form or accepting a POST. Platform superusers can also create groups.
- The My Groups page and dashboard no longer show the create-group action to regular members.
- Existing invitation-based group joining is unchanged.

## 3. Admin review and email

- Added an owner-request list in Django Admin.
- Only platform superusers can view and review these requests.
- Admin actions allow selected pending requests to be approved or rejected.
- Each decision stores the reviewer and review time. Admin notes can be added to the request.
- A new request sends an email to active platform superusers after the database transaction commits. The email includes applicant contact details, reason, experience, submission time and a link to the protected admin list.
- The applicant receives an email after approval or rejection.
- The applicant receives an immediate receipt email after submission, with the review process and dashboard link.
- Admin notifications link directly to the individual request record. Approval and rejection emails explain the outcome and next steps.
- Email failures are logged and do not undo the saved request or decision. Delivery still depends on the configured email provider.

## 4. Identity and group bank-account name checks

- Public registration requires at least a first and last name, rejects digits and invalid name characters, and trims repeated spaces.
- The registration form tells members to use the correct full legal name shown on their bank account.
- When a group owner adds or changes the group's contribution bank details, the account name must match that owner's AjoCircle full name (case-insensitive, with whitespace normalized).
- The same name check is enforced in both the form and the payment-details service, so a direct service call cannot bypass it.
- This consistency check reduces avoidable mismatches but does not independently prove bank-account ownership. Provider-based account-name enquiry should be added before treating the account as verified.

## 5. Simpler dashboard

- Reduced the dashboard to a small set of counts and two clear group lists.
- Members see their groups, active savings rounds and the owner-access request status.
- Approved owners see the groups they manage, a create-group action and the number of people asking to join.
- Removed the previous large attention-card section from the dashboard.
- Updated labels and instructions to use shorter, more familiar English.
- Added a simple owner-access request page and a sidebar link for members who are not yet approved.
- The My Groups page now shows owner actions only to approved owners.
- Contribution reviews, payouts, cycle actions and detailed notifications remain inside the relevant group workspace in this version.

## 6. Files changed

- `accounts/models.py`
- `accounts/forms.py`
- `accounts/services.py`
- `accounts/notifications.py`
- `accounts/context_processors.py`
- `accounts/views.py`
- `accounts/urls.py`
- `accounts/admin.py`
- `accounts/migrations/0003_ajo_owner_access_request.py`
- `accounts/test_owner_access.py`
- `accounts/tests.py`
- `groups/forms.py`
- `groups/services.py`
- `groups/tests.py`
- `groups/views.py`
- `templates/accounts/register.html`
- `config/settings.py`
- `templates/accounts/dashboard.html`
- `templates/accounts/owner_access_request.html`
- `templates/components/sidebar_links.html`
- `templates/groups/my_groups.html`
- `docs/DASHBOARD_AND_OWNER_ACCESS_PLAN.md`

## 7. Local automated verification

The developer ran the following checks locally on 4 December 2026 after pulling the latest branch commit:

| Command | Result |
|---|---|
| `python manage.py test accounts.tests.DashboardSimplificationTests` | 2 tests passed |
| `python manage.py test groups.tests.GroupCreationParticipationTests` | 2 tests passed |
| `python manage.py test accounts.test_owner_access` | 17 tests passed in 2.785 seconds |\n| `python manage.py test` | 551 tests passed in 72.767 seconds |
| `python manage.py check` | No issues (0 silenced) |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py migrate --plan` | No planned migration operations |
| `git diff --check` | No whitespace errors reported |
| `git status` | Working tree clean; branch up to date with origin |

The full test run also reported no Django system-check issues. The developer additionally ran `python manage.py check` (no issues), `python manage.py makemigrations --check --dry-run` (no changes detected), `python manage.py migrate --plan` (no planned operations), `git diff --check` (clean), and `git status` (working tree clean and branch up to date with origin). These are developer-reported local results; no GitHub Actions run has been recorded for this branch.

## 8. Owner-access email design

The owner-access workflow now uses branded HTML emails with plain-text alternatives for all four messages:

- Applicant request receipt.
- Platform superuser review notification.
- Applicant approval decision.
- Applicant rejection decision, including the review note when one is present.

The templates use the AjoCircle forest-green, navy and warm-gold identity, a responsive table-based layout for email-client compatibility, clear status labels, and action links. The notification service renders both HTML and text versions and sends them as a multipart email. The text versions remain usable when an email client blocks HTML.

Automated tests cover the multipart content and decision-specific content. After pulling the latest branch, the developer confirmed `python manage.py test accounts.test_owner_access` passed all 17 tests and the full suite passed all 551 tests. The developer also confirmed that the owner-access email flow is working correctly in the configured Gmail/Google Workspace inbox. This live inbox confirmation is separate from, and additional to, the automated email tests.

## 9. Browser and live email acceptance

The developer previously confirmed that the owner-access browser workflow was working correctly and has now explicitly confirmed that the owner-access email flow is working correctly in the configured Gmail/Google Workspace inbox. The live email confirmation complements the automated tests; it is not inferred from test success alone.

The browser acceptance scope covered the member owner-access journey, approval-gated group creation, administrative review and the existing group-joining flow. The automated test suite additionally exercises the server-side permission checks and owner-access decision paths.

The four owner-access messages are the applicant receipt, platform-superuser review notification, approval decision and rejection decision. They are implemented as branded HTML emails with plain-text alternatives. The applicant receipt and decision emails link to the dashboard; the admin notification links to the protected individual request record. Email delivery failures are logged and do not roll back saved requests or decisions.

Production delivery still depends on correct Gmail/Google Workspace SMTP configuration, a public HTTPS `SITE_URL`, and correctly served static assets. Continue monitoring provider delivery after deployment.

## 10. Scope decisions and deferred work

- The dashboard intentionally stays lightweight: it shows group membership and high-level owner information, while contribution reviews, join requests, payout actions, cycle actions and notification details remain inside the relevant group workspace.
- Dashboard-wide actionable task sections and strict query-count regression budgets are deferred until the most useful owner actions are confirmed. Do not describe these as completed in this branch.
- A name match against the saved legal name is not bank-account ownership verification. Provider-based account-name enquiry remains future work.
- No GitHub Actions run has been recorded for this branch. Local test results must not be described as CI results.

## 11. Full-suite compatibility follow-up

The dashboard intentionally stays lightweight: it shows group membership and high-level owner information, while contribution reviews, join requests, payout actions, and notification details remain inside the relevant group workspace. Tests that expected dashboard-level unread-notification badges and a `groups_needing_attention` collection were stale relative to this approved design and have been replaced with checks that detailed notification content is not exposed on the dashboard.

Group-creation participation tests now create an explicitly approved `AjoOwnerAccessRequest` before submitting the create-group form. This preserves the production permission gate while testing the intended owner participation behavior for approved owners.
