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


### Follow-up fix — superseded payout disputes

- A payout attempt with status `DISPUTED` remains in the payout history for audit purposes.
- The Action Centre now suppresses that dispute when a later payout attempt for the same Ajo round has status `CONFIRMED`.
- The check is scoped to the same round and compares attempt creation timestamps, so an older confirmed payout does not hide a newer dispute.
- No payout records are deleted or rewritten. No payout service, settlement rule, route, model or migration is changed.
- Added a regression test proving that a later confirmed replacement removes the dashboard action while the original disputed attempt remains stored as disputed.
- Local verification is pending; do not treat this change as tested until the user runs the commands below.


## Code review — 4 December 2026

This review is based on the current feature-branch source. It is a source-level review, not a substitute for local test execution or browser QA.

### Findings confirmed in source

- The six existing action categories are read-only summaries and use current workflow statuses.
- Owner-only membership, contribution, payout-dispute and historical-dispute summaries are scoped through the group owner relationship.
- Payout confirmation is scoped to the active, approved participant's own membership.
- Historical review is scoped to the assigned active participant and detailed existing-Ajo imports.
- The payout-dispute correction keeps the original disputed payout intact and suppresses it when a later confirmed attempt exists for the same round.
- The existing payout service treats a disputed latest attempt as requiring explicit resolution to failed/reversed before a replacement can be recorded. The observed historical sequence (disputed attempt followed by confirmed attempt) is therefore not a normal sequence produced by the current `record_payout()` service. The dashboard query is defensive for existing/imported/legacy data; this inconsistency should be investigated separately if it recurs.
- Existing round advancement is owner-only, requires an active cycle and active platform-managed round, and observes the next round's scheduled date when a next round exists. It intentionally permits advancement while contributions remain outstanding and leaves outstanding contributions open for follow-up.

### Remaining gaps against the proposed phase scope

1. Action links still lead to broad workspace tabs for membership, contributions and payouts; they do not identify the exact pending record.
2. Action cards show group name and aggregate count, but not the affected member, round or record-level context.
3. Overdue contribution actions are not implemented. The current action aggregation has no overdue contribution category.
4. Round progression actions are not implemented. The current action aggregation has no eligible-to-advance cycle category.
5. The existing dashboard action tests verify aggregation, visibility and rendering, but do not verify browser-level completion of every linked workflow.
6. Responsive layout and real-user workflow feedback remain pending.

### Review disposition

- No source-level issue was found that warrants changing the existing contribution, payout, membership, historical-import or round-advancement services as part of this read-only dashboard layer.
- The current implementation is a safe foundation, but it does **not** satisfy all six agreed completion criteria.
- Do not describe the phase as fully complete or merge it as the complete Action Centre scope until the navigation/context gaps and the agreed overdue/round-progression scope are either implemented or explicitly deferred by product decision.
- User-reported local test results must be recorded with their exact command output. The earlier 559-test result predates the payout-dispute follow-up; the current branch's latest full-suite result has not been independently observed in this review.
- No PR merge was performed.


## Follow-up implementation — overdue, progression and navigation

### Implemented on the feature branch

- Added owner overdue-contribution follow-ups for active cycles and platform-managed upcoming/active rounds.
- The overdue threshold is derived from the existing `reminder_stage_for_round()` rule: non-daily cycles become overdue three days after the scheduled date. Daily cycles intentionally do not generate an overdue action because the existing reminder workflow has no daily overdue stage.
- Outstanding amounts subtract both pending and verified submissions, matching the reminder workflow's rule that a member with submitted proof should not be reminded as though they have not paid. Fully covered participants are excluded.
- Added read-only round-progression prompts for active cycles with an active platform-managed round. Eligibility mirrors the existing `advance_round()` preconditions: an active cycle and active platform round are required; if a next upcoming platform round exists, its scheduled date must have arrived. When there is no next round, the existing service permits final-cycle completion.
- The dashboard does not advance rounds, send reminders, mutate contribution records or change any workflow status. Existing service and view checks remain authoritative when the owner takes action.
- Added record anchors to pending membership requests, pending contribution submissions and payout attempts. Cycle cards have stable cycle anchors for round progression; overdue follow-ups open the contribution workspace.
- Action cards now show the affected member, group, cycle/round context where available, relevant amount/context and a more descriptive CTA.
- Historical review actions now include the assigned member's name.
- No model changes or migrations were introduced.

### Regression coverage added

- Overdue contribution appears after the existing three-day threshold and reports the remaining amount after pending/verified submissions.
- Fully submitted contributions do not create false overdue actions.
- Daily-frequency cycles do not create overdue actions under the current reminder policy.
- Round progression is hidden before the next round's scheduled date and appears once the date arrives.
- Final scheduled rounds can surface the existing cycle-completion action.
- Existing action navigation assertions now check stable record anchors and member context.

### Verification status

The implementation is committed to this feature branch, but it has not yet been executed in the user's local environment. Run the focused Action Centre suite, full Django test suite, system checks, migration check and diff check before considering the phase ready for merge. Browser testing remains a user-side verification step.


### Current handoff status — implementation complete, verification pending

The four agreed implementation items have now been added to the branch:

1. Overdue contribution actions using the existing reminder overdue threshold and pending-plus-verified contribution accounting.
2. Round progression prompts mirroring the existing advance-round eligibility gates without performing the transition.
3. Record/cycle anchors and action-card context for affected member, group, cycle/round, amount and next operation.
4. Regression tests for overdue balances, daily-frequency policy, round schedule gating, final-round completion eligibility, owner-only visibility and action context/navigation.

The earlier "Remaining gaps" list above describes the state at the time of that review and is superseded by this implementation section.

**Not yet verified:** no local test execution has been performed after these changes. The feature branch must be pulled and tested by the project owner before PR creation or merge. No merge has been performed.
