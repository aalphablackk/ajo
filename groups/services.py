from django.core.exceptions import ValidationError
from django.db import transaction
from .notification_email import queue_notification_email

from .models import (
    AjoGroup,
    AjoCycle,
    AjoRound,
    CycleParticipant,
    GroupMembership,
    HistoricalContribution,
    HistoricalPayout,
    HistoricalImportBatch,
    GroupPaymentDetails,
    GroupPaymentDetailsHistory,
    GroupNotification,
    ContributionSubmission,
    ContributionReviewEvent,
    ContributionSubmission,
    ContributionReviewEvent,
    Payout,
    PayoutReviewEvent,
    HistoricalRecordReview,
    HistoricalRecordReviewEvent,
)
from datetime import date, datetime

from django.utils import timezone

from .scheduling import calculate_payout_dates
from decimal import Decimal
from django.db.models import Count, Sum

@transaction.atomic
def create_historical_import_batch(
    *,
    cycle_id,
    actor,
    total_completed_rounds,
    notes="",
    migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
):
    """
    Create a historical import batch for an existing Ajo cycle.

    Only the group owner can create the batch.
    The cycle must still be in its setup stage.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    # Lock the cycle while validating and creating the batch.
    cycle = (
        AjoCycle.objects
        .select_for_update()
        .select_related("group")
        .get(pk=cycle_id)
    )

    # Only the group owner can import historical records.
    if cycle.group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can create a historical import."
        )

    # Historical imports are only for existing Ajo arrangements.
    if cycle.onboarding_type != AjoCycle.OnboardingType.EXISTING:
        raise ValidationError(
            "Historical imports are only available for existing Ajo arrangements."
        )

    # Do not allow historical setup after the cycle has started.
    if cycle.status not in [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]:
        raise ValidationError(
            "Historical records cannot be imported after the cycle starts."
        )

    # Prevent duplicate imports.
    if HistoricalImportBatch.objects.filter(cycle=cycle).exists():
        raise ValidationError(
            "A historical import batch already exists for this cycle."
        )

    if not isinstance(total_completed_rounds, int) or isinstance(
        total_completed_rounds, bool
    ):
        raise ValidationError(
            "Completed rounds must be a whole number."
        )

    if total_completed_rounds < 0:
        raise ValidationError(
            "Completed rounds cannot be negative."
        )

    if migration_mode not in HistoricalImportBatch.MigrationMode.values:
        raise ValidationError("Choose a valid historical migration mode.")

    active_participants = CycleParticipant.objects.filter(
        cycle=cycle,
        status=CycleParticipant.Status.ACTIVE,
    )

    participant_count = active_participants.count()

    if participant_count < 2:
        raise ValidationError(
            "At least two active participants are required."
        )

    # Every active participant must have an approved group membership.
    approved_count = active_participants.filter(
        membership__status=GroupMembership.Status.APPROVED,
    ).count()

    if approved_count != participant_count:
        raise ValidationError(
            "All cycle participants must have approved group memberships."
        )

    # An ongoing rotation must have at least one payout round remaining.
    if total_completed_rounds >= participant_count:
        raise ValidationError(
            "Completed rounds must be fewer than the total participants."
        )

    batch = HistoricalImportBatch(
        cycle=cycle,
        created_by=actor,
        total_completed_rounds=total_completed_rounds,
        migration_mode=migration_mode,
        notes=notes.strip(),
    )

    batch.full_clean()
    batch.save()

    return batch


@transaction.atomic
def create_historical_rounds(
    *,
    batch_id,
    actor,
    paid_participant_ids,
):
    """
    Create historical rounds for individually selected participants.

    Historical round numbers preserve each participant's original
    payout position. They do not have to be consecutive.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    batch = (
        HistoricalImportBatch.objects
        .select_for_update()
        .select_related("cycle__group")
        .get(pk=batch_id)
    )

    cycle = batch.cycle

    if cycle.group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can create historical rounds."
        )

    if cycle.onboarding_type != AjoCycle.OnboardingType.EXISTING:
        raise ValidationError(
            "Historical rounds are only available for existing Ajo arrangements."
        )

    if cycle.status not in [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]:
        raise ValidationError(
            "Historical rounds cannot be created after the cycle starts."
        )

    if batch.status != HistoricalImportBatch.Status.DRAFT:
        raise ValidationError(
            "Historical rounds can only be created while the import is in draft."
        )

    if AjoRound.objects.filter(cycle=cycle).exists():
        raise ValidationError(
            "Rounds already exist for this cycle."
        )

    participants = list(
        CycleParticipant.objects
        .select_for_update()
        .select_related("membership")
        .filter(
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
        )
        .order_by("payout_position")
    )

    participant_count = len(participants)

    if participant_count < 2:
        raise ValidationError(
            "At least two active participants are required."
        )

    if any(
        participant.membership.status != GroupMembership.Status.APPROVED
        or participant.membership.group_id != cycle.group_id
        for participant in participants
    ):
        raise ValidationError(
            "All active participants must have approved memberships in this group."
        )

    positions = [p.payout_position for p in participants]

    if positions != list(range(1, participant_count + 1)):
        raise ValidationError(
            "The payout order must be complete and consecutive."
        )

    if paid_participant_ids is None or isinstance(
        paid_participant_ids, (str, bytes)
    ):
        raise ValidationError(
            "Provide a list of participants who have already received payouts."
        )

    try:
        raw_ids = list(paid_participant_ids)

        selected_id_list = []

        for participant_id in raw_ids:
            if isinstance(participant_id, bool):
                raise ValueError

            if isinstance(participant_id, int):
                selected_id_list.append(participant_id)
            elif (
                isinstance(participant_id, str)
                and participant_id.strip().isdecimal()
            ):
                selected_id_list.append(int(participant_id.strip()))
            else:
                raise ValueError

    except (TypeError, ValueError):
        raise ValidationError("Invalid participant selection.")

    if len(selected_id_list) != len(set(selected_id_list)):
        raise ValidationError(
            "A participant cannot be selected more than once."
        )

    selected_ids = set(selected_id_list)

    valid_ids = {participant.id for participant in participants}

    if not selected_ids.issubset(valid_ids):
        raise ValidationError(
            "The selection contains participants outside this Ajo cycle."
        )

    if len(selected_ids) >= participant_count:
        raise ValidationError(
            "At least one participant must remain for the live rotation."
        )

    selected_participants = [
        participant
        for participant in participants
        if participant.id in selected_ids
    ]

    created_rounds = []

    for participant in selected_participants:
        ajo_round = AjoRound(
            cycle=cycle,
            round_number=participant.payout_position,
            participant=participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
            contributions_open=False,
        )

        ajo_round.full_clean()
        ajo_round.save()
        created_rounds.append(ajo_round)

    batch.total_completed_rounds = len(created_rounds)
    batch.save(update_fields=[
        "total_completed_rounds",
        "updated_at",
    ])

    return created_rounds



