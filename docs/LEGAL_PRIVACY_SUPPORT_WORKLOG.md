# AjoCircle — Legal Pages and Support Workflow

**Branch:** `feature/legal-privacy-support`  
**Started:** 4 December 2026  
**Status:** Implementation committed; local verification and product acceptance pending.

## 1. Public legal information

- Added public Privacy Policy and Terms of Service pages.
- Added links to both pages in the public footer.
- Linked the pages from the registration form.
- The pages identify AjoCircle as the current operating name and explicitly avoid representing it as an incorporated company.
- The Terms explain the current manual contribution and payout model: AjoCircle records user-submitted and user-confirmed activity but does not receive, hold, safeguard, or transfer group funds.
- The Privacy Policy describes account, group, financial-record, evidence, support and technical information; purposes and potential lawful bases; sharing categories; retention principles; data-subject rights; security and complaint routes.
- The pages are draft product notices, not legal advice. They must be reviewed against the actual operator, hosting, email, database and file-storage arrangements before public launch.

## 2. Support ticket workflow

- Signed-in members can create support tickets with a subject, category and description.
- Each ticket receives a unique UUID reference. The interface displays the first eight characters as a short reference.
- Members can view their ticket list and the conversation for each ticket.
- Members can reply while a ticket is open, in progress or waiting for the member.
- Members cannot access another member's ticket, including by guessing its URL.
- Members cannot reply after a ticket is resolved or closed.
- Support tickets are manageable in Django Admin. Staff can assign tickets, set priority and status, add public replies, and add internal notes.
- Internal notes are excluded from the member-facing conversation.
- A staff reply moves a non-closed ticket to “Waiting for member”.
- Support tickets and messages are stored in the accounts app; migration `0004_support_tickets` creates the tables and indexes.
- No file attachments or email notifications are included in this initial support workflow. Those can be added after the core workflow is accepted and tested.

## 3. Privacy and security considerations

- Ticket list and detail queries are scoped to the authenticated requester.
- Ticket reply endpoints are authenticated and POST-only.
- User-provided ticket content is rendered through Django template autoescaping.
- Internal messages are filtered out of the member-facing detail view.
- Do not ask members to submit passwords, card PINs or one-time codes through support.
- Support records may contain personal or financial context; staff access should be limited to people who need it.

## 4. Files added or changed

- `accounts/models.py`
- `accounts/support_forms.py`
- `accounts/views.py`
- `accounts/urls.py`
- `accounts/admin.py`
- `accounts/migrations/0004_support_tickets.py`
- `accounts/test_legal_support.py`
- `templates/legal/privacy_policy.html`
- `templates/legal/terms_of_service.html`
- `templates/accounts/support/ticket_list.html`
- `templates/accounts/support/ticket_form.html`
- `templates/accounts/support/ticket_detail.html`\n- `templates/accounts/support/support_landing.html`
- `templates/public_base.html`
- `templates/components/sidebar_links.html`

## 5. Verification still required

Run the focused tests and full suite locally after pulling this branch. Also run:

- `python manage.py check`
- `python manage.py makemigrations --check --dry-run`
- `python manage.py migrate --plan`
- `git diff --check`

Then manually verify:
- Public legal pages open without signing in.
- Registration displays working links to Privacy and Terms.
- A member can create a ticket, view its reference and reply.
- A second member cannot open the first member's ticket.
- Staff can assign, prioritise, reply and resolve tickets in Django Admin.
- Internal notes never appear in the member conversation.
- Closed tickets reject further member replies.

No test result or browser acceptance is claimed in this work log until the local checks are actually run.

## 6. Pre-launch legal decisions

Before public launch, confirm and update:
- The natural person or future registered entity legally operating the service, its address/residence and formal privacy contact.
- The actual processors and service providers, including hosting, email, database and file storage.
- Whether personal data is transferred outside Nigeria and the safeguards used.
- A practical retention schedule for account, support, financial and evidence records.
- The process and responsible contact for data-subject requests and NDPC complaints.
- Legal review of the Terms, including consumer protection, liability, dispute handling and the final financial-services boundary.
