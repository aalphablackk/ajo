"""Read-only, role-aware dashboard action aggregation.

Actions are derived from current workflow records, never from notification
read state. The existing views and services remain responsible for authorization
and all state changes.
"""

from datetime import timedelta

from django.db.models import Count, Exists, OuterRef, Sum
from django.utils import timezone
from django.urls import reverse

from groups.models import (
    AjoCycle,
    AjoRound,
    ContributionSubmission,
    CycleParticipant,
    GroupMembership,
    HistoricalImportBatch,
    HistoricalRecordReview,
    Payout,
)


def _append_group_actions(
    actions,
    queryset,
    *,
    group_id_field,
    group_name_field,
    key,
    label,
    description,
    url_builder,
    priority,
):
    for row in queryset:
        count = row["action_count"]
        if not count:
            continue
        actions.append({
            "key": key,
            "label": label,
            "description": description,
            "count": count,
            "group_id": row[group_id_field],
            "group_name": row[group_name_field],
            "url": url_builder(row),
            "priority": priority,
            "member_name": (
                row.get("user__full_name")
                or row.get("user__email")
                or row.get("participant__membership__user__full_name")
                or row.get("participant__membership__user__email")
                or row.get("ajo_round__participant__membership__user__full_name")
                or row.get("ajo_round__participant__membership__user__email")
                or row.get("batch__member_name")
                or ""
            ),
            "cycle_number": row.get("ajo_round__cycle__cycle_number") or row.get("batch__cycle__cycle_number"),
            "round_number": row.get("ajo_round__round_number"),
            "detail": row.get("detail", ""),
            "cta": row.get("cta", "Review"),
        })