@transaction.atomic
def create_historical_contribution(
    *,
    batch_id,
    round_id,
    participant_id,
    actor,
    amount,
    contribution_date,
    reference="",
    notes="",
):
    """
    Record a participant's actual contribution to a completed
    historical round.

    Multiple contributions by the same participant in the same
    round are allowed to support partial payments.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    # Lock the batch to protect the import operation.
    batch = (
        HistoricalImportBatch.objects
        .select_for_update()
        .select_related("cycle__group")
        .get(pk=batch_id)
    )

    cycle = batch.cycle

    if cycle.group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can record historical contributions."
        )

    if cycle.onboarding_type != AjoCycle.OnboardingType.EXISTING:
        raise ValidationError(
            "Historical contributions are only available for existing Ajo arrangements."
        )

    if cycle.status not in [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]:
        raise ValidationError(
            "Historical contributions cannot be recorded after the cycle starts."
        )

    if batch.status != HistoricalImportBatch.Status.DRAFT:
        raise ValidationError(
            "Historical contributions can only be recorded while the import is in draft."
        )

    if (
        not isinstance(contribution_date, date)
        or isinstance(contribution_date, datetime)
    ):
        raise ValidationError("A valid contribution date is required.")
    if contribution_date > timezone.localdate():
        raise ValidationError(
            "A historical contribution date cannot be in the future."
        )

    # The round must belong to this cycle.
    ajo_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            pk=round_id,
            cycle=cycle,
        )
        .first()
    )

    if not ajo_round:
        raise ValidationError(
            "The selected round does not belong to this historical import."
        )

    if ajo_round.record_source != AjoRound.RecordSource.HISTORICAL:
        raise ValidationError(
            "Contributions can only be recorded against historical rounds."
        )

    if ajo_round.status != AjoRound.Status.COMPLETED:
        raise ValidationError(
            "Contributions can only be recorded against completed historical rounds."
        )

    # The participant must belong to the same cycle.
    participant = (
        CycleParticipant.objects
        .select_for_update()
        .filter(
            pk=participant_id,
            cycle=cycle,
        )
        .first()
    )

    if not participant:
        raise ValidationError(
            "The selected participant does not belong to this Ajo cycle."
        )

    contribution = HistoricalContribution(
        batch=batch,
        ajo_round=ajo_round,
        participant=participant,
        amount=amount,
        contribution_date=contribution_date,
        reference=reference.strip(),
        notes=notes.strip(),
    )

    # Runs field validation and the model's clean() checks.
    contribution.full_clean()
    contribution.save()

    return contribution


@transaction.atomic
def record_historical_payout(
    *,
    batch_id,
    round_id,
    actor,
    amount,
    payout_date,
    reference="",
    notes="",
):
    """
    Record the actual payout made for a completed historical round.

    Historical payouts are kept separate from live platform payouts.
    Only the group owner can record them while the import is in draft.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    batch = (
        HistoricalImportBatch.objects
        .select_for_update()
        .select_related("cycle__group")
        .filter(pk=batch_id)
        .first()
    )

    if not batch:
        raise ValidationError("The historical import batch does not exist.")

    cycle = batch.cycle

    if cycle.group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can record historical payouts."
        )

    if cycle.onboarding_type != AjoCycle.OnboardingType.EXISTING:
        raise ValidationError(
            "Historical payouts are only available for existing Ajo arrangements."
        )

    if cycle.status not in [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]:
        raise ValidationError(
            "Historical payouts cannot be recorded after the cycle starts."
        )

    if batch.status != HistoricalImportBatch.Status.DRAFT:
        raise ValidationError(
            "Historical payouts can only be recorded while the import is in draft."
        )

    if (
        not isinstance(payout_date, date)
        or isinstance(payout_date, datetime)
    ):
        raise ValidationError("A valid payout date is required.")
    if payout_date > timezone.localdate():
        raise ValidationError("A historical payout date cannot be in the future.")

    ajo_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            pk=round_id,
            cycle=cycle,
        )
        .first()
    )

    if not ajo_round:
        raise ValidationError(
            "The selected round does not belong to this historical import."
        )

    if ajo_round.record_source != AjoRound.RecordSource.HISTORICAL:
        raise ValidationError(
            "Payouts can only be recorded against historical rounds."
        )

    if ajo_round.status != AjoRound.Status.COMPLETED:
        raise ValidationError(
            "Payouts can only be recorded against completed historical rounds."
        )

    if HistoricalPayout.objects.filter(
        batch=batch,
        ajo_round=ajo_round,
    ).exists():
        raise ValidationError(
            "A historical payout has already been recorded for this round."
        )

    payout = HistoricalPayout(
        batch=batch,
        ajo_round=ajo_round,
        amount=amount,
        payout_date=payout_date,
        reference=reference.strip(),
        notes=notes.strip(),
    )

    payout.full_clean()
    payout.save()

    return payout


@transaction.atomic
def update_historical_payout(
    *,
    payout_id,
    actor,
    amount,
    payout_date,
    reference="",
    notes="",
):
    """Correct a historical payout while its batch has an open dispute."""
    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    payout = (
        HistoricalPayout.objects
        .select_for_update()
        .select_related("batch__cycle__group")
        .filter(pk=payout_id)
        .first()
    )
    if not payout:
        raise ValidationError("The historical payout does not exist.")

    batch = payout.batch
    cycle = batch.cycle
    if cycle.group.owner_id != actor.pk:
        raise ValidationError("Only the group owner can correct historical payouts.")
    if batch.status != HistoricalImportBatch.Status.DISPUTED:
        raise ValidationError("Historical payouts can only be corrected while a dispute is open.")
    if cycle.status != AjoCycle.Status.READY:
        raise ValidationError("Historical payouts cannot be corrected after activation.")
    if not isinstance(payout_date, date) or isinstance(payout_date, datetime):
        raise ValidationError("A valid historical payout date is required.")
    if payout_date > timezone.localdate():
        raise ValidationError("A historical payout date cannot be in the future.")

    payout.amount = amount
    payout.payout_date = payout_date
    payout.reference = (reference or "").strip()
    payout.notes = (notes or "").strip()
    payout.full_clean()
    payout.save(update_fields=[
        "amount",
        "payout_date",
        "reference",
        "notes",
    ])
    return payout


@transaction.atomic
def update_historical_contribution(
    *,
    contribution_id,
    actor,
    amount,
    contribution_date,
    reference="",
    notes="",
):
    """Correct a historical contribution while its batch has an open dispute."""
    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    contribution = (
        HistoricalContribution.objects
        .select_for_update()
        .select_related("batch__cycle__group")
        .filter(pk=contribution_id)
        .first()
    )
    if not contribution:
        raise ValidationError("The historical contribution does not exist.")

    batch = contribution.batch
    cycle = batch.cycle
    if cycle.group.owner_id != actor.pk:
        raise ValidationError("Only the group owner can correct historical contributions.")
    if batch.status != HistoricalImportBatch.Status.DISPUTED:
        raise ValidationError("Historical contributions can only be corrected while a dispute is open.")
    if cycle.status != AjoCycle.Status.READY:
        raise ValidationError("Historical contributions cannot be corrected after activation.")
    if not isinstance(contribution_date, date) or isinstance(contribution_date, datetime):
        raise ValidationError("A valid historical contribution date is required.")
    if contribution_date > timezone.localdate():
        raise ValidationError("A historical contribution date cannot be in the future.")

    contribution.amount = amount
    contribution.contribution_date = contribution_date
    contribution.reference = (reference or "").strip()
    contribution.notes = (notes or "").strip()
    contribution.full_clean()
    contribution.save(update_fields=[
        "amount",
        "contribution_date",
        "reference",
        "notes",
    ])
    return contribution


def _update_historical_batch_review_status(batch):
    """
    Recalculate the import status from all participant review records.
    """
    reviews = batch.member_reviews.all()

    if reviews.filter(
        status=HistoricalRecordReview.Status.DISPUTED
    ).exists():
        batch.status = HistoricalImportBatch.Status.DISPUTED

    elif (
        reviews.exists()
        and not reviews.exclude(
            status=HistoricalRecordReview.Status.CONFIRMED
        ).exists()
    ):
        batch.status = HistoricalImportBatch.Status.READY

    else:
        batch.status = HistoricalImportBatch.Status.REVIEW

    batch.save(update_fields=["status", "updated_at"])
    return batch.status


@transaction.atomic
def request_historical_record_review(*, batch_id, actor):
    """
    Submit a completed historical import to all active participants
    for confirmation or dispute.
    """
    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    batch = (
        HistoricalImportBatch.objects
        .select_for_update()
        .select_related("cycle__group")
        .filter(pk=batch_id)
        .first()
    )

    if not batch:
        raise ValidationError("The historical import batch does not exist.")

    cycle = batch.cycle

    if cycle.group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can request historical record reviews."
        )

    if cycle.onboarding_type != AjoCycle.OnboardingType.EXISTING:
        raise ValidationError(
            "Historical reviews are only available for existing Ajo arrangements."
        )

    if cycle.status not in [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]:
        raise ValidationError(
            "Historical records cannot be reviewed after the cycle starts."
        )

    if batch.status != HistoricalImportBatch.Status.DRAFT:
        raise ValidationError(
            "Only a draft historical import can be submitted for review."
        )

    rounds = AjoRound.objects.filter(
        cycle=cycle,
        record_source=AjoRound.RecordSource.HISTORICAL,
        status=AjoRound.Status.COMPLETED,
    )

    if rounds.count() != batch.total_completed_rounds:
        raise ValidationError(
            "Create all historical rounds before requesting member review."
        )

    participants = list(
        CycleParticipant.objects
        .select_for_update()
        .select_related("membership")
        .filter(
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
            membership__status=GroupMembership.Status.APPROVED,
        )
    )

    if len(participants) < 2:
        raise ValidationError(
            "At least two approved active participants are required."
        )

    reviews = []

    for participant in participants:
        review = HistoricalRecordReview(
            batch=batch,
            participant=participant,
        )
        review.full_clean()
        reviews.append(review)

    HistoricalRecordReview.objects.bulk_create(reviews)

    created_reviews = HistoricalRecordReview.objects.filter(
        batch=batch
    )

    HistoricalRecordReviewEvent.objects.bulk_create([
        HistoricalRecordReviewEvent(
            review=review,
            event_type=(
                HistoricalRecordReviewEvent.EventType.REVIEW_REQUESTED
            ),
            performed_by=actor,
            notes="Historical records submitted for member review.",
        )
        for review in created_reviews
    ])

    batch.status = HistoricalImportBatch.Status.REVIEW
    batch.save(update_fields=["status", "updated_at"])

    return batch


