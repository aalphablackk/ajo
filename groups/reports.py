from decimal import Decimal

from django.db.models import Count, Prefetch, Q, Sum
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


def _active_round_data(*, group, membership=None):
    """Build active contribution rows with bounded queries for one or many members."""
    open_rounds = AjoRound.objects.filter(
        status__in=[
            AjoRound.Status.ACTIVE,
            AjoRound.Status.COMPLETED,
        ],
        record_source=AjoRound.RecordSource.PLATFORM,
        contributions_open=True,
    ).order_by("round_number")

    participants = CycleParticipant.objects.filter(
        cycle__group=group,
        cycle__status__in=[
            AjoCycle.Status.ACTIVE,
            AjoCycle.Status.PAUSED,
            AjoCycle.Status.COMPLETED,
        ],
        status=CycleParticipant.Status.ACTIVE,
    ).select_related(
        "cycle",
        "membership__user",
    ).prefetch_related(
        Prefetch("cycle__rounds", queryset=open_rounds, to_attr="_report_open_rounds")
    )

    if membership is not None:
        participants = participants.filter(membership=membership)

    participants = list(participants)
    result = {}
    participant_ids = [participant.id for participant in participants]
    round_ids = {
        ajo_round.id
        for participant in participants
        for ajo_round in participant.cycle._report_open_rounds
    }

    submission_totals = {}
    if participant_ids and round_ids:
        aggregates = (
            ContributionSubmission.objects
            .filter(
                participant_id__in=participant_ids,
                ajo_round_id__in=round_ids,
            )
            .values("participant_id", "ajo_round_id")
            .annotate(
                verified=Sum(
                    "amount",
                    filter=Q(status=ContributionSubmission.Status.VERIFIED),
                ),
                pending=Sum(
                    "amount",
                    filter=Q(status=ContributionSubmission.Status.PENDING),
                ),
            )
        )
        submission_totals = {
            (row["participant_id"], row["ajo_round_id"]): row
            for row in aggregates
        }

    for participant in participants:
        member_rows = result.setdefault(
            participant.membership_id,
            {"rows": [], "outstanding": ZERO},
        )
        for ajo_round in participant.cycle._report_open_rounds:
            totals = submission_totals.get(
                (participant.id, ajo_round.id),
                {},
            )
            verified = totals.get("verified") or ZERO
            pending = totals.get("pending") or ZERO
            outstanding = max(
                participant.cycle.contribution_amount - verified - pending,
                ZERO,
            )
            member_rows["outstanding"] += outstanding
            member_rows["rows"].append({
                "cycle": participant.cycle,
                "round": ajo_round,
                "position": participant.payout_position,
                "verified": verified,
                "pending": pending,
                "outstanding": outstanding,
            })

    return result


def _member_active_rounds(*, group, membership):
    member_data = _active_round_data(group=group, membership=membership)
    data = member_data.get(membership.id, {"rows": [], "outstanding": ZERO})
    return data["rows"], data["outstanding"]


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

        round_submission_totals = {
            row["ajo_round_id"]: row
            for row in (
                ContributionSubmission.objects
                .filter(ajo_round__in=active_rounds)
                .values("ajo_round_id")
                .annotate(
                    verified=Sum(
                        "amount",
                        filter=Q(status=ContributionSubmission.Status.VERIFIED),
                    ),
                    pending=Sum(
                        "amount",
                        filter=Q(status=ContributionSubmission.Status.PENDING),
                    ),
                )
            )
        }

        for active_round in active_rounds:
            round_totals = round_submission_totals.get(active_round.id, {})
            verified = round_totals.get("verified") or ZERO
            pending = round_totals.get("pending") or ZERO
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
        member_submission_totals = {
            row["participant__membership_id"]: row
            for row in (
                submissions
                .values("participant__membership_id")
                .annotate(
                    verified=Sum(
                        "amount",
                        filter=Q(status=ContributionSubmission.Status.VERIFIED),
                    ),
                    pending=Sum(
                        "amount",
                        filter=Q(status=ContributionSubmission.Status.PENDING),
                    ),
                    rejected=Sum(
                        "amount",
                        filter=Q(status=ContributionSubmission.Status.REJECTED),
                    ),
                )
            )
        }
        member_history_totals = {
            row["participant__membership_id"]: row["total"] or ZERO
            for row in (
                historical_contributions
                .values("participant__membership_id")
                .annotate(total=Sum("amount"))
            )
        }
        active_member_data = _active_round_data(group=group)

        member_rows = []
        for member_membership in approved_members:
            submission_totals = member_submission_totals.get(
                member_membership.id,
                {},
            )
            active_data = active_member_data.get(
                member_membership.id,
                {"rows": [], "outstanding": ZERO},
            )
            member_rows.append({
                "membership": member_membership,
                "verified": (
                    submission_totals.get("verified") or ZERO
                ) + member_history_totals.get(member_membership.id, ZERO),
                "pending": submission_totals.get("pending") or ZERO,
                "rejected": submission_totals.get("rejected") or ZERO,
                "outstanding": active_data["outstanding"],
                "active_rounds": active_data["rows"],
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
        payout_round_ids = set(
            Payout.objects
            .filter(ajo_round_id__in=[row["round"].id for row in open_round_rows])
            .values_list("ajo_round_id", flat=True)
        )
        payouts_not_recorded_count = sum(
            1 for row in open_round_rows
            if row["verified"] >= row["expected"]
            and row["round"].id not in payout_round_ids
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