def get_dashboard_actions(user):
    """Return actionable workflow summaries visible to an authenticated user."""
    if not user or not user.is_authenticated:
        return []

    actions = []

    owned_group_membership_requests = (
        GroupMembership.objects
        .filter(
            group__owner=user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        .values("group_id", "group__name", "pk", "user__full_name", "user__email")
        .annotate(action_count=Count("pk"))
        .order_by("group__name")
    )
    _append_group_actions(
        actions,
        owned_group_membership_requests,
        group_id_field="group_id",
        group_name_field="group__name",
        key="membership_requests",
        label="Membership requests",
        description="People are waiting for your approval to join.",
        url_builder=lambda row: (
            f"{reverse('groups:group_workspace', args=[row['group_id']])}"
            f"?tab=members#membership-request-{row['pk']}"
        ),
        priority=10,
    )

    pending_contributions = (
        ContributionSubmission.objects
        .filter(
            ajo_round__cycle__group__owner=user,
            status=ContributionSubmission.Status.PENDING,
        )
        .values(
            "ajo_round__cycle__group_id",
            "ajo_round__cycle__group__name",
            "pk",
            "participant__membership__user__full_name",
            "participant__membership__user__email",
            "ajo_round__cycle__cycle_number",
            "ajo_round__round_number",
        )
        .annotate(action_count=Count("pk"))
        .order_by("ajo_round__cycle__group__name")
    )
    _append_group_actions(
        actions,
        pending_contributions,
        group_id_field="ajo_round__cycle__group_id",
        group_name_field="ajo_round__cycle__group__name",
        key="contribution_reviews",
        label="Contributions awaiting verification",
        description="Review submitted payments before counting them as paid.",
        url_builder=lambda row: (
            f"{reverse('groups:group_workspace', args=[row['ajo_round__cycle__group_id']])}"
            f"?tab=contributions#contribution-submission-{row['pk']}"
        ),
        priority=20,
    )

    # A disputed attempt remains in payout history, but it is no longer
    # an outstanding owner action when a later attempt for the same round
    # has been confirmed by the recipient.
    later_confirmed_attempts = Payout.objects.filter(
        ajo_round_id=OuterRef("ajo_round_id"),
        status=Payout.Status.CONFIRMED,
        recorded_at__gt=OuterRef("recorded_at"),
    )
    disputed_payouts = (
        Payout.objects
        .filter(
            ajo_round__cycle__group__owner=user,
            status=Payout.Status.DISPUTED,
        )
        .annotate(
            has_later_confirmed_attempt=Exists(later_confirmed_attempts),
        )
        .filter(has_later_confirmed_attempt=False)
        .values(
            "ajo_round__cycle__group_id",
            "ajo_round__cycle__group__name",
            "pk",
            "ajo_round__participant__membership__user__full_name",
            "ajo_round__participant__membership__user__email",
            "ajo_round__cycle__cycle_number",
            "ajo_round__round_number",
        )
        .annotate(action_count=Count("pk"))
        .order_by("ajo_round__cycle__group__name", "pk")
    )
    _append_group_actions(
        actions,
        disputed_payouts,
        group_id_field="ajo_round__cycle__group_id",
        group_name_field="ajo_round__cycle__group__name",
        key="payout_disputes",
        label="Payout disputes",
        description="Resolve disputed transfers before recording a replacement.",
        url_builder=lambda row: (
            f"{reverse('groups:group_workspace', args=[row['ajo_round__cycle__group_id']])}"
            f"?tab=payouts#payout-attempt-{row['pk']}"
        ),
        priority=30,
    )

    recipient_payouts = (
        Payout.objects
        .filter(
            ajo_round__participant__membership__user=user,
            ajo_round__participant__membership__status=GroupMembership.Status.APPROVED,
            ajo_round__participant__status=CycleParticipant.Status.ACTIVE,
            status=Payout.Status.AWAITING_CONFIRMATION,
        )
        .values(
            "ajo_round__cycle__group_id",
            "ajo_round__cycle__group__name",
            "pk",
            "ajo_round__participant__membership__user__full_name",
            "ajo_round__participant__membership__user__email",
            "ajo_round__cycle__cycle_number",
            "ajo_round__round_number",
        )
        .annotate(action_count=Count("pk"))
        .order_by("ajo_round__cycle__group__name")
    )
    _append_group_actions(
        actions,
        recipient_payouts,
        group_id_field="ajo_round__cycle__group_id",
        group_name_field="ajo_round__cycle__group__name",
        key="payout_confirmations",
        label="Payouts awaiting your confirmation",
        description="Confirm receipt or report a problem with the transfer.",
        url_builder=lambda row: (
            f"{reverse('groups:group_workspace', args=[row['ajo_round__cycle__group_id']])}"
            f"?tab=payouts#payout-attempt-{row['pk']}"
        ),
        priority=40,
    )

    member_historical_reviews = (
        HistoricalRecordReview.objects
        .filter(
            participant__membership__user=user,
            participant__membership__status=GroupMembership.Status.APPROVED,
            participant__status=CycleParticipant.Status.ACTIVE,
            status=HistoricalRecordReview.Status.PENDING,
            batch__migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
            batch__status__in=[
                HistoricalImportBatch.Status.REVIEW,
                HistoricalImportBatch.Status.DISPUTED,
            ],
            batch__cycle__onboarding_type=AjoCycle.OnboardingType.EXISTING,
        )
        .values(
            "batch__cycle__group_id",
            "batch__cycle__group__name",
            "batch__cycle_id",
            "batch__cycle__cycle_number",
            "participant__membership__user__full_name",
            "participant__membership__user__email",
        )
        .annotate(action_count=Count("pk"))
        .order_by("batch__cycle__group__name", "batch__cycle__cycle_number")
    )
    _append_group_actions(
        actions,
        member_historical_reviews,
        group_id_field="batch__cycle__group_id",
        group_name_field="batch__cycle__group__name",
        key="historical_reviews",
        label="Historical records to review",
        description="Check the imported records for your existing Ajo arrangement.",
        url_builder=lambda row: reverse(
            "groups:review_historical_import",
            args=[
                row["batch__cycle__group_id"],
                row["batch__cycle_id"],
            ],
        ),
        priority=50,
    )

    editable_cycle_statuses = [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]
    owner_historical_disputes = (
        HistoricalRecordReview.objects
        .filter(
            batch__cycle__group__owner=user,
            batch__migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
            batch__status=HistoricalImportBatch.Status.DISPUTED,
            batch__cycle__onboarding_type=AjoCycle.OnboardingType.EXISTING,
            batch__cycle__status__in=editable_cycle_statuses,
            status=HistoricalRecordReview.Status.DISPUTED,
        )
        .values(
            "batch__cycle__group_id",
            "batch__cycle__group__name",
            "batch__cycle_id",
            "batch__cycle__cycle_number",
            "participant__membership__user__full_name",
            "participant__membership__user__email",
        )
        .annotate(action_count=Count("pk"))
        .order_by("batch__cycle__group__name", "batch__cycle__cycle_number")
    )
    _append_group_actions(
        actions,
        owner_historical_disputes,
        group_id_field="batch__cycle__group_id",
        group_name_field="batch__cycle__group__name",
        key="historical_disputes",
        label="Historical record disputes",
        description="Address member disputes and request another review.",
        url_builder=lambda row: reverse(
            "groups:resolve_historical_import_disputes",
            args=[
                row["batch__cycle__group_id"],
                row["batch__cycle_id"],
            ],
        ),
        priority=60,
    )

    # Overdue owner follow-ups use the same three-day overdue threshold as reminders.
    # Daily cycles intentionally have no overdue reminder stage. Select all overdue
    # rounds first, then batch participant and contribution data across those rounds.
    today = timezone.localdate()
    overdue_rounds = list(
        AjoRound.objects
        .select_related("cycle", "cycle__group")
        .filter(
            cycle__group__owner=user,
            cycle__status=AjoCycle.Status.ACTIVE,
            cycle__frequency__in=[
                AjoCycle.Frequency.WEEKLY,
                AjoCycle.Frequency.BIWEEKLY,
                AjoCycle.Frequency.MONTHLY,
            ],
            status__in=[AjoRound.Status.UPCOMING, AjoRound.Status.ACTIVE],
            record_source=AjoRound.RecordSource.PLATFORM,
            contributions_open=True,
            scheduled_date__lte=today - timedelta(days=3),
        )
    )

    overdue_cycle_ids = {ajo_round.cycle_id for ajo_round in overdue_rounds}
    participants_by_cycle = {}
    submitted_totals_by_round = {}

    if overdue_cycle_ids:
        overdue_participants = (
            CycleParticipant.objects
            .filter(
                cycle_id__in=overdue_cycle_ids,
                status=CycleParticipant.Status.ACTIVE,
                membership__status=GroupMembership.Status.APPROVED,
            )
            .select_related("membership__user")
        )
        for participant in overdue_participants:
            participants_by_cycle.setdefault(participant.cycle_id, []).append(
                participant
            )

        submitted_totals = (
            ContributionSubmission.objects
            .filter(
                ajo_round_id__in=[item.pk for item in overdue_rounds],
                status__in=[
                    ContributionSubmission.Status.PENDING,
                    ContributionSubmission.Status.VERIFIED,
                ],
            )
            .values("ajo_round_id", "participant_id")
            .annotate(total=Sum("amount"))
        )
        for row in submitted_totals:
            submitted_totals_by_round.setdefault(
                row["ajo_round_id"], {}
            )[row["participant_id"]] = row["total"] or 0

    for ajo_round in overdue_rounds:
        round_totals = submitted_totals_by_round.get(ajo_round.pk, {})
        for participant in participants_by_cycle.get(ajo_round.cycle_id, []):
            outstanding = max(
                ajo_round.cycle.contribution_amount
                - round_totals.get(participant.pk, 0),
                0,
            )
            if outstanding <= 0:
                continue
            member_name = (
                participant.membership.user.full_name
                or participant.membership.user.email
            )
            actions.append({
                "key": "overdue_contributions",
                "label": "Overdue contributions",
                "description": (
                    f"{member_name} still owes ₦{outstanding:,.2f} for "
                    f"Cycle {ajo_round.cycle.cycle_number}, "
                    f"Round {ajo_round.round_number}."
                ),
                "count": 1,
                "group_id": ajo_round.cycle.group_id,
                "group_name": ajo_round.cycle.group.name,
                "member_name": member_name,
                "cycle_number": ajo_round.cycle.cycle_number,
                "round_number": ajo_round.round_number,
                "detail": f"Outstanding: ₦{outstanding:,.2f}",
                "cta": "Follow up",
                "url": (
                    f"{reverse('groups:group_workspace', args=[ajo_round.cycle.group_id])}"
                    "?tab=contributions#contribution-management"
                ),
                "priority": 25,
            })

    # Preview the existing advance_round() preconditions without changing state.
    # Fetch all active cycles and their relevant platform rounds in two bounded
    # queries rather than querying current/next rounds separately for each cycle.
    active_cycles = list(
        AjoCycle.objects
        .filter(group__owner=user, status=AjoCycle.Status.ACTIVE)
        .select_related("group")
    )
    rounds_by_cycle = {}
    if active_cycles:
        cycle_rounds = (
            AjoRound.objects
            .filter(
                cycle_id__in=[cycle.pk for cycle in active_cycles],
                status__in=[AjoRound.Status.ACTIVE, AjoRound.Status.UPCOMING],
                record_source=AjoRound.RecordSource.PLATFORM,
            )
            .select_related("participant__membership__user")
            .order_by("cycle_id", "round_number")
        )
        for ajo_round in cycle_rounds:
            rounds_by_cycle.setdefault(ajo_round.cycle_id, []).append(
                ajo_round
            )

    for cycle in active_cycles:
        cycle_rounds = rounds_by_cycle.get(cycle.pk, [])
        current_round = next(
            (
                item for item in cycle_rounds
                if item.status == AjoRound.Status.ACTIVE
            ),
            None,
        )
        if not current_round:
            continue
        next_round = next(
            (
                item for item in cycle_rounds
                if item.status == AjoRound.Status.UPCOMING
                and item.round_number > current_round.round_number
            ),
            None,
        )
        if next_round and next_round.scheduled_date and next_round.scheduled_date > today:
            continue
        recipient = (
            current_round.participant.membership.user.full_name
            or current_round.participant.membership.user.email
        )
        actions.append({
            "key": "round_progression",
            "label": "Round ready to advance",
            "description": (
                f"Cycle {cycle.cycle_number}, Round {current_round.round_number} "
                f"for {recipient} is eligible for progression."
            ),
            "count": 1,
            "group_id": cycle.group_id,
            "group_name": cycle.group.name,
            "member_name": recipient,
            "cycle_number": cycle.cycle_number,
            "round_number": current_round.round_number,
            "detail": (
                f"Next: Round {next_round.round_number}"
                if next_round else "Final scheduled round"
            ),
            "cta": "View cycle",
            "url": (
                f"{reverse('groups:group_workspace', args=[cycle.group_id])}"
                f"?tab=cycles#cycle-{cycle.pk}"
            ),
            "priority": 70,
        })

    return sorted(
        actions,
        key=lambda item: (
            item["priority"],
            item["group_name"].casefold(),
        ),
    )