@transaction.atomic
def submit_historical_record_review(
    *,
    batch_id,
    actor,
    decision,
    dispute_reason="",
):
    """
    Allow a participant to confirm or dispute only their own
    imported historical records.
    """
    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    batch = (
        HistoricalImportBatch.objects
        .select_for_update()
        .select_related("cycle__group")
        .filter(pk=batch_id)
        .first()
    )

    if not batch:
        raise ValidationError("The historical import batch does not exist.")

    if batch.status not in [
        HistoricalImportBatch.Status.REVIEW,
        HistoricalImportBatch.Status.DISPUTED,
    ]:
        raise ValidationError(
            "This historical import is not currently accepting reviews."
        )

    participant = (
        CycleParticipant.objects
        .filter(
            cycle=batch.cycle,
            membership__user=actor,
            status=CycleParticipant.Status.ACTIVE,
            membership__status=GroupMembership.Status.APPROVED,
        )
        .first()
    )

    if not participant:
        raise ValidationError(
            "You are not an active participant in this Ajo cycle."
        )

    review = (
        HistoricalRecordReview.objects
        .select_for_update()
        .filter(
            batch=batch,
            participant=participant,
        )
        .first()
    )

    if not review:
        raise ValidationError(
            "No historical review was assigned to your account."
        )

    if review.status != HistoricalRecordReview.Status.PENDING:
        raise ValidationError(
            "Your historical records have already been reviewed."
        )

    dispute_reason = (dispute_reason or "").strip()

    if decision == "confirm":
        review.status = HistoricalRecordReview.Status.CONFIRMED
        review.dispute_reason = ""
        event_type = HistoricalRecordReviewEvent.EventType.CONFIRMED
        event_notes = "Participant confirmed their historical records."

    elif decision == "dispute":
        if not dispute_reason:
            raise ValidationError(
                "Provide a reason when disputing historical records."
            )

        review.status = HistoricalRecordReview.Status.DISPUTED
        review.dispute_reason = dispute_reason
        event_type = HistoricalRecordReviewEvent.EventType.DISPUTED
        event_notes = dispute_reason

    else:
        raise ValidationError(
            "Choose either confirm or dispute."
        )

    review.reviewed_at = timezone.now()
    review.full_clean()
    review.save(update_fields=[
        "status",
        "dispute_reason",
        "reviewed_at",
        "updated_at",
    ])

    HistoricalRecordReviewEvent.objects.create(
        review=review,
        event_type=event_type,
        performed_by=actor,
        notes=event_notes,
    )

    _update_historical_batch_review_status(batch)

    return review


@transaction.atomic
def resolve_historical_record_dispute(
    *,
    review_id,
    actor,
    resolution_note,
):
    """
    Allow the group owner to resolve a disputed historical record.

    Resolution returns the review to pending so the participant
    can inspect the correction and confirm or dispute again.
    """
    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    review_reference = (
        HistoricalRecordReview.objects
        .filter(pk=review_id)
        .values("batch_id")
        .first()
    )

    if not review_reference:
        raise ValidationError("The historical review does not exist.")

    batch = (
        HistoricalImportBatch.objects
        .select_for_update()
        .select_related("cycle__group")
        .filter(pk=review_reference["batch_id"])
        .first()
    )

    if not batch:
        raise ValidationError("The historical import batch does not exist.")

    if batch.cycle.group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can resolve historical record disputes."
        )
    cycle = batch.cycle

    if cycle.onboarding_type != AjoCycle.OnboardingType.EXISTING:
        raise ValidationError(
            "Historical disputes are only available for existing Ajo arrangements."
        )

    if cycle.status not in [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]:
        raise ValidationError(
            "Historical disputes cannot be resolved after the cycle starts."
        )

    if batch.status not in [
        HistoricalImportBatch.Status.REVIEW,
        HistoricalImportBatch.Status.DISPUTED,
    ]:
        raise ValidationError(
            "This historical import is not currently accepting dispute resolutions."
        )
    review = (
        HistoricalRecordReview.objects
        .select_for_update()
        .select_related("participant__membership__user")
        .filter(pk=review_id, batch=batch)
        .first()
    )

    if not review:
        raise ValidationError("The historical review does not exist.")

    if review.status != HistoricalRecordReview.Status.DISPUTED:
        raise ValidationError(
            "Only disputed historical records can be resolved."
        )

    resolution_note = (resolution_note or "").strip()

    if not resolution_note:
        raise ValidationError(
            "Provide a resolution note."
        )

    review.status = HistoricalRecordReview.Status.PENDING
    review.resolution_note = resolution_note
    review.resolved_by = actor
    review.resolved_at = timezone.now()
    review.reviewed_at = None
    review.dispute_reason = ""

    review.full_clean()
    review.save(update_fields=[
        "status",
        "resolution_note",
        "resolved_by",
        "resolved_at",
        "reviewed_at",
        "dispute_reason",
        "updated_at",
    ])

    HistoricalRecordReviewEvent.objects.create(
        review=review,
        event_type=HistoricalRecordReviewEvent.EventType.RESOLVED,
        performed_by=actor,
        notes=resolution_note,
    )

    HistoricalRecordReviewEvent.objects.create(
        review=review,
        event_type=(
            HistoricalRecordReviewEvent.EventType.REVIEW_REQUESTED
        ),
        performed_by=actor,
        notes="The dispute was addressed. Please review the records again.",
    )

    _update_historical_batch_review_status(batch)

    return review


