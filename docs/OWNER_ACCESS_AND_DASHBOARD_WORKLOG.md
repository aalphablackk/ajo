# AjoCircle — Owner Access and Dashboard Work Log

**Branch:** `feature/owner-approval-dashboard-workflow`  
**Base:** `master`  
**Started:** 4 December 2026  
**Status:** Core implementation committed; local verification pending.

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

## 7. Verification still required

The code has been committed to this branch through GitHub. It has **not** been run in the developer's local environment yet. Do not treat the tests below as passed until their output is checked.

Run these commands from `C:\\ajo` after pulling:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test accounts.test_owner_access
python manage.py test accounts.tests
python manage.py test groups.tests
python manage.py test
git diff --check
git status
```

Also verify manually:

1. A normal member cannot open or POST to `/groups/create/`.
2. The member can still join an existing group using an invitation link.
3. The member can submit an owner request after verifying their email.
4. The active platform admin receives the request email.
5. A non-superuser staff account cannot review owner requests in Django Admin.
6. A superuser can approve and reject requests.
7. The member receives the decision email.
8. Approval allows group creation; rejection does not.
9. Existing group owners can still manage their groups after migration.
10. Dashboard and My Groups pages show the correct actions on mobile and desktop.

Do not merge until migration checks, focused tests, full tests and browser checks are complete. Record the exact command output and any failures here before requesting review.

## Full-suite compatibility follow-up

The dashboard intentionally stays lightweight: it shows group membership and high-level owner information, while contribution reviews, join requests, payout actions, and notification details remain inside the relevant group workspace. Tests that expected dashboard-level unread-notification badges and a `groups_needing_attention` collection were stale relative to this approved design and have been replaced with checks that detailed notification content is not exposed on the dashboard.

Group-creation participation tests now create an explicitly approved `AjoOwnerAccessRequest` before submitting the create-group form. This preserves the production permission gate while testing the intended owner participation behavior for approved owners.
