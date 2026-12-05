# Functional audit and UI/UX polish work log

## Branch

`feature/functional-audit-ui-ux-polish`

Base: `ab6c0ba8c2a40b51885d149026921907ee138632`

## Completed in the first implementation slice

### Guided public landing page
- Reworked the homepage as a step-by-step AjoCircle product tour.
- Added a compact lifecycle overview and clearer first-time visitor introduction.
- Explained owner, member and recipient responsibilities.
- Clarified that the owner records a payout and the recipient confirms receipt or raises a dispute.
- Explained that existing-Ajo history import is optional and that groups can start tracking from now.
- Added a plain-language financial-use disclosure: the group transfers money directly; AjoCircle does not receive, hold, safeguard or transfer group funds.
- Updated public navigation labels to make the product tour and role guide easier to discover.
- Added a dedicated responsive stylesheet for the landing page rather than adding more broad overrides to the main application stylesheet.
- Replaced hard-coded public logo paths with Django static template references.

### Audit documentation
- Added `docs/FUNCTIONAL_UX_SECURITY_AUDIT.md` with source-review findings, risk priorities, test/QA acceptance gates and limitations.
- The existing `docs/PRODUCT_AUDIT.md` remains useful historical context. The new audit should be updated as each finding is inspected and resolved.

## Commits

- `8876015` — feat(landing): turn homepage into guided AjoCircle tour
- `e16db4c` — style(landing): add responsive guided tour styles
- `8bee832` — style(landing): link tour styles and clarify public navigation
- `a1841b9` — docs(audit): add functional UX and security audit baseline

## Verification status

No local test suite or browser was run by the remote source-editing workflow. Do not treat the above commits as tested.

The developer should run the focused checks and full suite locally after pulling. The homepage must also be inspected at mobile, tablet and desktop widths, in both anonymous and authenticated states.

## Next implementation slices

1. Route/permission matrix and cross-group authorization tests.
2. Contribution/payout/round service invariant review and concurrency tests.
3. Dashboard actionable-task aggregation based on authoritative records.
4. Performance pass for dashboard, workspace, reports and long lists.
5. Template-by-template UI consistency, responsive and accessibility pass.
6. Production readiness evidence: private persistent storage, backups, scheduler, SMTP, CI and staging checks.

Do not merge until the test, manual QA and security acceptance gates in `FUNCTIONAL_UX_SECURITY_AUDIT.md` have been reviewed.


## Follow-up refinement — photographic hero and landing-page CSS

- Restored the existing community photograph at `static/images/landing/hero-community.jpg` in the first/hero section, matching the visual approach used by the previous landing page.
- Kept the new guided-tour message and call-to-action on the left, with the photo on the right on larger screens.
- Added two small floating labels over the photo to preview the group setup and round-tracking journey.
- Added an accessible image description, high fetch priority for the above-the-fold image, asynchronous decoding and a styled fallback if the image cannot load.
- Added responsive hero image, overlay, floating-card and caption rules to `static/css/landing-tour.css`.
- Confirmed that `templates/public_base.html` loads this dedicated stylesheet after the shared application and responsive stylesheets. The landing-page CSS is therefore included on the public homepage without adding page-specific rules to the global application stylesheet.
- Kept the image asset unchanged; it was already referenced by the pre-phase homepage at the baseline commit.

### Follow-up commits

- `4f7a62a` — feat(landing): restore community hero image in guided tour
- `9158b5a` — style(landing): add responsive photographic hero layout

### Verification status

The source edits are committed and pushed. The image path was confirmed from the pre-phase homepage source, but the image has not yet been visually checked in a browser on this branch. Run Django checks and inspect the homepage at desktop, tablet and mobile sizes before treating the visual work as verified.


## Follow-up refinement — clearer first-step onboarding

- Replaced the plain "START HERE" notice with a two-path onboarding panel.
- Added a clear path for people starting a group, with a direct account-creation link.
- Added a separate path for people who have been invited, explaining that they should sign in or register with the invited email and then open their invitation.
- Preserved the key product message that group membership does not require being a group owner.
- Added responsive card styling, restrained hover feedback and reduced-motion handling in `static/css/landing-tour.css`.
- Verified that the account registration and login URL names exist in `accounts/urls.py`.

### Follow-up commits