@transaction.atomic
def finalize_historical_import(
    *,
    batch_id,
    actor,
    first_payout_date,
):
    """
    Finalize a fully reviewed existing Ajo import and activate
    the remaining platform-managed payout rounds.
    """
    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    batch_reference = (
        HistoricalImportBatch.objects
        .filter(pk=batch_id)
        .values("cycle_id")
        .first()
    )

    if not batch_reference:
        raise ValidationError("The historical import batch does not exist.")

    cycle_reference = (
        AjoCycle.objects
        .filter(pk=batch_reference["cycle_id"])
        .values("group_id")
        .first()
    )

    if not cycle_reference:
        raise ValidationError("The Ajo cycle does not exist.")

    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=cycle_reference["group_id"])
        .first()
    )

    if not group:
        raise ValidationError("The Ajo group does not exist.")

    if group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can finalize an existing Ajo import."
        )

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(
            pk=batch_reference["cycle_id"],
            group=group,
        )
        .first()
    )

    batch = (
        HistoricalImportBatch.objects
        .select_for_update()
        .filter(pk=batch_id, cycle=cycle)
        .first()
    )

    if not batch:
        raise ValidationError("The historical import batch does not exist.")

    if cycle.onboarding_type != AjoCycle.OnboardingType.EXISTING:
        raise ValidationError(
            "This process is only available for existing Ajo arrangements."
        )

    if cycle.status not in [
        AjoCycle.Status.DRAFT,
        AjoCycle.Status.SETUP,
        AjoCycle.Status.READY,
    ]:
        raise ValidationError(
            "This Ajo cycle has already started or cannot be activated."
        )

    if not cycle.rotation_confirmed_at or not cycle.rotation_confirmed_by_id:
        raise ValidationError(
            "The payout rotation must be confirmed before historical activation."
        )

    if batch.migration_mode == HistoricalImportBatch.MigrationMode.DETAILED:
        if batch.status != HistoricalImportBatch.Status.READY:
            raise ValidationError(
                "All detailed historical records must be confirmed before activation."
            )
    elif batch.status != HistoricalImportBatch.Status.DRAFT:
        raise ValidationError(
            "The basic migration is no longer editable."
        )

    if (
        not isinstance(first_payout_date, date)
        or isinstance(first_payout_date, datetime)
    ):
        raise ValidationError("A valid first payout date is required.")

    if first_payout_date < timezone.localdate():
        raise ValidationError(
            "The first live payout date cannot be in the past."
        )

    participants = list(
        CycleParticipant.objects
        .select_for_update()
        .select_related("membership")
        .filter(
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
        )
        .order_by("payout_position")
    )

    participant_count = len(participants)

    if participant_count < 2:
        raise ValidationError(
            "At least two active participants are required."
        )

    if any(
        participant.membership.status != GroupMembership.Status.APPROVED
        or participant.membership.group_id != group.id
        for participant in participants
    ):
        raise ValidationError(
            "Every active participant must have an approved membership in this group."
        )

    positions = [
        participant.payout_position
        for participant in participants
    ]

    if positions != list(range(1, participant_count + 1)):
        raise ValidationError(
            "The payout order must be complete and consecutive."
        )

    historical_rounds = list(
        AjoRound.objects
        .select_for_update()
        .filter(
            cycle=cycle,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )
        .order_by("round_number")
    )

    if len(historical_rounds) != batch.total_completed_rounds:
        raise ValidationError(
            "The historical round records are incomplete."
        )

    historical_positions = [
        item.round_number for item in historical_rounds
    ]

    if len(historical_positions) != len(set(historical_positions)):
        raise ValidationError(
            "Historical payout positions must be unique."
        )

    for historical_round in historical_rounds:
        if (
            historical_round.participant.payout_position
            != historical_round.round_number
        ):
            raise ValidationError(
                "Historical rounds must preserve the participant's original payout position."
            )

        if (
            batch.migration_mode == HistoricalImportBatch.MigrationMode.DETAILED
            and not HistoricalPayout.objects.filter(
                batch=batch,
                ajo_round=historical_round,
            ).exists()
        ):
            raise ValidationError(
                "Every participant marked as already paid must have a historical payout record."
            )

    if batch.migration_mode == HistoricalImportBatch.MigrationMode.DETAILED:
        reviews = list(
            HistoricalRecordReview.objects
            .select_for_update()
            .filter(batch=batch)
        )

        if len(reviews) != participant_count:
            raise ValidationError(
                "Every active participant must have a historical review."
            )

        if any(
            review.status != HistoricalRecordReview.Status.CONFIRMED
            for review in reviews
        ):
            raise ValidationError(
                "Every participant must confirm their historical records before activation."
            )
    else:
        if HistoricalContribution.objects.filter(batch=batch).exists():
            raise ValidationError(
                "Basic migration cannot contain detailed contribution records."
            )
        if HistoricalPayout.objects.filter(batch=batch).exists():
            raise ValidationError(
                "Basic migration cannot contain detailed payout records."
            )
        if HistoricalRecordReview.objects.filter(batch=batch).exists():
            raise ValidationError(
                "Basic migration does not use detailed member reviews."
            )

    paid_participant_ids = {
        item.participant_id for item in historical_rounds
    }

    remaining_participants = [
        participant
        for participant in participants
        if participant.id not in paid_participant_ids
    ]

    if not remaining_participants:
        raise ValidationError(
            "There are no remaining payout rounds to activate."
        )

    if AjoRound.objects.filter(
        cycle=cycle,
        record_source=AjoRound.RecordSource.PLATFORM,
    ).exists():
        raise ValidationError(
            "Platform payout rounds already exist for this cycle."
        )

    payout_dates = calculate_payout_dates(
        start_date=first_payout_date,
        frequency=cycle.frequency,
        number_of_rounds=len(remaining_participants),
    )

    created_rounds = []

    for index, participant in enumerate(remaining_participants):
        round_number = participant.payout_position

        ajo_round = AjoRound(
            cycle=cycle,
            round_number=round_number,
            participant=participant,
            record_source=AjoRound.RecordSource.PLATFORM,
            scheduled_date=payout_dates[index],
            payout_date=None,
            status=(
                AjoRound.Status.ACTIVE
                if index == 0
                else AjoRound.Status.UPCOMING
            ),
        )

        ajo_round.full_clean()
        ajo_round.save()
        created_rounds.append(ajo_round)

    cycle.start_date = first_payout_date
    cycle.status = AjoCycle.Status.ACTIVE
    cycle.save(update_fields=[
        "start_date",
        "status",
        "updated_at",
    ])

    batch.status = HistoricalImportBatch.Status.COMPLETED
    batch.save(update_fields=["status", "updated_at"])

    notify_cycle_participants(
        cycle=cycle,
        actor=actor,
        notification_type=(
            GroupNotification.NotificationType.CYCLE_ACTIVATED
        ),
        title="Existing Ajo activated",
        message=(
            f"Your existing Ajo arrangement in {group.name} "
            "has been imported and the remaining payout schedule is now active."
        ),
    )

    return created_rounds


@transaction.atomic
def activate_new_cycle(*, cycle_id, actor, first_payout_date, allow_existing=False):
    """
    Activate a new Ajo cycle and create its platform-managed payout rounds.

    The first payout date is explicitly confirmed by the group owner.
    All changes are atomic: if any round cannot be created, the cycle
    remains unactivated and no partial set of rounds is retained.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    # Read the immutable group relationship first so we can follow
    # the project's established lock order: group, then cycle.
    cycle_reference = (
        AjoCycle.objects
        .only("group_id")
        .filter(pk=cycle_id)
        .first()
    )

    if cycle_reference is None:
        raise ValidationError("The selected Ajo cycle does not exist.")

    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=cycle_reference.group_id)
        .first()
    )

    if group is None:
        raise ValidationError("The selected Ajo group does not exist.")

    if group.owner_id != actor.pk:
        raise ValidationError("Only the group owner can activate this cycle.")

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(pk=cycle_id, group=group)
        .first()
    )

    if cycle is None:
        raise ValidationError("The selected Ajo cycle does not exist.")

    allowed_existing = (
        allow_existing
        and cycle.onboarding_type == AjoCycle.OnboardingType.EXISTING
    )

    if (
        cycle.onboarding_type != AjoCycle.OnboardingType.NEW
        and not allowed_existing
    ):
        raise ValidationError(
            "This activation process is only for new Ajo cycles."
        )

    if allowed_existing and hasattr(cycle, "historical_import"):
        raise ValidationError(
            "An existing Ajo with imported history must use the historical review and finalization process."
        )

    if cycle.status != AjoCycle.Status.READY:
        raise ValidationError(
            "The cycle must be ready before it can be activated."
        )

    if not cycle.rotation_confirmed_at or not cycle.rotation_confirmed_by_id:
        raise ValidationError(
            "The payout rotation must be confirmed before activation."
        )

    # A date is required, not a datetime.
    if (
        not isinstance(first_payout_date, date)
        or isinstance(first_payout_date, datetime)
    ):
        raise ValidationError("A valid first payout date is required.")

    if first_payout_date < timezone.localdate():
        raise ValidationError(
            "The first payout date cannot be in the past."
        )

    participants = list(
        CycleParticipant.objects
        .select_for_update()
        .select_related("membership")
        .filter(
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
        )
        .order_by("payout_position")
    )

    participant_count = len(participants)

    if participant_count < 2:
        raise ValidationError(
            "At least two active participants are required."
        )

    if any(
        participant.membership.group_id != cycle.group_id
        for participant in participants
    ):
        raise ValidationError(
            "All cycle participants must belong to the cycle's group."
        )

    if any(
        participant.membership.status != GroupMembership.Status.APPROVED
        for participant in participants
    ):
        raise ValidationError(
            "All active participants must have approved group memberships."
        )

    positions = [
        participant.payout_position
        for participant in participants
    ]

    expected_positions = list(range(1, participant_count + 1))

    if positions != expected_positions:
        raise ValidationError(
            "The payout order must have consecutive positions "
            "before the cycle can be activated."
        )

    if AjoRound.objects.filter(cycle=cycle).exists():
        raise ValidationError(
            "Payout rounds already exist for this cycle."
        )

    payout_dates = calculate_payout_dates(
        start_date=first_payout_date,
        frequency=cycle.frequency,
        number_of_rounds=participant_count,
    )

    created_rounds = []

    for index, participant in enumerate(participants):
        ajo_round = AjoRound(
            cycle=cycle,
            round_number=index + 1,
            participant=participant,
            record_source=AjoRound.RecordSource.PLATFORM,
            scheduled_date=payout_dates[index],
            payout_date=None,
            status=(
                AjoRound.Status.ACTIVE
                if index == 0
                else AjoRound.Status.UPCOMING
            ),
        )

        # Model.clean() checks that the participant belongs to this cycle.
        # full_clean() also runs field and constraint validation.
        ajo_round.full_clean()
        ajo_round.save()

        created_rounds.append(ajo_round)

    # Persist the owner-confirmed date and activate only after every
    # round has been created successfully.
    cycle.start_date = first_payout_date
    cycle.status = AjoCycle.Status.ACTIVE
    cycle.save(update_fields=[
        "start_date",
        "status",
        "updated_at",
    ])

    notify_cycle_participants(
        cycle=cycle,
        actor=actor,
        notification_type=(
            GroupNotification.NotificationType.CYCLE_ACTIVATED
        ),
        title="Ajo cycle activated",
        message=(
            f"Cycle {cycle.cycle_number} in {group.name} "
            "is now active. Your contribution schedule is underway."
        ),
    )

    return created_rounds

@transaction.atomic
def update_group_payment_details(
    *,
    group_id,
    actor,
    bank_name,
    account_name,
    account_number,
    reason,
):
    """
    Create or update a group's contribution payment destination.

    Only the group owner can change the destination.
    Every approved group member receives a persistent notification.
    Each change creates an immutable history record.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=group_id)
        .first()
    )

    if not group:
        raise ValidationError("The selected Ajo group does not exist.")

    if group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can update payment details."
        )

    bank_name = bank_name.strip()
    account_name = " ".join(account_name.split())
    account_number = account_number.strip()
    reason = reason.strip()

    if not bank_name or not account_name:
        raise ValidationError(
            "Bank name and account name are required."
        )

    expected_account_name = " ".join(actor.full_name.split()).casefold()
    submitted_account_name = " ".join(account_name.split()).casefold()
    if submitted_account_name != expected_account_name:
        raise ValidationError(
            "The bank account name must match the group owner's AjoCircle full name."
        )

    if not reason:
        raise ValidationError(
            "Provide a reason for changing payment details."
        )

    if not account_number.isdigit() or len(account_number) != 10:
        raise ValidationError(
            "Enter a valid 10-digit Nigerian bank account number."
        )

    details = (
        GroupPaymentDetails.objects
        .select_for_update()
        .filter(group=group)
        .first()
    )

    if details:
        old_values = {
            "bank_name": details.bank_name,
            "account_name": details.account_name,
            "account_number": details.account_number,
        }

        if (
            details.bank_name == bank_name
            and details.account_name == account_name
            and details.account_number == account_number
        ):
            raise ValidationError(
                "The new payment details are identical to the current details."
            )

        new_version = details.version + 1

    else:
        old_values = {
            "bank_name": "",
            "account_name": "",
            "account_number": "",
        }

        new_version = 1
        details = GroupPaymentDetails(group=group)

    details.bank_name = bank_name
    details.account_name = account_name
    details.account_number = account_number
    details.version = new_version
    details.updated_by = actor

    details.full_clean()
    details.save()

    GroupPaymentDetailsHistory.objects.create(
        group=group,
        version=new_version,
        old_bank_name=old_values["bank_name"],
        old_account_name=old_values["account_name"],
        old_account_number=old_values["account_number"],
        new_bank_name=bank_name,
        new_account_name=account_name,
        new_account_number=account_number,
        changed_by=actor,
        reason=reason,

    )

    notify_group_members(
        group=group,
        actor=actor,
        notification_type=(
            GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED
        ),
        title="Group payment details updated",
        message=(
            f"The contribution bank details for {group.name} "
            "have been updated. Review the current details "
            "before making your next transfer."
        ),
    )


    return details

