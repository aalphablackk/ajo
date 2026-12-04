from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import (
    AjoCycle,
    AjoGroup,
    AjoRound,
    ContributionSubmission,
    CycleParticipant,
    GroupMembership,
    HistoricalContribution,
    HistoricalPayout,
    HistoricalRecordReview,
    Payout,
)


ZERO = Decimal("0.00")


def _total(queryset):
    return queryset.aggregate(total=Sum("amount"))["total"] or ZERO


def _member_active_rounds(*, group, membership):
    participants = (
        CycleParticipant.objects
        .filter(
            membership=membership,
            cycle__group=group,
            cycle__status__in=[
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
            ],
            status=CycleParticipant.Status.ACTIVE,
        )
        .select_related("cycle", "membership__user")
    )
    rows = []
    outstanding_total = ZERO

    for participant in participants:
        open_rounds = (
            AjoRound.objects
            .filter(
                cycle=participant.cycle,
                status__in=[
                    AjoRound.Status.ACTIVE,
                    AjoRound.Status.COMPLETED,
                ],
                record_source=AjoRound.RecordSource.PLATFORM,
                contributions_open=True,
            )
            .order_by("round_number")
        )

        for open_round in open_rounds:
            submissions = ContributionSubmission.objects.filter(
                ajo_round=open_round,
                participant=participant,
            )
            verified = _total(
                submissions.filter(status=ContributionSubmission.Status.VERIFIED)
            )
            pending = _total(
                submissions.filter(status=ContributionSubmission.Status.PENDING)
            )
            outstanding = max(
                participant.cycle.contribution_amount - verified - pending,
                ZERO,
            )
            outstanding_total += outstanding
            rows.append({
                "cycle": participant.cycle,
                "round": open_round,
                "position": participant.payout_position,
                "verified": verified,
                "pending": pending,
                "outstanding": outstanding,
            })

    return rows, outstanding_total


