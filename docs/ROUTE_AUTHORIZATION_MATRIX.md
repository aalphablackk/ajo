# AjoCircle Route and Authorization Inventory

Review checkpoint: 2026-12-06  
Repository: `aalphablackk/ajo`  
Authorized branch: `feature/functional-audit-ui-ux-polish`

## Scope and evidence boundary

This document inventories the registered account, group and API routes and records the authorization boundaries visible in their current source. It is a source-level route inventory, not proof that every route has been exhaustively fuzzed or browser-tested. Existing focused tests and lifecycle tests provide separate automated evidence; manual/staging acceptance remains outstanding.

Source files reviewed:
- `config/urls.py`
- `accounts/urls.py`, `accounts/views.py`
- `groups/urls.py`, selected access-sensitive sections of `groups/views.py`
- `api/urls.py`, `api/views.py`, `api/permissions.py`
- `templates/groups/invitation_detail.html`

## Account routes

| Route family | Access boundary found in source | State-changing behaviour |
|---|---|---|
| Privacy and terms | Public | Read-only |
| Registration and login | Public; registration creates an unverified account; login refuses authentication until email is verified | Registration is POST-driven; login authenticates on valid POST |
| Email verification | Public token URL; token is checked against the user and verification state | GET verifies only with a valid, time-limited token |
| Verification resend | Authenticated user; only the current user's address is targeted; POST-only and rate-limited | POST |
| Password reset | Public generic response; rate-limited by remote IP; Django token workflow | POST for request/confirm forms |
| Password change | Authenticated | Django password-change POST |
| Dashboard/profile | Authenticated; current user context | Profile update is form POST |
| Owner access request | Authenticated; request is associated with current user | Form submission |
| Support landing/list | Anonymous visitors receive the public support landing; authenticated users see only tickets where they are the requester | Read-only |
| Support ticket create/detail/reply | Authenticated; detail and reply lookups are scoped to `requester=request.user`; internal staff replies are excluded from requester-visible messages | Reply is POST-only; closed tickets cannot be replied to |

## Group routes

The group URL configuration exposes group workspace, membership, cycle/rotation, contribution, payout, historical onboarding, report and notification workflows.

- All group routes except the public invitation-detail page are protected by `login_required` at the view boundary.
- The public invitation-detail view is read-only. It resolves the group using the invitation token and presents the group name, description, contribution amount/frequency, member limit, start date and owner name. It does not submit a join request. The join-request endpoint is authenticated and POST-only.
- Group workspace/report and management views scope records to the relevant approved membership or to `owner=request.user`, according to the operation.
- Owner-only operations include membership approval/rejection/removal/re-addition, group settings/lifecycle changes, cycle/rotation management, contribution review, payout recording/resolution and historical import management.
- Member operations include leaving a group, requesting membership, submitting their own contribution, confirming/disputing their own payout and accessing evidence only where the evidence view's owner/submitter/recipient authorization permits it.
- State-changing endpoints use `require_POST` where appropriate. Multi-action form views such as group/cycle creation, edit, contribution submission, activation and historical import perform writes only inside explicit POST branches.
- Notification read actions are authenticated and POST-only; notification listing/status are authenticated and scoped to the current user.

## API routes

All API views inherit `InternalAPIView`, which requires:
- authenticated user (`IsAuthenticated`);
- active account with verified email (`IsVerifiedActiveUser`).

With the configured session authentication, unsafe API requests are subject to DRF's CSRF enforcement.

| API resource | Access boundary found in source |
|---|---|
| Current user | Current authenticated user only |
| Groups | Owner or approved group member |
| Membership list | Owner sees group memberships; ordinary member sees only their own approved membership |
| Cycles and rounds | Owner can inspect group cycles; ordinary member is restricted to cycles where they are an active participant with approved membership |
| Contributions | Owner can inspect group submissions; ordinary member sees their own submissions and can submit only as their own active participant |
| Contribution review | Owner-only; target submission must belong to the group in the route |
| Payout list | Owner can inspect group payouts; ordinary member sees only payouts for their own participant turns |
| Payout creation | Owner-only |
| Payout recipient actions | Service-layer actor checks enforce recipient confirmation/dispute; owner-only resolution is additionally checked at the API view |