def create_group_notification(
    *,
    group,
    recipient,
    actor=None,
    notification_type,
    title,
    message,
):
    """
    Create one persistent notification for a group recipient.
    """
    if not recipient or not recipient.is_authenticated:
        raise ValidationError("A valid notification recipient is required.")

    if not title or not message:
        raise ValidationError("Notification title and message are required.")

    notification = GroupNotification.objects.create(
        group=group,
        recipient=recipient,
        actor=actor,
        notification_type=notification_type,
        title=title,
        message=message,
    )
    queue_notification_email(notification)
    return notification


def notify_group_members(
    *,
    group,
    actor=None,
    notification_type,
    title,
    message,
):
    """
    Notify all approved members of a group.

    The group owner is included if they have an approved membership.
    """
    memberships = (
        GroupMembership.objects
        .filter(
            group=group,
            status=GroupMembership.Status.APPROVED,
        )
        .select_related("user")
    )

    notifications = [
        GroupNotification(
            group=group,
            recipient=membership.user,
            actor=actor,
            notification_type=notification_type,
            title=title,
            message=message,
        )
        for membership in memberships
    ]

    if not notifications:
        return []

    created_notifications = GroupNotification.objects.bulk_create(notifications)
    for notification in created_notifications:
        queue_notification_email(notification)
    return created_notifications


def notify_cycle_participants(
    *,
    cycle,
    actor=None,
    notification_type,
    title,
    message,
):
    """
    Notify active participants whose group memberships
    are still approved.
    """

    participants = (
        CycleParticipant.objects
        .filter(
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
            membership__status=GroupMembership.Status.APPROVED,
        )
        .select_related("membership__user")
    )

    notifications = [
        GroupNotification(
            group=cycle.group,
            recipient=participant.membership.user,
            actor=actor,
            notification_type=notification_type,
            title=title,
            message=message,
        )
        for participant in participants
    ]

    if not notifications:
        return []

    created_notifications = GroupNotification.objects.bulk_create(notifications)
    for notification in created_notifications:
        queue_notification_email(notification)
    return created_notifications


def _get_prior_round_outstanding_obligation(*, cycle, participant, target_round):
    """
    Return the earliest unpaid earlier-round obligation for this participant.

    Only owner-verified live submissions count. Completed, reviewed detailed
    historical imports also count their recorded contribution amounts. Basic
    migration intentionally has no granular contribution history, so those
    imported rounds are not treated as unpaid obligations.
    """
    prior_rounds = list(
        AjoRound.objects.filter(
            cycle=cycle,
            round_number__lt=target_round.round_number,
            status=AjoRound.Status.COMPLETED,
        ).order_by("round_number")
    )
    if not prior_rounds:
        return None

    platform_round_ids = [
        item.id for item in prior_rounds
        if item.record_source == AjoRound.RecordSource.PLATFORM
    ]

    verified_totals = {}
    if platform_round_ids:
        verified_totals = {
            row["ajo_round_id"]: row["total"] or Decimal("0.00")
            for row in (
                ContributionSubmission.objects.filter(
                    ajo_round_id__in=platform_round_ids,
                    participant=participant,
                    status=ContributionSubmission.Status.VERIFIED,
                )
                .values("ajo_round_id")
                .annotate(total=Sum("amount"))
            )
        }

    historical_round_ids = [
        item.id for item in prior_rounds
        if item.record_source == AjoRound.RecordSource.HISTORICAL
    ]
    detailed_import_is_reviewed = bool(historical_round_ids) and (
        HistoricalImportBatch.objects.filter(
            cycle=cycle,
            migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
            status__in=[
                HistoricalImportBatch.Status.READY,
                HistoricalImportBatch.Status.COMPLETED,
            ],
        ).exists()
    )
    historical_totals = {}
    if historical_round_ids and detailed_import_is_reviewed:
        historical_totals = {
            row["ajo_round_id"]: row["total"] or Decimal("0.00")
            for row in (
                HistoricalContribution.objects.filter(
                    ajo_round_id__in=historical_round_ids,
                    participant=participant,
                )
                .values("ajo_round_id")
                .annotate(total=Sum("amount"))
            )
        }

    for prior_round in prior_rounds:
        if prior_round.record_source == AjoRound.RecordSource.HISTORICAL:
            if not detailed_import_is_reviewed:
                continue
            paid_total = historical_totals.get(
                prior_round.id, Decimal("0.00")
            )
        else:
            paid_total = verified_totals.get(
                prior_round.id, Decimal("0.00")
            )

        outstanding = cycle.contribution_amount - paid_total
        if outstanding > Decimal("0.00"):
            return prior_round, outstanding

    return None