def build_group_report(*, group, membership):
    is_owner = membership.role == GroupMembership.Role.OWNER

    if is_owner:
        submissions = ContributionSubmission.objects.filter(
            ajo_round__cycle__group=group,
        )
        payouts = Payout.objects.filter(
            ajo_round__cycle__group=group,
        )
    else:
        submissions = ContributionSubmission.objects.filter(
            ajo_round__cycle__group=group,
            participant__membership=membership,
        )
        payouts = Payout.objects.filter(
            ajo_round__cycle__group=group,
            ajo_round__participant__membership=membership,
        )

    submissions = submissions.select_related(
        "ajo_round__cycle",
        "participant__membership__user",
    ).order_by("-submitted_at")
    payouts = payouts.select_related(
        "ajo_round__cycle",
        "ajo_round__participant__membership__user",
    ).order_by("-recorded_at")

    confirmed_participant_ids = HistoricalRecordReview.objects.filter(
        batch__cycle__group=group,
        status=HistoricalRecordReview.Status.CONFIRMED,
    ).values_list("participant_id", flat=True)

    if not is_owner:
        confirmed_participant_ids = confirmed_participant_ids.filter(
            participant__membership=membership,
        )

    historical_contributions = HistoricalContribution.objects.filter(
        batch__cycle__group=group,
        participant_id__in=confirmed_participant_ids,
    ).select_related(
        "participant__membership__user",
        "ajo_round__cycle",
    ).order_by("-contribution_date")

    historical_payouts = HistoricalPayout.objects.filter(
        batch__cycle__group=group,
        ajo_round__participant_id__in=confirmed_participant_ids,
    ).select_related(
        "ajo_round__cycle",
        "ajo_round__participant__membership__user",
    ).order_by("-payout_date")

    verified_contribution_total = (
        _total(submissions.filter(status=ContributionSubmission.Status.VERIFIED))
        + _total(historical_contributions)
    )
    pending_contribution_total = _total(
        submissions.filter(status=ContributionSubmission.Status.PENDING)
    )
    rejected_contribution_total = _total(
        submissions.filter(status=ContributionSubmission.Status.REJECTED)
    )
    payouts_received_total = (
        _total(payouts.filter(status=Payout.Status.CONFIRMED))
        + _total(historical_payouts)
    )

    open_round_rows = []
    expected_open_contribution_total = ZERO
    outstanding_contribution_total = ZERO

    if is_owner:
        active_rounds = (
            AjoRound.objects
            .filter(
                cycle__group=group,
                cycle__status__in=[
                    AjoCycle.Status.ACTIVE,
                    AjoCycle.Status.PAUSED,
                    AjoCycle.Status.COMPLETED,
                ],
                status__in=[
                    AjoRound.Status.ACTIVE,
                    AjoRound.Status.COMPLETED,
                ],
                record_source=AjoRound.RecordSource.PLATFORM,
                contributions_open=True,
            )
            .select_related("cycle")
            .annotate(
                active_participant_count=Count(
                    "cycle__participants",
                    filter=Q(cycle__participants__status=CycleParticipant.Status.ACTIVE),
                    distinct=True,
                )
            )
        )

        for active_round in active_rounds:
            round_submissions = ContributionSubmission.objects.filter(
                ajo_round=active_round,
            )
            verified = _total(
                round_submissions.filter(status=ContributionSubmission.Status.VERIFIED)
            )
            pending = _total(
                round_submissions.filter(status=ContributionSubmission.Status.PENDING)
            )
            expected = (
                active_round.cycle.contribution_amount
                * active_round.active_participant_count
            )
            outstanding = max(expected - verified - pending, ZERO)
            expected_open_contribution_total += expected
            outstanding_contribution_total += outstanding
            open_round_rows.append({
                "cycle": active_round.cycle,
                "round": active_round,
                "participants": active_round.active_participant_count,
                "expected": expected,
                "verified": verified,
                "pending": pending,
                "outstanding": outstanding,
            })

        approved_members = (
            GroupMembership.objects
            .filter(
                group=group,
                status=GroupMembership.Status.APPROVED,
            )
            .select_related("user")
            .order_by("user__full_name")
        )
        member_rows = []
        for member_membership in approved_members:
            member_submissions = submissions.filter(
                participant__membership=member_membership,
            )
            member_history = historical_contributions.filter(
                participant__membership=member_membership,
            )
            member_active_rows, member_outstanding = _member_active_rounds(
                group=group,
                membership=member_membership,
            )
            member_rows.append({
                "membership": member_membership,
                "verified": (
                    _total(member_submissions.filter(status=ContributionSubmission.Status.VERIFIED))
                    + _total(member_history)
                ),
                "pending": _total(
                    member_submissions.filter(status=ContributionSubmission.Status.PENDING)
                ),
                "rejected": _total(
                    member_submissions.filter(status=ContributionSubmission.Status.REJECTED)
                ),
                "outstanding": member_outstanding,
                "active_rounds": member_active_rows,
            })

        cycles = (
            AjoCycle.objects
            .filter(group=group)
            .annotate(
                round_count=Count("rounds", distinct=True),
                completed_round_count=Count(
                    "rounds",
                    filter=Q(rounds__status=AjoRound.Status.COMPLETED),
                    distinct=True,
                ),
            )
            .order_by("-cycle_number")
        )
        payouts_awaiting_confirmation_count = payouts.filter(
            status=Payout.Status.AWAITING_CONFIRMATION
        ).count()
        payouts_disputed_count = payouts.filter(
            status=Payout.Status.DISPUTED
        ).count()
        payouts_failed_count = payouts.filter(
            status=Payout.Status.FAILED
        ).count()
        payouts_reversed_count = payouts.filter(
            status=Payout.Status.REVERSED
        ).count()
        payouts_not_recorded_count = sum(
            1 for row in open_round_rows
            if row["verified"] >= row["expected"]
            and not Payout.objects.filter(ajo_round=row["round"]).exists()
        )
    else:
        open_round_rows, outstanding_contribution_total = _member_active_rounds(
            group=group,
            membership=membership,
        )
        expected_open_contribution_total = sum(
            (row["cycle"].contribution_amount for row in open_round_rows),
            ZERO,
        )
        member_rows = []
        cycles = []
        payouts_awaiting_confirmation_count = payouts.filter(
            status=Payout.Status.AWAITING_CONFIRMATION
        ).count()
        payouts_disputed_count = payouts.filter(
            status=Payout.Status.DISPUTED
        ).count()
        payouts_failed_count = payouts.filter(
            status=Payout.Status.FAILED
        ).count()
        payouts_reversed_count = payouts.filter(
            status=Payout.Status.REVERSED
        ).count()
        payouts_not_recorded_count = 0

    transactions = []
    for submission in submissions[:100]:
        transactions.append({
            "date": submission.submitted_at.date(),
            "type": "Contribution",
            "description": (
                submission.participant.membership.user.full_name
                if is_owner
                else "Your contribution"
            ),
            "amount": submission.amount,
            "status": submission.get_status_display(),
            "reference": submission.payment_reference,
        })

    for payout in payouts[:100]:
        transactions.append({
            "date": payout.recorded_at.date(),
            "type": "Payout",
            "description": (
                payout.ajo_round.participant.membership.user.full_name
                if is_owner
                else "Your payout"
            ),
            "amount": payout.amount,
            "status": payout.get_status_display(),
            "reference": payout.transfer_reference,
        })

    for contribution in historical_contributions[:100]:
        transactions.append({
            "date": contribution.contribution_date,
            "type": "Imported contribution",
            "description": (
                contribution.participant.membership.user.full_name
                if is_owner
                else "Your imported contribution"
            ),
            "amount": contribution.amount,
            "status": "Confirmed historical record",
            "reference": contribution.reference or "Imported record",
        })

    for payout in historical_payouts[:100]:
        transactions.append({
            "date": payout.payout_date,
            "type": "Imported payout",
            "description": (
                payout.ajo_round.participant.membership.user.full_name
                if is_owner
                else "Your imported payout"
            ),
            "amount": payout.amount,
            "status": "Confirmed historical record",
            "reference": payout.reference or "Imported record",
        })

    transactions.sort(key=lambda item: item["date"], reverse=True)

    return {
        "group": group,
        "membership": membership,
        "report_role": "owner" if is_owner else "member",
        "generated_at": timezone.now(),
        "verified_contribution_total": verified_contribution_total,
        "pending_contribution_total": pending_contribution_total,
        "rejected_contribution_total": rejected_contribution_total,
        "outstanding_contribution_total": outstanding_contribution_total,
        "expected_open_contribution_total": expected_open_contribution_total,
        "payouts_received_total": payouts_received_total,
        "payouts_awaiting_confirmation_count": payouts_awaiting_confirmation_count,
        "payouts_disputed_count": payouts_disputed_count,
        "payouts_failed_count": payouts_failed_count,
        "payouts_reversed_count": payouts_reversed_count,
        "payouts_not_recorded_count": payouts_not_recorded_count,
        "open_round_rows": open_round_rows,
        "member_rows": member_rows,
        "cycles": cycles,
        "transactions": transactions[:20],
    }
