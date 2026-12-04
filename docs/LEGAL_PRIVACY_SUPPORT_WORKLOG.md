# AjoCircle — Legal Pages and Support Workflow

**Operator:** Alphix Solution Limited  
**Product:** AjoCircle  
**Branch:** `feature/legal-privacy-support`  
**Started:** 4 December 2026  
**Status:** Implementation, user-reported final verification, desktop/mobile browser QA, and legal-content review completed; ready for pull-request merge.

## 1. Operator and product identity

- AjoCircle is the product name.
- Alphix Solution Limited is identified as the company operating the product.
- Public legal pages and support pages use this relationship consistently.
- Official support and privacy contact email supplied by the operator: `aalphablackk@gmail.com`.
- No company registration number, registered office address or telephone number has been invented.
- The support centre is the current in-product contact route.

## 2. Public legal information

- Added public Privacy Policy and Terms of Service pages.
- Added links to both pages in the public footer and registration form.
- Redesigned both pages with a responsive AjoCircle visual system, clear typography, section navigation, readable content cards and branded hero sections.
- The Privacy Policy describes account, group, financial-record, evidence, support and technical information; purposes and lawful bases; sharing; retention; data-subject rights; security and complaint routes.
- The Terms explain the current manual contribution and payout model: AjoCircle records user-submitted and user-confirmed activity but does not receive, hold, safeguard or transfer group funds.
- Public copy identifies Alphix Solution Limited as operator and removes the former unregistered-product notice and internal draft/legal-review disclaimers.
- Do not interpret the page design or wording as a guarantee of regulatory approval. The published policy must remain accurate to the actual production deployment and business operations.

## 3. Support ticket workflow and design

- Signed-in members can create support tickets with a subject, category and description.
- Each ticket receives a unique UUID reference. The interface displays the first eight characters as a short reference.
- Members can view their ticket list and the conversation for each ticket.
- Members can reply while a ticket is open, in progress or waiting for the member.
- Members cannot access another member's ticket, including by guessing its URL.
- Members cannot reply after a ticket is resolved or closed.
- Support tickets are manageable in Django Admin. Staff can assign tickets, set priority and status, add public replies, and add internal notes.
- Internal notes are excluded from the member-facing conversation.
- A staff reply moves a non-closed ticket to “Waiting for member”.
- The public Help & Support landing page explains how to sign in and contact support.
- Support tickets and messages are stored in the accounts app; migration `0004_support_tickets` creates the tables and indexes.
- No file attachments or email notifications are included in this initial support workflow.

## 4. Privacy and security considerations

- Ticket list and detail queries are scoped to the authenticated requester.
- Ticket reply endpoints are authenticated and POST-only.
- User-provided ticket content is rendered through Django template autoescaping.
- Internal messages are filtered out of the member-facing detail view.
- Do not ask members to submit passwords, card PINs or one-time codes through support.
- Support records may contain personal or financial context; staff access should be limited to people who need it.

## 5. Files added or changed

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
- `templates/accounts/support/ticket_detail.html`
- `templates/accounts/support/support_landing.html`
- `templates/public_base.html`
- `templates/components/sidebar_links.html`

## 6. Verification

The initial implementation was pulled and tested locally on 4 December 2026:

- `python manage.py migrate` — applied `accounts.0004_support_tickets` successfully.
- `python manage.py test accounts.test_legal_support` — 8 tests passed.
- `python manage.py check` — no issues.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- `python manage.py migrate --plan` — no pending operations.
- `git diff --check` — clean.
- `python manage.py test` — 573 tests passed.

The visual refinements, Alphix identity updates and published contact email were pulled and locally verified by the user: `python manage.py check` clean, 8 focused legal/support tests passed, full suite 573 tests passed, and `git diff --check` clean.

The operator subsequently confirmed that the final verification, desktop and mobile browser testing, and review of the legal wording/company details have been completed. This is recorded as user-confirmed completion; no additional command output or detailed browser test matrix was supplied in this handoff. The earlier automated results above remain the exact recorded test evidence.

## 7. Production accuracy checklist

Before treating the public policy as final production information, ensure that:
- Alphix Solution Limited is the correct legal name as shown on its registration documents.
- The company's official contact route and registered/business address are published where required.
- The actual hosting, email, database and file-storage providers are reflected in internal records and privacy disclosures.
- Cross-border data transfers and applicable safeguards match the production setup.
- Retention and deletion practices match actual system behaviour.
- The process for handling privacy requests and NDPC complaints is monitored and operational.