@transaction.atomic
def submit_contribution(
    *,
    round_id,
    participant_id,
    actor,
    amount,
    payment_reference,
    evidence=None,
):
    """
    Record a participant's contribution submission for an active round.

    Pending and verified submissions count against the participant's
    contribution obligation. Rejected submissions do not.

    The group row is locked first to serialize submissions and prevent
    concurrent requests from exceeding the contribution obligation.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    # Resolve the relationships before applying locks.
    round_reference = (
        AjoRound.objects
        .filter(pk=round_id)
        .values("cycle_id")
        .first()
    )

    if not round_reference:
        raise ValidationError("The selected payout round does not exist.")

    cycle_reference = (
        AjoCycle.objects
        .filter(pk=round_reference["cycle_id"])
        .values("group_id")
        .first()
    )

    if not cycle_reference:
        raise ValidationError("The selected cycle does not exist.")

    # Follow the established lock order: group, cycle, round, participant.
    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=cycle_reference["group_id"])
        .first()
    )

    if not group:
        raise ValidationError("The selected group does not exist.")

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(
            pk=round_reference["cycle_id"],
            group=group,
        )
        .first()
    )

    if not cycle:
        raise ValidationError("The selected cycle does not exist.")

    ajo_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            pk=round_id,
            cycle=cycle,
        )
        .first()
    )

    if not ajo_round:
        raise ValidationError("The selected payout round does not exist.")

    participant = (
        CycleParticipant.objects
        .select_for_update()
        .select_related("membership")
        .filter(
            pk=participant_id,
            cycle=cycle,
        )
        .first()
    )

    if not participant:
        raise ValidationError(
            "You are not a participant in this cycle."
        )

    if participant.membership.user_id != actor.pk:
        raise ValidationError(
            "You can only submit your own contributions."
        )

    if participant.status != CycleParticipant.Status.ACTIVE:
        raise ValidationError(
            "Only active cycle participants can submit contributions."
        )

    if participant.membership.status != GroupMembership.Status.APPROVED:
        raise ValidationError(
            "Your group membership must be approved."
        )

    if cycle.status not in [
        AjoCycle.Status.ACTIVE,
        AjoCycle.Status.COMPLETED,
    ]:
        raise ValidationError(
            "Contributions can only be submitted to an active or "
            "completed cycle with an open collection."
        )

    if ajo_round.status not in [
        AjoRound.Status.ACTIVE,
        AjoRound.Status.COMPLETED,
    ]:
        raise ValidationError(
            "Contributions can only be submitted for active "
            "or completed rounds."
        )

    if not ajo_round.contributions_open:
        raise ValidationError(
            "Contribution collection for this round is closed."
        )

    # A member must settle every earlier completed round before paying
    # into a later round. Pending/rejected submissions do not settle debt.
    prior_obligation = _get_prior_round_outstanding_obligation(
        cycle=cycle,
        participant=participant,
        target_round=ajo_round,
    )
    if prior_obligation:
        prior_round, outstanding = prior_obligation
        raise ValidationError(
            f"You must first clear your outstanding contribution of "
            f"₦{outstanding:,.2f} for Round {prior_round.round_number}. "
            "Only owner-verified payments count as settled."
        )

    # Validate the submitted amount.
    try:
        amount = Decimal(str(amount))
    except (TypeError, ValueError, ArithmeticError):
        raise ValidationError("Enter a valid contribution amount.")

    if not amount.is_finite() or amount <= Decimal("0"):
        raise ValidationError(
            "The contribution amount must be greater than zero."
        )

    payment_reference = (payment_reference or "").strip()

    if not payment_reference:
        raise ValidationError(
            "A transaction reference is required."
        )

    # Prevent reuse of a transaction reference within the group.
    duplicate_reference = ContributionSubmission.objects.filter(
        ajo_round__cycle__group=group,
        payment_reference__iexact=payment_reference,
    ).exists()

    if duplicate_reference:
        raise ValidationError(
            "This transaction reference has already been submitted."
        )

    # Lock and retrieve the current payment destination.
    payment_details = (
        GroupPaymentDetails.objects
        .select_for_update()
        .filter(group=group)
        .first()
    )

    if not payment_details:
        raise ValidationError(
            "The group owner has not configured contribution bank details."
        )

    # Retrieve the immutable history record matching the current version.
    payment_history = (
        GroupPaymentDetailsHistory.objects
        .select_for_update()
        .filter(
            group=group,
            version=payment_details.version,
        )
        .first()
    )

    if not payment_history:
        raise ValidationError(
            "The current payment details have no matching history record. "
            "Please contact the group owner."
        )

    # Calculate the amount already pending or verified for this
    # participant in this round.
    existing_total = (
        ContributionSubmission.objects
        .filter(
            ajo_round=ajo_round,
            participant=participant,
            status__in=[
                ContributionSubmission.Status.PENDING,
                ContributionSubmission.Status.VERIFIED,
            ],
        )
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    outstanding = cycle.contribution_amount - existing_total

    if outstanding <= Decimal("0"):
        raise ValidationError(
            "Your contribution obligation for this round is already fulfilled."
        )

    if amount > outstanding:
        raise ValidationError(
            f"Your maximum remaining contribution for this round is "
            f"₦{outstanding:,.2f}."
        )

    submission = ContributionSubmission(
        ajo_round=ajo_round,
        participant=participant,
        payment_details_history=payment_history,
        amount=amount,
        payment_reference=payment_reference,
        evidence=evidence,
        status=ContributionSubmission.Status.PENDING,
    )

    submission.full_clean()
    submission.save()

    return submission

@transaction.atomic
def verify_contribution_submission(*, submission_id, actor):
    """
    Verify a pending contribution submitted to a group owned by actor.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    # Resolve IDs before acquiring locks.
    reference = (
        ContributionSubmission.objects
        .filter(pk=submission_id)
        .values(
            "ajo_round_id",
            "ajo_round__cycle_id",
            "ajo_round__cycle__group_id",
        )
        .first()
    )

    if not reference:
        raise ValidationError("Contribution submission not found.")

    # Consistent lock order: group -> cycle -> round -> submission.
    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=reference["ajo_round__cycle__group_id"])
        .first()
    )

    if not group:
        raise ValidationError("The selected group does not exist.")

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(
            pk=reference["ajo_round__cycle_id"],
            group=group,
        )
        .first()
    )

    if not cycle:
        raise ValidationError("The selected cycle does not exist.")

    ajo_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            pk=reference["ajo_round_id"],
            cycle=cycle,
        )
        .first()
    )

    if not ajo_round:
        raise ValidationError("The selected round does not exist.")

    submission = (
        ContributionSubmission.objects
        .select_for_update()
        .select_related("participant__membership__user")
        .filter(
            pk=submission_id,
            ajo_round=ajo_round,
        )
        .first()
    )

    if not submission:
        raise ValidationError("Contribution submission not found.")

    if group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can review contributions."
        )

    if submission.status != ContributionSubmission.Status.PENDING:
        raise ValidationError(
            "This contribution has already been reviewed."
        )

    submission.status = ContributionSubmission.Status.VERIFIED
    submission.reviewed_by = actor
    submission.reviewed_at = timezone.now()
    submission.rejection_reason = ""

    submission.full_clean()
    submission.save(update_fields=[
        "status",
        "reviewed_by",
        "reviewed_at",
        "rejection_reason",
    ])

    ContributionReviewEvent.objects.create(
        submission=submission,
        action=ContributionReviewEvent.Action.VERIFIED,
        performed_by=actor,
    )

    # Recalculate funding while the group, cycle and round are locked.
    funding = get_round_funding_summary(
        round_id=ajo_round.id,
    )

    if funding["is_fully_funded"] and ajo_round.contributions_open:
        ajo_round.contributions_open = False
        ajo_round.save(update_fields=[
            "contributions_open",
            "updated_at",
        ])

    create_group_notification(
        group=group,
        recipient=submission.participant.membership.user,
        actor=actor,
        notification_type="contribution_verified",
        title="Contribution verified",
        message=(
            f"Your contribution of ₦{submission.amount:,.2f} "
            f"for Round {ajo_round.round_number} "
            f"in {group.name} has been verified."
        ),
    )

    return submission

def _get_locked_payout(*, payout_id):
    """
    Resolve and lock a payout using the standard lock order:
    group -> cycle -> round -> payout.
    """

    reference = (
        Payout.objects
        .filter(pk=payout_id)
        .values(
            "ajo_round_id",
            "ajo_round__cycle_id",
            "ajo_round__cycle__group_id",
        )
        .first()
    )

    if not reference:
        raise ValidationError("Payout not found.")

    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=reference["ajo_round__cycle__group_id"])
        .first()
    )

    if not group:
        raise ValidationError("The payout group does not exist.")

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(
            pk=reference["ajo_round__cycle_id"],
            group=group,
        )
        .first()
    )

    if not cycle:
        raise ValidationError("The payout cycle does not exist.")

    ajo_round = (
        AjoRound.objects
        .select_for_update()
        .select_related("participant__membership")
        .filter(
            pk=reference["ajo_round_id"],
            cycle=cycle,
        )
        .first()
    )

    if not ajo_round:
        raise ValidationError("The payout round does not exist.")

    payout = (
        Payout.objects
        .select_for_update()
        .filter(
            pk=payout_id,
            ajo_round=ajo_round,
        )
        .first()
    )

    if not payout:
        raise ValidationError("Payout not found.")

    return group, cycle, ajo_round, payout