API writes delegate to the shared group services for contribution, review, payout and recipient transitions, keeping financial invariants centralized.

## Findings and residual verification

1. **No broad anonymous group-data endpoint was found in the reviewed route inventory.** The invitation token intentionally exposes selected group invitation details; confirm product owners accept the public visibility of the group owner's name and contribution terms.
2. **Support ticket privacy is requester-scoped in the inspected detail/reply lookups.** Staff/admin support workflows and administrative permissions are outside this route-level review and require separate admin review.
3. **The API has a consistent verified-active-user gate and group/cycle scoping in the inspected view classes.** Existing tests cover selected cross-role and wrong-actor cases; do not interpret this inventory as exhaustive adversarial testing of every object ID.
4. **Some multi-action HTML views are not decorated with `require_POST`, but source inspection shows writes occur only in explicit `request.method == "POST"` branches.** Keep this distinction in the acceptance matrix; GET must remain side-effect-free.
5. **Email verification is a token-bearing GET endpoint.** This is a common email-link pattern, but link scanners/prefetchers may visit URLs automatically. Consider a confirmation landing page with an explicit POST if automated link-scanning behaviour becomes a real-world issue; do not change the current flow without a product decision and regression coverage.

## Remaining acceptance

- Run targeted authorization tests for each sensitive route family, especially wrong-group IDs, removed/pending memberships, recipient-only payout actions and evidence downloads.
- Verify support requester isolation and staff/admin access separately.
- Browser-test invitation visibility, sign-up/login/verification return navigation, and owner/member/recipient actions.
- Complete keyboard, responsive and accessibility review.
- Staging-test SMTP, scheduler, private evidence persistence, backups/restore, monitoring and rollback.

This inventory narrows the remaining source-review work. It does not replace the outstanding automated, browser or staging acceptance gates.

## Focused authorization follow-up — 2026-12-06

A second source pass checked the state-changing HTML handlers that are intentionally not decorated globally with `require_POST`. The following form handlers perform writes only inside explicit `request.method == "POST"` branches: group creation/editing, next-cycle creation, rotation management, existing-Ajo participant setup, historical-import setup/recording, participant historical review/dispute resolution, and cycle activation. Their GET paths render forms or redirect without performing the corresponding write.

The dedicated state-changing endpoints inspected in this pass have explicit POST protection, including membership approval/rejection/removal/re-addition, invitation and group status changes, contribution review, payout recording/confirmation/dispute/resolution, notification read actions, and round ending. The approval endpoint was specifically rechecked after an initial incomplete source excerpt; it already has `@require_POST`.

Existing automated coverage in `groups/tests.py` and `api/tests.py` includes:
- owner/member/outsider boundaries for group, cycle, contribution and payout data;
- wrong-group contribution review and non-recipient payout actions;
- evidence access for contribution submitter/group owner and payout recipient/group owner, with unrelated-user denial;
- GET rejection for contribution review, payout confirmation/dispute, and notification read-all;
- requester scoping for support ticket detail/replies, documented in the account route review.

Additional regression tests were added in this follow-up to assert that membership approve/reject and payout-dispute resolution reject GET requests with HTTP 405 and leave the underlying records unchanged. These new tests still require execution locally or in CI before they can be marked passed.

No new authorization defect was confirmed by this source pass. Remaining boundaries are still the manual browser checks, staff/admin support review, and staging checks listed above. This is targeted source review plus regression coverage, not a claim of exhaustive penetration testing.


## Authorization regression verification — 2026-12-06

The owner reports the following local command completed successfully after pulling the latest feature-branch updates:

```text
python manage.py test groups.tests.MembershipManagementTests.test_membership_decisions_require_post groups.tests.PayoutEndpointTests.test_resolution_endpoint_requires_post
Ran 2 tests in 1.396s
OK
System check identified no issues (0 silenced).
```

This verifies that membership approve/reject and payout-dispute resolution endpoints reject GET requests for the targeted cases. The working tree was reported clean and synchronized with `origin/feature/functional-audit-ui-ux-polish` immediately afterward. This is focused local evidence only; broader authorization, browser and staging acceptance remains open.
