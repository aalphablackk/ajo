# AjoCircle — Action Centre Work Log

**Branch:** `feature/owner-dashboard-actionable-workflow`  
**Base:** `master` at `757ac959b3a12a596e89072f11be12d16e61d07a`  
**Purpose:** Add role-aware, record-driven actions to the existing dashboard without changing contribution, payout, membership, historical-import or round-progression workflows.

## Safety rules

- Dashboard actions are read-only summaries. They must not mutate workflow records.
- Action visibility is derived from authoritative model state, not unread notification state.
- Every action must link to an existing authorized workflow.
- Existing permission checks and service-layer validation remain the authority.
- No new payment automation, contribution confirmation, payout settlement or round progression is introduced.
- Existing dashboard metrics, owner-access flow, group cards and group workspace remain in place.
- Regression tests must cover action visibility, role isolation, resolution and read-notification independence.

## Initial action scope

| Action | Responsible role | Source of truth | Existing destination |
|---|---|---|---|
| Membership requests awaiting review | Group owner | Pending member GroupMembership | Group workspace — Members tab |
| Contributions awaiting verification | Group owner | Pending ContributionSubmission | Group workspace — Contributions tab |
| Payout disputes awaiting resolution | Group owner | Disputed Payout | Group workspace — Payouts tab |
| Payouts awaiting receipt confirmation | Designated recipient | Awaiting-confirmation Payout | Group workspace — Payouts tab |
| Historical records awaiting member review | Assigned participant | Pending HistoricalRecordReview in an open review batch | Existing historical review view |
| Historical disputes awaiting owner resolution | Group owner | Disputed HistoricalRecordReview in a disputed batch and editable cycle | Existing historical dispute-resolution view |

## Deliberately deferred

- Overdue contribution tasks: must reuse the exact scheduled-date, contribution-window and outstanding-balance rules used by the reminder/funding workflows. Do not invent a second definition.
- Round-progression prompts: must be based on the existing advance-round service preconditions and scheduled-date gate.
- Incomplete cycle setup prompts: require explicit product rules for which draft/setup states should be treated as owner tasks.
- New workflow routes, services, state transitions, notifications or migrations.

## Verification baseline — 4 December 2026

Developer-reported local checks on the branch before changes:

- `python manage.py check`: passed, no issues.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `python manage.py test`: 551 tests passed in 153.707 seconds.
- `git status`: clean.
- HEAD: `757ac95`.

These are local results, not GitHub Actions/CI results.

## Implementation and verification log

Implementation details, commits, focused test results, full-suite results and any deferred findings will be appended here as the work progresses.

### Implementation delivered to the branch — verification pending

- Added `accounts/dashboard_actions.py` as a read-only dashboard aggregation layer.
- Added role-scoped summaries for pending membership requests, pending contribution submissions, disputed payouts, recipient payout confirmations, pending historical reviews and owner historical-dispute resolution.
- Aggregation is based on current database statuses. Notification read/unread state does not determine whether a task remains visible.
- Added the Action Centre section to the existing dashboard. Existing dashboard metrics, owner-access application flow, owned-group cards, member-group cards and group workspace routes remain in place.
- The existing pending-membership summary now links to the detailed Action Centre.
- Added focused tests for action counts, role visibility, existing destination URLs, resolved-action removal, read-notification independence and dashboard rendering.
- No model changes, migrations, payment rules, workflow services, state transitions or new routes were introduced.
- Overdue contribution, round progression and incomplete setup prompts remain deliberately deferred pending exact business-rule alignment.

**Source changes are committed on this feature branch.** Local focused tests, full suite, Django checks, migration check and browser verification are still required. No merge has been performed.

### Source commit sequence

- `3780b25` — document Action Centre scope and safety rules.
- `c505f7f` — add role-aware, read-only action aggregation.
- `1538216` — add initial action aggregation regression tests.
- `e725037` — expose action summaries in the dashboard view.
- `89a869a` — render the Action Centre in the dashboard.
- `b2ff4f2` — use model status choices in participant filters.
- `13adeb3` — strengthen owner-only action visibility tests.
- `276c8eb` — record implementation status in this work log.