@transaction.atomic
def confirm_payout(*, payout_id, actor):
    """
    Allow the designated payout recipient to confirm receipt.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    group, cycle, ajo_round, payout = _get_locked_payout(
        payout_id=payout_id,
    )

    recipient_id = ajo_round.participant.membership.user_id

    if recipient_id != actor.pk:
        raise ValidationError(
            "Only the designated payout recipient can confirm receipt."
        )

    if payout.status != Payout.Status.AWAITING_CONFIRMATION:
        raise ValidationError(
            "This payout has already been reviewed."
        )

    payout.status = Payout.Status.CONFIRMED
    payout.confirmed_at = timezone.now()
    payout.disputed_at = None
    payout.dispute_reason = ""

    payout.full_clean()
    payout.save(update_fields=[
        "status",
        "confirmed_at",
        "disputed_at",
        "dispute_reason",
    ])

    PayoutReviewEvent.objects.create(
        payout=payout,
        action=PayoutReviewEvent.Action.CONFIRMED,
        performed_by=actor,
    )

    create_group_notification(
        group=group,
        recipient=group.owner,
        actor=actor,
        notification_type="payout_confirmed",
        title="Payout confirmed",
        message=(
            f"The recipient has confirmed receipt of the "
            f"₦{payout.amount:,.2f} payout for Round "
            f"{ajo_round.round_number} in {group.name}."
        ),
    )

    return payout


@transaction.atomic
def dispute_payout(*, payout_id, actor, reason):
    """
    Allow the designated payout recipient to dispute a recorded payout.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    reason = (reason or "").strip()

    if len(reason) < 5:
        raise ValidationError(
            "Please provide a dispute reason of at least 5 characters."
        )

    group, cycle, ajo_round, payout = _get_locked_payout(
        payout_id=payout_id,
    )

    recipient_id = ajo_round.participant.membership.user_id

    if recipient_id != actor.pk:
        raise ValidationError(
            "Only the designated payout recipient can dispute this payout."
        )

    if payout.status != Payout.Status.AWAITING_CONFIRMATION:
        raise ValidationError(
            "This payout has already been reviewed."
        )

    payout.status = Payout.Status.DISPUTED
    payout.disputed_at = timezone.now()
    payout.dispute_reason = reason
    payout.confirmed_at = None

    payout.full_clean()
    payout.save(update_fields=[
        "status",
        "disputed_at",
        "dispute_reason",
        "confirmed_at",
    ])

    PayoutReviewEvent.objects.create(
        payout=payout,
        action=PayoutReviewEvent.Action.DISPUTED,
        performed_by=actor,
        reason=reason,
    )

    create_group_notification(
        group=group,
        recipient=group.owner,
        actor=actor,
        notification_type="payout_disputed",
        title="Payout disputed",
        message=(
            f"The recipient has disputed the payout for Round "
            f"{ajo_round.round_number} in {group.name}. "
            f"Reason: {reason[:160]}"
        ),
    )

    return payout

@transaction.atomic
def resolve_payout_dispute(*, payout_id, actor, outcome, resolution_note):
    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    if outcome not in {Payout.Status.FAILED, Payout.Status.REVERSED}:
        raise ValidationError("Choose whether the transfer failed or was reversed.")

    resolution_note = (resolution_note or "").strip()
    if len(resolution_note) < 5:
        raise ValidationError("A resolution note of at least 5 characters is required.")

    group, cycle, ajo_round, payout = _get_locked_payout(
        payout_id=payout_id,
    )

    if group.owner_id != actor.pk:
        raise ValidationError("Only the group owner can resolve a payout dispute.")

    if payout.status != Payout.Status.DISPUTED:
        raise ValidationError("Only a disputed payout can be resolved.")

    payout.status = outcome
    payout.resolved_at = timezone.now()
    payout.resolution_note = resolution_note
    payout.full_clean()
    payout.save(update_fields=[
        "status",
        "resolved_at",
        "resolution_note",
    ])

    PayoutReviewEvent.objects.create(
        payout=payout,
        action=outcome,
        performed_by=actor,
        reason=resolution_note,
    )

    recipient = ajo_round.participant.membership.user
    notification_type = (
        GroupNotification.NotificationType.PAYOUT_FAILED
        if outcome == Payout.Status.FAILED
        else GroupNotification.NotificationType.PAYOUT_REVERSED
    )
    create_group_notification(
        group=group,
        recipient=recipient,
        actor=actor,
        notification_type=notification_type,
        title="Payout transfer marked as " + outcome,
        message=(
            f"The owner reviewed the disputed payout for Round "
            f"{ajo_round.round_number} in {group.name} and marked the transfer "
            f"as {outcome}. Note: {resolution_note[:160]}"
        ),
    )

    return payout