- `7bdf555` — Improve landing page first-step onboarding layout
- `b65c966` — Style clear landing page onboarding paths

### Verification status

The template and stylesheet updates are committed and pushed to the active feature branch. Django checks, automated tests and visual browser QA have not yet been run for this refinement.


## Follow-up refinement — preserve group invitations through authentication

### Expected user journey

- A visitor opens a group invitation link and chooses to sign in or create an account.
- The invitation URL is carried as a safe `next` destination through the login or registration form.
- If the account is not email-verified, the verification email link carries the same destination.
- After email verification, the user is returned to the sign-in page with the invitation destination intact.
- After successful sign-in, the user is redirected to the original invitation page and can submit their membership request.

### Implementation

- Added same-site redirect validation using Django's `url_has_allowed_host_and_scheme`; external redirect targets are rejected.
- Preserved the destination in login and registration forms and between the login/register links.
- Added optional destination support to verification email generation and queued delivery.
- Kept email verification as a separate step; verifying an address does not silently authenticate the user or submit a membership request.
- Updated the invitation page's account-creation link to carry its own invitation URL.
- Added tests for successful return navigation, unverified login email delivery, verification return navigation and rejection of external destinations.

### Verification status

The implementation and regression tests are committed and pushed. The tests have not yet been executed locally or in CI for this branch. Manual browser/email verification is also outstanding.

### Invitation redirect test assertion correction
- The focused auth test and full suite exposed a test-only failure: Django's `assertRedirects` followed a placeholder invitation URL and expected HTTP 200, although the test's purpose is to verify the login redirect target.
- Updated the test to use `fetch_redirect_response=False`, retaining assertions for the redirect response and exact destination without requiring a real invitation record.
- Local verification pending after pulling this commit; this is not evidence that the tests pass.

## Full source-audit pass — 2026-12-05

- Confirmed latest previously tested baseline on the user's local checkout: 42 API tests and 621 full-suite tests passed; Django system check and migration drift check passed; git diff --check was clean. These results predate the new withdrawn-cycle visibility fix below.
- Reviewed current branch settings/root URLs, group/account/API route inventories, group and account view paths, API serializers/permissions, major model constraints, contribution/payout services, historical import services, reminder scheduling, email notification handling, dashboard actions and selected templates.
- Found and fixed a member-visibility inconsistency in cycle_overview: ordinary members must have an active cycle participation, not merely an approved group membership. Added a regression test for a withdrawn participant.
- Added source-review findings to FUNCTIONAL_UX_SECURITY_AUDIT.md: historical date validation inconsistency, dashboard/historical-import/workspace query hotspots, synchronous best-effort email delivery, production media storage requirements and missing repository CI workflow.
- The new code and regression test have not yet been run locally. Do not treat this work as accepted until focused and full-suite checks pass.
- Audit remains in progress. Remaining source areas include a complete route-by-route authorization matrix, all model/service invariants and constraints, the remaining templates/static JavaScript and accessibility/responsive checks, query-count measurements, deployment/security configuration, dependency review and end-to-end browser/staging verification.


## Reporting query-growth optimization — 2026-12-05

### Scope
- Targeted `groups/reports.py`, the report tests in `groups/tests.py`, and this worklog plus the security audit.
- All changes are confined to `feature/functional-audit-ui-ux-polish`. Do not switch to or modify `master` or `main`.

### Implementation
- Added a shared batched active-round data loader using `select_related`, filtered `Prefetch`, and grouped contribution aggregates. It supports both one-member and owner-wide report contexts.
- Batched owner open-round verified/pending contribution totals.
- Batched owner member verified/pending/rejected totals and confirmed historical contribution totals by membership.
- Batched payout-round existence lookup for the not-recorded payout count.
- Added `test_owner_report_query_count_does_not_grow_with_approved_members`, which compares query counts before and after adding three approved active members.

### Verification and next steps
- GitHub source updates are present on the authorized feature branch.
- Local execution has **not** yet been performed. No claim of passing tests or measured query reduction is made.
- Pull the latest feature branch, run the focused report tests first, inspect the query-count assertion and exact output totals, then run the full test suite and Django/migration/diff checks.
- If the query-count test fails, diagnose the SQL captured by `CaptureQueriesContext` before relaxing the threshold. Do not weaken the test merely to make it pass.
- Record actual baseline/expanded query counts and the focused/full-suite results here after local verification.
