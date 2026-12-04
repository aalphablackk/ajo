from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    AjoCycle,
    AjoRound,
    ContributionReminder,
    ContributionSubmission,
    CycleParticipant,
    GroupMembership,
    GroupNotification,
)
from .services import create_group_notification


def reminder_stage_for_round(*, frequency, scheduled_date, today):
    """
    Return the reminder stage due today, or None when no reminder is due.

    Daily cycles receive a single reminder on the scheduled date.
    Other frequencies receive reminders two days before, on, and
    three days after the scheduled date.
    """
    if not scheduled_date:
        return None

    if frequency == "daily":
        return (
            ContributionReminder.ReminderType.DUE
            if today == scheduled_date
            else None
        )

    if today == scheduled_date - timedelta(days=2):
        return ContributionReminder.ReminderType.UPCOMING

    if today == scheduled_date:
        return ContributionReminder.ReminderType.DUE

    if today == scheduled_date + timedelta(days=3):
        return ContributionReminder.ReminderType.OVERDUE

    return None


@transaction.atomic
def send_due_contribution_reminders(*, today=None):
    """
    Create in-app notifications and queue email for participants who
    still owe part of their round contribution.

    Pending submissions count toward the member's submitted amount so
    the member is not reminded while the owner is reviewing their proof.
    A unique reminder record makes repeated command runs idempotent.
    """
    today = today or timezone.localdate()
    rounds = (
        AjoRound.objects
        .select_related("cycle", "cycle__group")
        .filter(
            cycle__status=AjoCycle.Status.ACTIVE,
            status__in=[AjoRound.Status.UPCOMING, AjoRound.Status.ACTIVE],
            record_source=AjoRound.RecordSource.PLATFORM,
            contributions_open=True,
            scheduled_date__isnull=False,
        )
    )

    created_count = 0
    skipped_count = 0

    for ajo_round in rounds.iterator():
        stage = reminder_stage_for_round(
            frequency=ajo_round.cycle.frequency,
            scheduled_date=ajo_round.scheduled_date,
            today=today,
        )
        if stage is None:
            continue

        submitted_totals = {
            row["participant_id"]: row["total"] or 0
            for row in (
                ContributionSubmission.objects
                .filter(
                    ajo_round=ajo_round,
                    status__in=[
                        ContributionSubmission.Status.PENDING,
                        ContributionSubmission.Status.VERIFIED,
                    ],
                )
                .values("participant_id")
                .annotate(total=Sum("amount"))
            )
        }

        participants = (
            CycleParticipant.objects
            .filter(
                cycle=ajo_round.cycle,
                status=CycleParticipant.Status.ACTIVE,
                membership__status=GroupMembership.Status.APPROVED,
            )
            .select_related("membership__user")
        )

        for participant in participants:
            if submitted_totals.get(participant.pk, 0) >= ajo_round.cycle.contribution_amount:
                skipped_count += 1
                continue

            reminder, created = ContributionReminder.objects.get_or_create(
                ajo_round=ajo_round,
                participant=participant,
                reminder_type=stage,
            )
            if not created:
                skipped_count += 1
                continue

            if stage == ContributionReminder.ReminderType.UPCOMING:
                title = "Contribution deadline in two days"
                message = (
                    f"Your contribution of ₦{ajo_round.cycle.contribution_amount:,.2f} "
                    f"for {ajo_round.cycle.group.name} is due on "
                    f"{ajo_round.scheduled_date:%d %B %Y}. Please submit it before the deadline."
                )
            elif stage == ContributionReminder.ReminderType.DUE:
                title = "Contribution due today"
                message = (
                    f"Your contribution of ₦{ajo_round.cycle.contribution_amount:,.2f} "
                    f"for {ajo_round.cycle.group.name} is due today "
                    f"({ajo_round.scheduled_date:%d %B %Y})."
                )
            else:
                title = "Contribution is overdue"
                message = (
                    f"Your contribution of ₦{ajo_round.cycle.contribution_amount:,.2f} "
                    f"for {ajo_round.cycle.group.name} was due on "
                    f"{ajo_round.scheduled_date:%d %B %Y}. Please submit it or contact the group owner."
                )

            try:
                create_group_notification(
                    group=ajo_round.cycle.group,
                    recipient=participant.membership.user,
                    notification_type=GroupNotification.NotificationType.CONTRIBUTION_REMINDER,
                    title=title,
                    message=message,
                )
            except Exception:
                # Roll back the idempotency record if notification creation fails,
                # allowing the next scheduled run to retry this participant.
                raise

            created_count += 1

    return {
        "created": created_count,
        "skipped": skipped_count,
        "checked_on": today,
    }