@transaction.atomic
def reject_contribution_submission(
    *,
    submission_id,
    actor,
    reason,
):
    """
    Reject a pending contribution and notify its member.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    reason = (reason or "").strip()

    if len(reason) < 5:
        raise ValidationError(
            "A clear rejection reason of at least 5 characters is required."
        )

    reference = (
        ContributionSubmission.objects
        .filter(pk=submission_id)
        .values(
            "ajo_round_id",
            "ajo_round__cycle_id",
            "ajo_round__cycle__group_id",
        )
        .first()
    )

    if not reference:
        raise ValidationError("Contribution submission not found.")

    # Consistent lock order: group -> cycle -> round -> submission.
    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=reference["ajo_round__cycle__group_id"])
        .first()
    )

    if not group:
        raise ValidationError("The selected group does not exist.")

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(
            pk=reference["ajo_round__cycle_id"],
            group=group,
        )
        .first()
    )

    if not cycle:
        raise ValidationError("The selected cycle does not exist.")

    ajo_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            pk=reference["ajo_round_id"],
            cycle=cycle,
        )
        .first()
    )

    if not ajo_round:
        raise ValidationError("The selected round does not exist.")

    submission = (
        ContributionSubmission.objects
        .select_for_update()
        .select_related("participant__membership__user")
        .filter(
            pk=submission_id,
            ajo_round=ajo_round,
        )
        .first()
    )

    if not submission:
        raise ValidationError("Contribution submission not found.")

    if group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can review contributions."
        )

    if submission.status != ContributionSubmission.Status.PENDING:
        raise ValidationError(
            "This contribution has already been reviewed."
        )

    submission.status = ContributionSubmission.Status.REJECTED
    submission.reviewed_by = actor
    submission.reviewed_at = timezone.now()
    submission.rejection_reason = reason

    submission.full_clean()
    submission.save(update_fields=[
        "status",
        "reviewed_by",
        "reviewed_at",
        "rejection_reason",
    ])

    ContributionReviewEvent.objects.create(
        submission=submission,
        action=ContributionReviewEvent.Action.REJECTED,
        performed_by=actor,
        reason=reason,
    )

    create_group_notification(
        group=group,
        recipient=submission.participant.membership.user,
        actor=actor,
        notification_type="contribution_rejected",
        title="Contribution needs attention",
        message=(
            f"Your contribution of ₦{submission.amount:,.2f} "
            f"for Round {ajo_round.round_number} "
            f"in {group.name} was not verified. Reason: {reason[:120]}"
        ),
    )

    return submission
def get_round_funding_summaries(*, rounds):
    """
    Build funding summaries for multiple rounds with bounded query growth.

    Only verified contributions count toward funds available for payout.
    The expected pool continues to use the active participant count for
    each round's cycle, matching the single-round summary semantics.
    """
    rounds = list(rounds)
    if not rounds:
        return {}

    round_ids = [ajo_round.pk for ajo_round in rounds]
    cycle_ids = {ajo_round.cycle_id for ajo_round in rounds}

    participant_counts = dict(
        CycleParticipant.objects
        .filter(
            cycle_id__in=cycle_ids,
            status=CycleParticipant.Status.ACTIVE,
        )
        .values("cycle_id")
        .annotate(total=Count("id"))
        .values_list("cycle_id", "total")
    )

    contribution_totals = {}
    for row in (
        ContributionSubmission.objects
        .filter(
            ajo_round_id__in=round_ids,
            status__in=[
                ContributionSubmission.Status.VERIFIED,
                ContributionSubmission.Status.PENDING,
            ],
        )
        .values("ajo_round_id", "status")
        .annotate(total=Sum("amount"))
    ):
        contribution_totals[(row["ajo_round_id"], row["status"])] = (
            row["total"] or Decimal("0.00")
        )

    summaries = {}
    for ajo_round in rounds:
        participant_count = participant_counts.get(ajo_round.cycle_id, 0)
        expected_amount = (
            ajo_round.cycle.contribution_amount * participant_count
        )
        verified_amount = contribution_totals.get(
            (ajo_round.pk, ContributionSubmission.Status.VERIFIED),
            Decimal("0.00"),
        )
        pending_amount = contribution_totals.get(
            (ajo_round.pk, ContributionSubmission.Status.PENDING),
            Decimal("0.00"),
        )
        outstanding_amount = max(
            expected_amount - verified_amount,
            Decimal("0.00"),
        )

        summaries[ajo_round.pk] = {
            "round": ajo_round,
            "participant_count": participant_count,
            "expected_amount": expected_amount,
            "verified_amount": verified_amount,
            "pending_amount": pending_amount,
            "outstanding_amount": outstanding_amount,
            "is_fully_funded": verified_amount >= expected_amount,
        }

    return summaries


def get_round_funding_summary(*, round_id):
    """Return the existing single-round funding summary interface."""
    ajo_round = (
        AjoRound.objects
        .select_related("cycle")
        .filter(pk=round_id)
        .first()
    )

    if not ajo_round:
        raise ValidationError("The selected payout round does not exist.")

    return get_round_funding_summaries(rounds=[ajo_round])[ajo_round.pk]

@transaction.atomic
def record_payout(
    *,
    round_id,
    actor,
    amount,
    transfer_reference,
    payout_date,
    evidence=None,
):
    """
    Record a full payout after the entire round contribution pool
    has been verified.

    Only the group owner can record a payout.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    round_reference = (
        AjoRound.objects
        .filter(pk=round_id)
        .values("cycle_id")
        .first()
    )

    if not round_reference:
        raise ValidationError("The selected payout round does not exist.")

    cycle_reference = (
        AjoCycle.objects
        .filter(pk=round_reference["cycle_id"])
        .values("group_id")
        .first()
    )

    if not cycle_reference:
        raise ValidationError("The selected cycle does not exist.")

    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=cycle_reference["group_id"])
        .first()
    )

    if not group:
        raise ValidationError("The selected group does not exist.")

    if group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can record a payout."
        )

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(
            pk=round_reference["cycle_id"],
            group=group,
        )
        .first()
    )

    if not cycle:
        raise ValidationError("The selected cycle does not exist.")

    ajo_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            pk=round_id,
            cycle=cycle,
        )
        .first()
    )

    if not ajo_round:
        raise ValidationError("The selected payout round does not exist.")

    if ajo_round.record_source != AjoRound.RecordSource.PLATFORM:
        raise ValidationError(
            "Live payouts cannot be recorded against historical rounds."
        )

    if ajo_round.status not in [
        AjoRound.Status.ACTIVE,
        AjoRound.Status.COMPLETED,
    ]:
        raise ValidationError(
            "Payouts can only be recorded for active or completed rounds."
        )

    # Check the most recent payout attempt for this round.
    latest_payout = (
        Payout.objects
        .select_for_update()
        .filter(ajo_round=ajo_round)
        .order_by("-recorded_at", "-pk")
        .first()
    )

    if latest_payout:
        if latest_payout.status == Payout.Status.AWAITING_CONFIRMATION:
            raise ValidationError(
                "This round already has a payout awaiting recipient confirmation."
            )

        if latest_payout.status == Payout.Status.CONFIRMED:
            raise ValidationError(
                "This round's payout has already been confirmed. "
                "No further payout attempt is allowed."
            )

        if latest_payout.status == Payout.Status.DISPUTED:
            raise ValidationError(
                "Resolve the payout dispute as failed or reversed before recording a replacement."
            )

        if latest_payout.status not in {
            Payout.Status.FAILED,
            Payout.Status.REVERSED,
        }:
            raise ValidationError(
                "A replacement payout can only be recorded after a failed or reversed transfer."
            )

    try:
        amount = Decimal(str(amount))
    except (TypeError, ValueError, ArithmeticError):
        raise ValidationError("Enter a valid payout amount.")

    if not amount.is_finite() or amount <= Decimal("0"):
        raise ValidationError(
            "The payout amount must be greater than zero."
        )

    transfer_reference = (transfer_reference or "").strip()

    if not transfer_reference:
        raise ValidationError(
            "A transfer reference is required."
        )

    duplicate_transfer_reference = Payout.objects.filter(
        ajo_round__cycle__group=group,
        transfer_reference__iexact=transfer_reference,
    ).exists()
    if duplicate_transfer_reference:
        raise ValidationError(
            "This transfer reference has already been used for a payout in this group."
        )

    if (
        not isinstance(payout_date, date)
        or isinstance(payout_date, datetime)
    ):
        raise ValidationError("A valid payout date is required.")

    if payout_date > timezone.localdate():
        raise ValidationError(
            "The payout date cannot be in the future."
        )

    funding = get_round_funding_summary(
        round_id=ajo_round.id,
    )

    if not funding["is_fully_funded"]:
        raise ValidationError(
            "This round is not fully funded. "
            f"Outstanding amount: "
            f"₦{funding['outstanding_amount']:,.2f}."
        )

    if amount != funding["expected_amount"]:
        raise ValidationError(
            "The payout amount must equal the full expected contribution pool "
            f"of ₦{funding['expected_amount']:,.2f}."
        )

    payout = Payout(
        ajo_round=ajo_round,
        amount=amount,
        transfer_reference=transfer_reference,
        payout_date=payout_date,
        evidence=evidence,
        recorded_by=actor,
        status=Payout.Status.AWAITING_CONFIRMATION,
    )

    payout.full_clean()
    payout.save()

    create_group_notification(
        group=group,
        recipient=ajo_round.participant.membership.user,
        actor=actor,
        notification_type="payout_recorded",
        title="Your Ajo payout has been recorded",
        message=(
            f"The owner has recorded a payout of ₦{amount:,.2f} "
            f"for Round {ajo_round.round_number} in {group.name}. "
            "Please confirm receipt or report a problem."
        ),
    )

    return payout

@transaction.atomic
def advance_round(*, cycle_id, actor):
    """
    Advance a cycle to its next scheduled round.

    Payout settlement is deliberately independent of round progression.
    An outstanding payout does not prevent the next round from starting.
    """

    if not actor or not actor.is_authenticated:
        raise ValidationError("Authentication is required.")

    cycle_reference = (
        AjoCycle.objects
        .filter(pk=cycle_id)
        .values("group_id")
        .first()
    )

    if not cycle_reference:
        raise ValidationError("The selected cycle does not exist.")

    group = (
        AjoGroup.objects
        .select_for_update()
        .filter(pk=cycle_reference["group_id"])
        .first()
    )

    if not group:
        raise ValidationError("The selected group does not exist.")

    if group.owner_id != actor.pk:
        raise ValidationError(
            "Only the group owner can advance a cycle."
        )

    cycle = (
        AjoCycle.objects
        .select_for_update()
        .filter(pk=cycle_id, group=group)
        .first()
    )

    if not cycle:
        raise ValidationError("The selected cycle does not exist.")

    if cycle.status != AjoCycle.Status.ACTIVE:
        raise ValidationError(
            "Only an active cycle can advance."
        )

    current_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            cycle=cycle,
            status=AjoRound.Status.ACTIVE,
            record_source=AjoRound.RecordSource.PLATFORM,
        )
        .first()
    )

    if not current_round:
        raise ValidationError(
            "There is no active platform-managed round to advance."
        )

    next_round = (
        AjoRound.objects
        .select_for_update()
        .filter(
            cycle=cycle,
            round_number__gt=current_round.round_number,
            status=AjoRound.Status.UPCOMING,
            record_source=AjoRound.RecordSource.PLATFORM,
        )
        .order_by("round_number")
        .first()
    )

    if next_round:
        if (
            next_round.scheduled_date
            and next_round.scheduled_date > timezone.localdate()
        ):
            raise ValidationError(
                "The next round's scheduled date has not arrived."
            )

    funding = get_round_funding_summary(
        round_id=current_round.id,
    )

    current_round.status = AjoRound.Status.COMPLETED

    # Outstanding contributions remain acceptable after advancement.
    current_round.contributions_open = not funding["is_fully_funded"]

    current_round.save(update_fields=[
        "status",
        "contributions_open",
        "updated_at",
    ])

    if next_round:
        next_round.status = AjoRound.Status.ACTIVE
        next_round.save(update_fields=[
            "status",
            "updated_at",
        ])

        notify_cycle_participants(
            cycle=cycle,
            actor=actor,
            notification_type=GroupNotification.NotificationType.ROUND_ACTIVATED,
            title=f"Round {next_round.round_number} is now active",
            message=(
                f"Round {next_round.round_number} of {cycle.group.name} is now active. "
                f"{next_round.participant.membership.user.full_name or next_round.participant.membership.user.email} "
                "is the scheduled payout recipient."
            ),
        )

        return next_round

    # All scheduled rounds have now been activated and completed.
    # Outstanding collections and payouts remain independently trackable.
    cycle.status = AjoCycle.Status.COMPLETED
    cycle.save(update_fields=[
        "status",
        "updated_at",
    ])

    notify_cycle_participants(
        cycle=cycle,
        actor=actor,
        notification_type=GroupNotification.NotificationType.CYCLE_COMPLETED,
        title="Ajo cycle completed",
        message=(
            f"All scheduled rounds in {cycle.group.name} Cycle "
            f"{cycle.cycle_number} have been completed."
        ),
    )

    return None