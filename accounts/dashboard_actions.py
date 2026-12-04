"""Read-only, role-aware dashboard action aggregation.

Actions are derived from current workflow records, never from notification
read state. The existing views and services remain responsible for authorization
and all state changes.
"""

from django.db.models import Count, Exists, OuterRef
from django.urls import reverse

from groups.models import (
    AjoCycle,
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
        .values("group_id", "group__name")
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
            "?tab=members"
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
            "?tab=contributions"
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
        )
        .annotate(action_count=Count("pk"))
        .order_by("ajo_round__cycle__group__name")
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
            "?tab=payouts"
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
            "?tab=payouts"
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

    return sorted(
        actions,
        key=lambda item: (
            item["priority"],
            item["group_name"].casefold(),
        ),
    )
