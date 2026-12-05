from django.shortcuts import render, redirect, get_object_or_404
from accounts.models import AjoOwnerAccessRequest
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from django.urls import reverse
from django.views.decorators.http import require_POST
from .forms import (
    AjoGroupForm,
    AjoCycleForm,
    AjoGroupCreationForm,
    ActivateNewCycleForm,
    GroupPaymentDetailsForm,
    ContributionSubmissionForm,
    ContributionRejectionForm,
    PayoutRecordForm,
    PayoutDisputeResolutionForm,
    ExistingAjoParticipantsForm,
    HistoricalImportSetupForm,
    HistoricalPayoutForm,
    HistoricalReviewForm,
    HistoricalContributionForm,
    HistoricalDisputeResolutionForm,
)

from .models import (
    AjoGroup,
    GroupMembership,
    GroupMembershipHistory,
    AjoCycle,
    CycleParticipant,
    GroupPaymentDetails,
    GroupNotification,
    ContributionSubmission,
    ContributionReviewEvent,
    AjoRound,
    Payout,
    HistoricalImportBatch,
    HistoricalRecordReview,
    HistoricalPayout,
    HistoricalContribution,
    GroupPaymentDetailsHistory
)
from django.db.models.deletion import ProtectedError
from .services import (
    activate_new_cycle,
    advance_round,
    create_historical_import_batch,
    create_historical_rounds,
    finalize_historical_import,
    record_historical_payout,
    create_historical_contribution,
    update_historical_payout,
    update_historical_contribution,
    request_historical_record_review,
    submit_historical_record_review,
    resolve_historical_record_dispute,
    update_group_payment_details,
    create_group_notification,
    notify_cycle_participants,
    submit_contribution,
    verify_contribution_submission,
    reject_contribution_submission,
    get_round_funding_summary,
    get_round_funding_summaries,
    record_payout,
    confirm_payout,
    dispute_payout,
    resolve_payout_dispute,
)
from django.db.models import Count, Q, Sum, Max, Exists, OuterRef, Prefetch
import random
import logging
from django.core.exceptions import ValidationError
from .services import activate_new_cycle, update_group_payment_details, create_group_notification,notify_cycle_participants, submit_contribution
from django.http import JsonResponse, Http404, FileResponse
from .reports import build_group_report

logger = logging.getLogger(__name__)


@login_required
@require_POST
def leave_group(request, group_id):
    """Allow a member to leave while no cycle is active or paused."""
    with transaction.atomic():
        group = get_object_or_404(AjoGroup.objects.select_for_update(), pk=group_id)
        membership = get_object_or_404(
            GroupMembership.objects.select_for_update(),
            group=group,
            user=request.user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        locked_cycles = group.cycles.select_for_update().filter(
            status__in=[
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
            ]
        )
        if locked_cycles.exists():
            messages.error(
                request,
                "You cannot leave while a cycle is active or paused.",
            )
            return redirect("groups:group_workspace", group_id=group.id)

        affected_ids = list(
            CycleParticipant.objects.filter(
                membership=membership,
                cycle__group=group,
                cycle__status__in=[AjoCycle.Status.DRAFT, AjoCycle.Status.SETUP, AjoCycle.Status.READY],
                status=CycleParticipant.Status.ACTIVE,
            ).values_list("cycle_id", flat=True)
        )
        CycleParticipant.objects.filter(
            membership=membership,
            cycle_id__in=affected_ids,
            status=CycleParticipant.Status.ACTIVE,
        ).update(status=CycleParticipant.Status.WITHDRAWN, payout_position=None)

        for cycle in AjoCycle.objects.select_for_update().filter(id__in=affected_ids):
            CycleParticipant.objects.filter(
                cycle=cycle,
                status=CycleParticipant.Status.ACTIVE,
            ).update(payout_position=None)
            cycle.status = AjoCycle.Status.SETUP
            cycle.rotation_confirmed_at = None
            cycle.rotation_confirmed_by = None
            cycle.save(update_fields=[
                "status", "rotation_confirmed_at",
                "rotation_confirmed_by", "updated_at",
            ])

        membership.status = GroupMembership.Status.REMOVED
        membership.removed_by = None
        membership.removed_at = timezone.now()
        membership.removal_reason = "Left group voluntarily"
        membership.save(update_fields=[
            "status", "removed_by", "removed_at", "removal_reason",
        ])
        GroupMembershipHistory.objects.create(
            membership=membership,
            event_type=GroupMembershipHistory.EventType.REMOVED,
            performed_by=request.user,
            reason="Left group voluntarily",
        )

    messages.success(request, f"You have left {group.name}.")
    return redirect("groups:my_groups")

@login_required
def create_group(request):
    has_owner_access = (
        request.user.is_superuser
        or AjoOwnerAccessRequest.objects.filter(
            user=request.user,
            status=AjoOwnerAccessRequest.Status.APPROVED,
        ).exists()
    )
    if not has_owner_access:
        messages.info(
            request,
            "You need approved owner access before you can create an Ajo group.",
        )
        return redirect("accounts:owner_access_request")

    if request.method == "POST":
        form = AjoGroupCreationForm(request.POST)

        if form.is_valid():

            with transaction.atomic():

                # Create the group.
                group = form.save(commit=False)
                group.owner = request.user
                group.owner_participates_by_default = (
                    form.cleaned_data["owner_participates"]
                )
                group.save()

                # Add the owner as an approved group member.
                owner_membership = GroupMembership.objects.create(
                    group=group,
                    user=request.user,
                    role=GroupMembership.Role.OWNER,
                    status=GroupMembership.Status.APPROVED,
                    reviewed_by=request.user,
                    reviewed_at=timezone.now(),
                )

                # Create the first cycle using the selected onboarding type.
                cycle = AjoCycle.objects.create(
                    group=group,
                    cycle_number=1,
                    onboarding_type=form.cleaned_data["onboarding_type"],
                    contribution_amount=group.contribution_amount,
                    frequency=group.frequency,
                    payout_method=group.payout_method,
                    start_date=group.start_date,
                    status=AjoCycle.Status.DRAFT,
                )

                # The owner participates only when they explicitly opt in.
                if form.cleaned_data.get("owner_participates"):
                    CycleParticipant.objects.create(
                        cycle=cycle,
                        membership=owner_membership,
                        status=CycleParticipant.Status.ACTIVE,
                    )

            if cycle.onboarding_type == AjoCycle.OnboardingType.EXISTING:
                messages.success(
                    request,
                    "Your existing Ajo group has been created. Next, we'll set up its existing arrangement."
                )
            else:
                messages.success(
                    request,
                    "Your new Ajo group and first cycle have been created successfully."
                )

            return redirect("groups:group_workspace", group_id=group.id)

    else:
        form = AjoGroupCreationForm()

    return render(
        request,
        "groups/create_group.html",
        {"form": form}
    )

@login_required
def my_groups(request):

    attention_filter = Q(
        group__notifications__recipient=request.user,
        group__notifications__is_read=False,
    )
    memberships = (
        GroupMembership.objects
        .filter(user=request.user)
        .select_related("group")
        .annotate(
            unread_notification_count=Count(
                "group__notifications",
                filter=attention_filter,
                distinct=True,
            ),
            latest_notification_at=Max(
                "group__notifications__created_at",
                filter=Q(group__notifications__recipient=request.user),
            ),
            can_leave_group=~Exists(
                AjoCycle.objects.filter(
                    group_id=OuterRef("group_id"),
                    status__in=[
                        AjoCycle.Status.ACTIVE,
                        AjoCycle.Status.PAUSED,
                    ],
                )
            ),
            can_delete_group=(
                ~Exists(
                    AjoCycle.objects.filter(
                        group_id=OuterRef("group_id"),
                        status__in=[
                            AjoCycle.Status.ACTIVE,
                            AjoCycle.Status.PAUSED,
                            AjoCycle.Status.COMPLETED,
                        ],
                    )
                )
                & ~Exists(
                    AjoRound.objects.filter(
                        cycle__group_id=OuterRef("group_id"),
                    )
                )
                & ~Exists(
                    HistoricalImportBatch.objects.filter(
                        cycle__group_id=OuterRef("group_id"),
                    )
                )
            ),
        )
        .order_by(
            "-unread_notification_count",
            "-group__updated_at",
            "-joined_at",
        )
    )

    return render(
        request,
        "groups/my_groups.html",
        {"memberships": memberships}
    )


@login_required
def group_workspace(request, group_id):
    group = get_object_or_404(AjoGroup, pk=group_id)

    membership = get_object_or_404(
        GroupMembership.objects.select_related("group", "user"),
        group=group,
        user=request.user,
        status=GroupMembership.Status.APPROVED,
    )

    is_owner = membership.role == GroupMembership.Role.OWNER

    # ---------------------------------------------------------
    # MEMBERSHIP DATA
    # ---------------------------------------------------------
    approved_members = (
        group.memberships
        .filter(status=GroupMembership.Status.APPROVED)
        .select_related("user")
    )

    pending_members = group.memberships.none()
    rejected_members = group.memberships.none()
    removed_members = group.memberships.none()
    membership_history = GroupMembershipHistory.objects.none()

    if is_owner:
        pending_members = (
            group.memberships
            .filter(
                role=GroupMembership.Role.MEMBER,
                status=GroupMembership.Status.PENDING,
            )
            .select_related("user")
        )

        rejected_members = (
            group.memberships
            .filter(
                role=GroupMembership.Role.MEMBER,
                status=GroupMembership.Status.REJECTED,
            )
            .select_related("user", "reviewed_by")
        )

        removed_members = (
            group.memberships
            .filter(
                role=GroupMembership.Role.MEMBER,
                status=GroupMembership.Status.REMOVED,
            )
            .select_related("user", "removed_by")
        )

        membership_history = (
            GroupMembershipHistory.objects
            .filter(membership__group=group)
            .select_related("membership__user", "performed_by")
        )

    approved_member_count = approved_members.count()
    pending_member_count = pending_members.count()

    # ---------------------------------------------------------
    # CYCLE DATA
    # ---------------------------------------------------------
    cycles = group.cycles.all()

    if not is_owner:
        cycles = cycles.filter(
            participants__membership=membership,
            participants__status=CycleParticipant.Status.ACTIVE,
        )

    cycles = (
        cycles
        .annotate(
            active_participant_count=Count(
                "participants",
                filter=Q(
                    participants__status=CycleParticipant.Status.ACTIVE
                ),
                distinct=True,
            )
        )
        .prefetch_related(
            "participants__membership__user",
            "rounds__participant__membership__user",
            "rounds__historical_payouts",
        )
        .order_by("-cycle_number")
        .distinct()
    )

    latest_cycle = cycles.first()

    # ---------------------------------------------------------
    # WORKSPACE TABS
    # ---------------------------------------------------------
    active_tab = request.GET.get("tab", "overview")

    allowed_tabs = {"overview", "cycles", "contributions", "payouts"}

    if is_owner:
        allowed_tabs.update({"members", "settings"})

    if active_tab not in allowed_tabs:
        active_tab = "overview"

    # Opening the Contributions tab means the user has seen the current
    # contribution activity for this group. Clear only contribution-related
    # notifications for this recipient and group; leave all other alerts alone.
    if active_tab == "contributions":
        contribution_notification_types = [
            GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED,
            GroupNotification.NotificationType.CONTRIBUTION_VERIFIED,
            GroupNotification.NotificationType.CONTRIBUTION_REJECTED,
            GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED,
        ]
        GroupNotification.objects.filter(
            group=group,
            recipient=request.user,
            is_read=False,
            notification_type__in=contribution_notification_types,
        ).update(
            is_read=True,
            read_at=timezone.now(),
        )

    unread_group_notifications = GroupNotification.objects.filter(
        group=group, recipient=request.user, is_read=False,
    )
    unread_types = list(unread_group_notifications.values_list("notification_type", flat=True))
    member_attention_count = sum(1 for item in unread_types if item == GroupNotification.NotificationType.MEMBERSHIP_REQUESTED)
    cycle_attention_types = {
        GroupNotification.NotificationType.CYCLE_CREATED,
        GroupNotification.NotificationType.ROTATION_CONFIRMED,
        GroupNotification.NotificationType.CYCLE_ACTIVATED,
        GroupNotification.NotificationType.ROUND_ACTIVATED,
        GroupNotification.NotificationType.HISTORICAL_REVIEW_REQUESTED,
        GroupNotification.NotificationType.CYCLE_COMPLETED,
    }
    cycle_attention_types.discard(GroupNotification.NotificationType.ROUND_ACTIVATED)
    cycle_attention_count = sum(1 for item in unread_types if item in cycle_attention_types)
    payout_attention_types = {
        GroupNotification.NotificationType.ROUND_ACTIVATED,
        GroupNotification.NotificationType.PAYOUT_RECORDED,
        GroupNotification.NotificationType.PAYOUT_CONFIRMED,
        GroupNotification.NotificationType.PAYOUT_DISPUTED,
        GroupNotification.NotificationType.PAYOUT_FAILED,
        GroupNotification.NotificationType.PAYOUT_REVERSED,
    }
    payout_attention_count = sum(
        1 for item in unread_types if item in payout_attention_types
    )
    contribution_attention_types = {
        GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED,
        GroupNotification.NotificationType.CONTRIBUTION_VERIFIED,
        GroupNotification.NotificationType.CONTRIBUTION_REJECTED,
        GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED,
    }
    contribution_attention_count = sum(1 for item in unread_types if item in contribution_attention_types)
    tab_notification_counts = {
        "members": member_attention_count,
        "cycles": cycle_attention_count,
        "contributions": contribution_attention_count,
        "payouts": payout_attention_count,
    }

    workspace_tabs = [
        {"id": "overview", "label": "Overview"},
        {"id": "cycles", "label": "Cycles", "count": cycle_attention_count},
        {"id": "contributions", "label": "Contributions", "count": contribution_attention_count},
        {"id": "payouts", "label": "Payouts", "count": payout_attention_count},
    ]

    if is_owner:
        workspace_tabs.insert(
            1,
            {
                "id": "members",
                "label": "Members",
                "count": max(pending_member_count, member_attention_count),
            },
        )

        workspace_tabs.append(
            {"id": "settings", "label": "Settings"}
        )

    # ---------------------------------------------------------
    # PAYMENT DETAILS
    # ---------------------------------------------------------
    payment_details = (
        GroupPaymentDetails.objects
        .filter(group=group)
        .first()
    )

    # ---------------------------------------------------------
    # CONTRIBUTION WORKSPACE DATA
    # ---------------------------------------------------------
    contribution_form = None
    active_contribution_cycle = None
    active_contribution_round = None
    current_participant = None

    contribution_submissions = ContributionSubmission.objects.none()
    pending_submissions = ContributionSubmission.objects.none()
    current_round_submissions = ContributionSubmission.objects.none()

    verified_total = 0
    pending_total = 0
    rejected_total = 0
    outstanding = 0
    contribution_pending_count = 0

    if active_tab == "contributions":

        # Find the cycle in which this user participates.
        active_contribution_cycle = (
            AjoCycle.objects
            .filter(
                group=group,
                status=AjoCycle.Status.ACTIVE,
                participants__membership=membership,
                participants__status=CycleParticipant.Status.ACTIVE,
            )
            .order_by("-cycle_number")
            .first()
        )

        if active_contribution_cycle:
            current_participant = get_object_or_404(
                CycleParticipant,
                cycle=active_contribution_cycle,
                membership=membership,
                status=CycleParticipant.Status.ACTIVE,
            )

            active_contribution_round = (
                AjoRound.objects
                .filter(
                    cycle=active_contribution_cycle,
                    status=AjoRound.Status.ACTIVE,
                )
                .first()
            )

        # Owners see group-wide records. Members see only their own.
        if is_owner:
            contribution_submissions = (
                ContributionSubmission.objects
                .filter(ajo_round__cycle__group=group)
            )
        else:
            contribution_submissions = (
                ContributionSubmission.objects
                .filter(
                    ajo_round__cycle__group=group,
                    participant__membership=membership,
                )
            )

        contribution_submissions = (
            contribution_submissions
            .select_related(
                "ajo_round__cycle",
                "participant__membership__user",
                "reviewed_by",
            )
            .prefetch_related("review_events")
            .order_by("-submitted_at")
        )

        if is_owner:
            pending_submissions = contribution_submissions.filter(
                status=ContributionSubmission.Status.PENDING
            )

            totals = contribution_submissions.aggregate(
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

            verified_total = totals["verified"] or 0
            pending_total = totals["pending"] or 0
            rejected_total = totals["rejected"] or 0
            contribution_pending_count = pending_submissions.count()

        if current_participant and active_contribution_round:
            current_round_submissions = contribution_submissions.filter(
                ajo_round=active_contribution_round,
                participant=current_participant,
            )

            round_totals = current_round_submissions.aggregate(
                verified=Sum(
                    "amount",
                    filter=Q(status=ContributionSubmission.Status.VERIFIED),
                ),
                pending=Sum(
                    "amount",
                    filter=Q(status=ContributionSubmission.Status.PENDING),
                ),
            )

            round_verified = round_totals["verified"] or 0
            round_pending = round_totals["pending"] or 0

            outstanding = max(
                active_contribution_cycle.contribution_amount
                - round_verified
                - round_pending,
                0,
            )

            if not is_owner:
                verified_total = round_verified
                pending_total = round_pending

            if payment_details:
                contribution_form = ContributionSubmissionForm()
    # ---------------------------------------------------------
    # CONTRIBUTION SUBMISSION
    # ---------------------------------------------------------
    active_tab = request.GET.get("tab", "overview")

    if (
        request.method == "POST"
        and request.POST.get("workspace_action") == "submit_contribution"
    ):
        active_tab = "contributions"
        if is_owner and not current_participant:
            messages.error(
                request,
                "You must participate in an active cycle before submitting a contribution.",
            )
            return redirect(
                f"{reverse('groups:group_workspace', args=[group.id])}?tab=contributions"
            )

        if (
            not active_contribution_cycle
            or not active_contribution_round
            or not current_participant
            or not payment_details
        ):
            messages.error(
                request,
                "There is no active contribution round available for you.",
            )
            return redirect(
                f"{reverse('groups:group_workspace', args=[group.id])}?tab=contributions"
            )

        contribution_form = ContributionSubmissionForm(
            request.POST,
            request.FILES,
        )

        if contribution_form.is_valid():
            try:
                submission = submit_contribution(
                    round_id=active_contribution_round.id,
                    participant_id=current_participant.id,
                    actor=request.user,
                    amount=contribution_form.cleaned_data["amount"],
                    payment_reference=contribution_form.cleaned_data["payment_reference"],
                    evidence=contribution_form.cleaned_data.get("evidence"),
                )

            except ValidationError as error:
                for error_message in error.messages:
                    contribution_form.add_error(None, error_message)

            else:
                if group.owner_id != request.user.id:
                    create_group_notification(
                        group=group,
                        recipient=group.owner,
                        actor=request.user,
                        notification_type=(
                            GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED
                        ),
                        title="New contribution submitted",
                        message=(
                            f"{request.user.full_name} submitted "
                            f"₦{submission.amount:,.2f} for "
                            f"Round {active_contribution_round.round_number}."
                        ),
                    )

                messages.success(
                    request,
                    "Your contribution has been submitted and is awaiting verification.",
                )

                return redirect(
                    f"{reverse('groups:group_workspace', args=[group.id])}?tab=contributions"
                )
    # ---------------------------------------------------------
    # PAYOUT WORKSPACE DATA
    # ---------------------------------------------------------
    payout_rounds = AjoRound.objects.none()
    payout_summaries = []

    if active_tab == "payouts":

        payout_rounds = AjoRound.objects.filter(
            cycle__group=group,
            record_source=AjoRound.RecordSource.PLATFORM,
        )

        if not is_owner:
            payout_rounds = payout_rounds.filter(
                cycle__participants__membership=membership,
                cycle__participants__status=CycleParticipant.Status.ACTIVE,
            )

        payout_rounds = list(
            payout_rounds
            .select_related(
                "cycle",
                "participant__membership__user",
            )
            .prefetch_related(
                Prefetch(
                    "payout_attempts",
                    queryset=(
                        Payout.objects
                        .order_by("-recorded_at", "-pk")
                        .prefetch_related("review_events")
                    ),
                )
            )
            .order_by("-cycle__cycle_number", "round_number")
        )
        funding_summaries = get_round_funding_summaries(
            rounds=payout_rounds,
        )

        for ajo_round in payout_rounds:
            funding = funding_summaries[ajo_round.id]
            payout_attempts = list(ajo_round.payout_attempts.all())

            latest_payout = payout_attempts[0] if payout_attempts else None

            if latest_payout:
                payout_status = latest_payout.status
            elif funding["is_fully_funded"]:
                payout_status = "ready"
            else:
                payout_status = "awaiting_funds"

            payout_summaries.append({
                "round": ajo_round,
                "funding": funding,
                "payout": latest_payout,
                "payout_attempts": payout_attempts,
                "payout_status": payout_status,
            })
    # ---------------------------------------------------------
    # SETTINGS FORMS
    # ---------------------------------------------------------
    form = None
    payment_details_form = None

    if is_owner:
        # Update the owner's participation preference.
        if (
            request.method == "POST"
            and request.POST.get("workspace_action") == "update_owner_participation"
        ):
            participates = request.POST.get("owner_participates") == "on"
            current_cycle_updated = False

            with transaction.atomic():
                locked_group = AjoGroup.objects.select_for_update().get(
                    pk=group.pk,
                    owner=request.user,
                )

                locked_group.owner_participates_by_default = participates
                locked_group.save(
                    update_fields=["owner_participates_by_default"]
                )

                current_cycle = (
                    AjoCycle.objects
                    .select_for_update()
                    .filter(group=locked_group)
                    .exclude(
                        status__in=[
                            AjoCycle.Status.COMPLETED,
                            AjoCycle.Status.CANCELLED,
                        ]
                    )
                    .order_by("-cycle_number")
                    .first()
                )

                # Only change participation while the cycle is still editable.
                if (
                    current_cycle
                    and current_cycle.status in [
                        AjoCycle.Status.DRAFT,
                        AjoCycle.Status.SETUP,
                    ]
                    and not current_cycle.rotation_confirmed_at
                    and not current_cycle.rounds.exists()
                ):
                    owner_membership = GroupMembership.objects.get(
                        group=locked_group,
                        user=request.user,
                        role=GroupMembership.Role.OWNER,
                        status=GroupMembership.Status.APPROVED,
                    )

                    participant = (
                        CycleParticipant.objects
                        .select_for_update()
                        .filter(
                            cycle=current_cycle,
                            membership=owner_membership,
                        )
                        .first()
                    )
                    participation_changed = False
                    if participates:
                        if participant:
                            if participant.status != CycleParticipant.Status.ACTIVE:
                                participant.status = CycleParticipant.Status.ACTIVE
                                participant.payout_position = None
                                participant.save(update_fields=[
                                    "status",
                                    "payout_position",
                                ])
                                participation_changed = True
                        else:
                            CycleParticipant.objects.create(
                                cycle=current_cycle,
                                membership=owner_membership,
                                status=CycleParticipant.Status.ACTIVE,
                            )
                            participation_changed = True

                    elif participant and participant.status != CycleParticipant.Status.WITHDRAWN:
                        participant.status = CycleParticipant.Status.WITHDRAWN
                        participant.payout_position = None
                        participant.save(update_fields=[
                            "status",
                            "payout_position",
                        ])
                        participation_changed = True

                    # A changed participant list requires a fresh rotation.
                    if participation_changed:
                        CycleParticipant.objects.filter(
                            cycle=current_cycle,
                            status=CycleParticipant.Status.ACTIVE,
                        ).update(payout_position=None)

                    current_cycle_updated = participation_changed

            if current_cycle_updated:
                messages.success(
                    request,
                    "Your preference has been saved. The current cycle's "
                    "payout order must be reviewed again before confirmation.",
                )
            else:
                messages.success(
                    request,
                    "Your participation preference has been saved for future cycles. "
                    "The existing cycle arrangement has not been changed.",
                )

            return redirect(
                f"{reverse('groups:group_workspace', args=[group.id])}?tab=settings"
            )
        # Update ordinary group settings.
        elif (
            request.method == "POST"
            and request.POST.get("workspace_action") == "update_settings"
        ):
            active_tab = "settings"

            if group.status not in [
                AjoGroup.Status.DRAFT,
                AjoGroup.Status.OPEN,
            ]:
                messages.error(
                    request,
                    "This group can no longer be edited.",
                )
                return redirect(
                    f"{reverse('groups:group_workspace', args=[group.id])}?tab=settings"
                )

            form = AjoGroupForm(
                request.POST,
                instance=group,
            )

            if form.is_valid():
                form.save()

                messages.success(
                    request,
                    "Your Ajo group has been updated.",
                )

                return redirect(
                    f"{reverse('groups:group_workspace', args=[group.id])}?tab=settings"
                )

            payment_details_form = GroupPaymentDetailsForm(
                user=request.user,
                initial={
                    "bank_name": payment_details.bank_name,
                    "account_name": payment_details.account_name,
                    "account_number": payment_details.account_number,
                } if payment_details else None
            )

        # Update the group's contribution bank account.
        elif (
            request.method == "POST"
            and request.POST.get("workspace_action") == "update_payment_details"
        ):
            active_tab = "settings"

            payment_details_form = GroupPaymentDetailsForm(
                request.POST,
                user=request.user,
            )

            if payment_details_form.is_valid():
                try:
                    payment_details = update_group_payment_details(
                        group_id=group.id,
                        actor=request.user,
                        bank_name=payment_details_form.cleaned_data["bank_name"],
                        account_name=payment_details_form.cleaned_data["account_name"],
                        account_number=payment_details_form.cleaned_data["account_number"],
                        reason=payment_details_form.cleaned_data["reason"],
                    )

                except ValidationError as error:
                    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                        return JsonResponse({
                            "success": False,
                            "message": "We couldn't update the payment details.",
                            "errors": payment_details_form.errors.get_json_data(),
                            "service_errors": error.messages,
                        }, status=400)

                    for error_message in error.messages:
                        payment_details_form.add_error(None, error_message)

                else:
                    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                        return JsonResponse({
                            "success": True,
                            "message": "Payment details updated successfully. Approved group members have been notified.",
                            "payment_details": {
                                "bank_name": payment_details.bank_name,
                                "account_name": payment_details.account_name,
                                "account_number": (
                                    "******" + payment_details.account_number[-4:]
                                ),
                                "version": payment_details.version,
                            },
                        })

                    return redirect(
                        f"{reverse('groups:group_workspace', args=[group.id])}"
                        "?tab=settings&payment_details=updated"
                    )

            else:
                if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                    return JsonResponse({
                        "success": False,
                        "message": "Please correct the highlighted fields.",
                        "errors": payment_details_form.errors.get_json_data(),
                    }, status=400)

            form = AjoGroupForm(instance=group)

        # Initial forms when opening Settings.
        elif active_tab == "settings":
            form = AjoGroupForm(instance=group)

            payment_details_form = GroupPaymentDetailsForm(
                user=request.user,
                initial={
                    "bank_name": payment_details.bank_name,
                    "account_name": payment_details.account_name,
                    "account_number": payment_details.account_number,
                } if payment_details else None
            )

    can_delete_group = (
        is_owner
        and not group.cycles.filter(
            status__in=[
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
            ]
        ).exists()
        and not AjoRound.objects.filter(cycle__group=group).exists()
        and not HistoricalImportBatch.objects.filter(cycle__group=group).exists()
    )

    context = {
        "group": group,
        "can_delete_group": can_delete_group,
        "membership": membership,
        "is_owner": is_owner,
        "approved_members": approved_members,
        "pending_members": pending_members,
        "rejected_members": rejected_members,
        "removed_members": removed_members,
        "membership_history": membership_history,
        "approved_member_count": approved_member_count,
        "pending_member_count": pending_member_count,
        "available_slots": max(
            group.max_members - approved_member_count,
            0,
        ),
        "cycles": cycles,
        "latest_cycle": latest_cycle,
        "active_tab": active_tab,
        "workspace_tabs": workspace_tabs,
        "form": form,
        "payment_details": payment_details,
        "payment_details_form": payment_details_form,
        "contribution_form": contribution_form,
        "active_contribution_cycle": active_contribution_cycle,
        "active_contribution_round": active_contribution_round,
        "current_participant": current_participant,
        "contribution_submissions": contribution_submissions,
        "pending_submissions": pending_submissions,
        "contribution_pending_count": contribution_pending_count,
        "verified_total": verified_total,
        "pending_total": pending_total,
        "rejected_total": rejected_total,
        "outstanding": outstanding,
        "payout_summaries": payout_summaries,
        "tab_notification_counts": tab_notification_counts,
        "can_leave_group": (
            not is_owner
            and not group.cycles.filter(
                status__in=[
                    AjoCycle.Status.ACTIVE,
                    AjoCycle.Status.PAUSED,
                ]
            ).exists()
        ),
    }

    return render(
        request,
        "groups/group_overview.html",
        context,
    )


@login_required
def cycle_overview(request, group_id):

    group = get_object_or_404(
        AjoGroup,
        id=group_id
    )

    # Confirm that the user is an approved group member.
    membership = get_object_or_404(
        GroupMembership,
        group=group,
        user=request.user,
        status=GroupMembership.Status.APPROVED,
    )

    # Start with all cycles belonging to this group.
    cycles = group.cycles.all()

    # Ordinary members can only see cycles they participate in.
    if membership.role != GroupMembership.Role.OWNER:
        cycles = cycles.filter(
            participants__membership=membership,
            participants__status=CycleParticipant.Status.ACTIVE,
        )

    cycles = (
        cycles
        .annotate(
            active_participant_count=Count(
                "participants",
                filter=Q(
                    participants__status=CycleParticipant.Status.ACTIVE
                ),
                distinct=True,
            )
        )
        .prefetch_related(
            "participants__membership__user",
            "rounds__participant__membership__user",
            "rounds__historical_payouts",
        )
        .order_by("cycle_number")
    )
    latest_cycle = cycles.order_by("-cycle_number").first()
    payment_details = GroupPaymentDetails.objects.filter(group=group).first()
    approved_member_count = group.memberships.filter(
        status=GroupMembership.Status.APPROVED,
    ).count()
    return render(
        request,
        "groups/cycle_overview.html",
        {
            "group": group,
            "cycles": cycles,
            "membership": membership,
            "latest_cycle": latest_cycle,
            "payment_details": payment_details,
            "approved_member_count": approved_member_count,
        }
    )

@login_required
def edit_group(request, group_id):

    group = get_object_or_404(
        AjoGroup,
        id=group_id,
        owner=request.user
    )

    if group.status not in [
        AjoGroup.Status.DRAFT,
        AjoGroup.Status.OPEN,
    ]:
        messages.error(
            request,
            "This group can no longer be edited."
        )
        return redirect("groups:group_workspace", group_id=group.id)

    if request.method == "POST":
        form = AjoGroupForm(request.POST, instance=group)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "Your Ajo group has been updated."
            )

            return redirect("groups:group_workspace", group_id=group.id)

    else:
        form = AjoGroupForm(instance=group)

    return render(
        request,
        "groups/edit_group.html",
        {"form": form, "group": group}
    )


def invitation_detail(request, token):

    group = get_object_or_404(
        AjoGroup,
        invitation_token=token
    )

    invitation_available = False
    unavailable_message = ""

    if group.status == AjoGroup.Status.CLOSED:
        unavailable_message = (
            "This group is currently closed to new members."
        )

    elif not group.invitation_active:
        unavailable_message = (
            "The group owner has temporarily disabled this invitation link."
        )

    elif group.status == AjoGroup.Status.DRAFT:
        unavailable_message = (
            "This group has not been published yet. "
            "Please contact the group owner."
        )

    elif group.status != AjoGroup.Status.OPEN:
        unavailable_message = (
            "This group is currently not accepting new members."
        )

    else:
        invitation_available = True

    return render(
        request,
        "groups/invitation_detail.html",
        {
            "group": group,
            "invitation_available": invitation_available,
            "unavailable_message": unavailable_message,
        }
    )

@login_required
@require_POST
def toggle_invitation(request, group_id):

    group = get_object_or_404(
        AjoGroup,
        id=group_id,
        owner=request.user
    )

    if group.status not in [
        AjoGroup.Status.DRAFT,
        AjoGroup.Status.OPEN,
    ]:
        messages.error(
            request,
            "Invitation settings cannot be changed for this group."
        )
        return redirect("groups:group_workspace", group_id=group.id)

    group.invitation_active = not group.invitation_active
    group.save(update_fields=["invitation_active"])

    if group.invitation_active:
        messages.success(request, "Invitation link activated.")
    else:
        messages.success(request, "Invitation link deactivated.")

    return redirect("groups:group_workspace", group_id=group.id)

@login_required
@require_POST
def publish_group(request, group_id):

    group = get_object_or_404(
        AjoGroup,
        id=group_id,
        owner=request.user
    )

    if group.status != AjoGroup.Status.DRAFT:
        messages.error(
            request,
            "Only draft groups can be published."
        )
        return redirect("groups:group_workspace", group_id=group.id)

    with transaction.atomic():
        group.status = AjoGroup.Status.OPEN
        group.invitation_active = True
        group.save(
            update_fields=["status", "invitation_active", "updated_at"]
        )

    messages.success(
        request,
        f"{group.name} is now open for membership requests."
    )

    return redirect("groups:group_workspace", group_id=group.id)

@login_required
@require_POST
def close_group(request, group_id):

    group = get_object_or_404(
        AjoGroup,
        id=group_id,
        owner=request.user
    )

    if group.status != AjoGroup.Status.OPEN:
        messages.error(request, "Only open groups can be closed.")
        return redirect("groups:group_workspace", group_id=group.id)

    group.status = AjoGroup.Status.CLOSED
    group.invitation_active = False

    group.save(update_fields=[
        "status",
        "invitation_active",
        "updated_at",
    ])

    messages.success(request, "Your group has been closed.")

    return redirect("groups:group_workspace", group_id=group.id)

@login_required
@require_POST
def reopen_group(request, group_id):

    group = get_object_or_404(
        AjoGroup,
        id=group_id,
        owner=request.user
    )

    if group.status != AjoGroup.Status.CLOSED:
        messages.error(request, "Only closed groups can be reopened.")
        return redirect("groups:group_workspace", group_id=group.id)

    group.status = AjoGroup.Status.OPEN
    group.invitation_active = True

    group.save(update_fields=[
        "status",
        "invitation_active",
        "updated_at",
    ])

    messages.success(request, "Your group is open again.")

    return redirect("groups:group_workspace", group_id=group.id)


@login_required
@require_POST
def delete_group(request, group_id):
    group_url = reverse("groups:group_workspace", args=[group_id])

    try:
        with transaction.atomic():
            group = get_object_or_404(
                AjoGroup.objects.select_for_update(),
                id=group_id,
                owner=request.user,
            )

            cycles = list(
                AjoCycle.objects.select_for_update().filter(
                    group=group
                )
            )

            started_statuses = {
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
            }

            if any(cycle.status in started_statuses for cycle in cycles):
                messages.error(
                    request,
                    "This group cannot be deleted because a cycle has already started."
                )
                return redirect(group_url)

            cycle_ids = [cycle.id for cycle in cycles]

            if AjoRound.objects.filter(cycle_id__in=cycle_ids).exists():
                messages.error(
                    request,
                    "This group cannot be deleted because cycle rounds have already been created."
                )
                return redirect(group_url)

            if HistoricalImportBatch.objects.filter(
                cycle_id__in=cycle_ids
            ).exists():
                messages.error(
                    request,
                    "This group cannot be deleted because it contains historical import records."
                )
                return redirect(group_url)

            group_name = group.name

            CycleParticipant.objects.filter(
                cycle_id__in=cycle_ids
            ).delete()

            GroupPaymentDetailsHistory.objects.filter(
                group=group
            ).delete()

            group.delete()

        messages.success(
            request,
            f"{group_name} was deleted successfully."
        )
        return redirect("groups:my_groups")

    except ProtectedError:
        logger.warning(
            "Group deletion blocked by protected records (group_id=%s)",
            group_id,
        )

        messages.error(
            request,
            "This group cannot be deleted because it contains protected records or history."
        )
        return redirect(group_url)


@login_required
@require_POST
def request_to_join(request, token):

    with transaction.atomic():

        group = get_object_or_404(
    AjoGroup.objects.select_for_update(),
    invitation_token=token
)

        if group.status == AjoGroup.Status.CLOSED:
            messages.error(
                request,
                "This group is closed to new members."
            )
            return redirect("groups:invitation_detail", token=token)

        if not group.invitation_active:
            messages.error(
                request,
                "The group owner has disabled this invitation link."
            )
            return redirect("groups:invitation_detail", token=token)

        if group.status != AjoGroup.Status.OPEN:
            messages.error(
                request,
                "This group is not currently accepting membership requests."
            )
            return redirect("groups:invitation_detail", token=token)

        if group.owner_id == request.user.id:
            messages.error(
                request,
                "You already own this group."
            )
            return redirect(
                "groups:invitation_detail",
                token=token
            )

        membership = GroupMembership.objects.filter(
            group=group,
            user=request.user
        ).first()

        if membership:
            if membership.status == GroupMembership.Status.APPROVED:
                messages.info(request, "You are already a member.")

            elif membership.status == GroupMembership.Status.PENDING:
                messages.info(request, "Your request is already pending.")

            elif membership.status == GroupMembership.Status.REMOVED:
                messages.error(
                    request,
                    "You were previously removed from this group. Please contact the group owner."
                )

            else:
                approved_count = group.memberships.filter(
                    status=GroupMembership.Status.APPROVED
                ).count()

                if approved_count >= group.max_members:
                    messages.error(request, "This group is already full.")
                else:
                    membership.status = GroupMembership.Status.PENDING
                    membership.reviewed_by = None
                    membership.reviewed_at = None
                    membership.save(update_fields=[
                        "status",
                        "reviewed_by",
                        "reviewed_at",
                    ])
                    create_group_notification(
                        group=group,
                        recipient=group.owner,
                        actor=request.user,
                        notification_type=(
                            GroupNotification.NotificationType.MEMBERSHIP_REQUESTED
                        ),
                        title="New membership request",
                        message=(
                            f"{request.user.full_name} has requested to join "
                            f"{group.name}."
                        ),
                    )
                    messages.success(request, "Your new request has been submitted.")

        else:
            approved_count = group.memberships.filter(
                status=GroupMembership.Status.APPROVED
            ).count()

            if approved_count >= group.max_members:
                messages.error(request, "This group is already full.")
            else:
                membership = GroupMembership.objects.create(
                    group=group,
                    user=request.user,
                    role=GroupMembership.Role.MEMBER,
                    status=GroupMembership.Status.PENDING,
                )

                create_group_notification(
                    group=group,
                    recipient=group.owner,
                    actor=request.user,
                    notification_type=(
                        GroupNotification.NotificationType.MEMBERSHIP_REQUESTED
                    ),
                    title="New membership request",
                    message=(
                        f"{request.user.full_name} has requested to join "
                        f"{group.name}."
                    ),
                )

                messages.success(
                    request,
                    "Your request to join has been submitted."
                )

    return redirect("groups:invitation_detail", token=token)

@login_required
def manage_members(request, group_id):
    group = get_object_or_404(
        AjoGroup,
        id=group_id,
        owner=request.user
    )

    pending_members = (
        group.memberships
        .filter(
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING
        )
        .select_related("user")
    )

    approved_members = (
        group.memberships
        .filter(status=GroupMembership.Status.APPROVED)
        .select_related("user")
    )

    rejected_members = (
        group.memberships
        .filter(
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.REJECTED
        )
        .select_related("user", "reviewed_by")
    )
    removed_members = (
        group.memberships
        .filter(
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.REMOVED
        )
        .select_related("user", "removed_by")
    )
    membership_history = (
        GroupMembershipHistory.objects
        .filter(membership__group=group)
        .select_related("membership__user", "performed_by")
    )

    approved_count = approved_members.count()

    return render(
        request,
        "groups/manage_members.html",
        {
            "group": group,
            "pending_members": pending_members,
            "approved_members": approved_members,
            "removed_members": removed_members,
            "rejected_members": rejected_members,
            "membership_history": membership_history,
            "approved_count": approved_count,
            "available_slots": max(
                group.max_members - approved_count, 0
            ),
        }
    )


@login_required
@require_POST
def approve_member(request, group_id, membership_id):

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        membership = get_object_or_404(
            GroupMembership.objects.select_for_update(),
            id=membership_id,
            group=group,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING
        )

        approved_count = group.memberships.filter(
            status=GroupMembership.Status.APPROVED
        ).count()

        if approved_count >= group.max_members:
            messages.error(
                request,
                "Your group is full. You cannot approve another member."
            )
        else:
            membership.status = GroupMembership.Status.APPROVED
            membership.reviewed_by = request.user
            membership.reviewed_at = timezone.now()

            membership.save(update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at"
            ])

            # Add the approved member to the initial cycle only while
            # its participant list is still editable.
            cycle = (
                AjoCycle.objects
                .select_for_update()
                .filter(
                    group=group,
                    cycle_number=1,
                    status__in=[
                        AjoCycle.Status.DRAFT,
                        AjoCycle.Status.SETUP,
                        AjoCycle.Status.READY,
                    ],
                )
                .first()
            )

            if (
                cycle
                and not cycle.rounds.exists()
                and not hasattr(cycle, "historical_import")
            ):
                participant, created = CycleParticipant.objects.get_or_create(
                    cycle=cycle,
                    membership=membership,
                    defaults={
                        "status": CycleParticipant.Status.ACTIVE,
                    },
                )

                if created:
                    # A changed participant list requires a fresh payout order.
                    CycleParticipant.objects.filter(
                        cycle=cycle,
                        status=CycleParticipant.Status.ACTIVE,
                    ).update(payout_position=None)

                    cycle.status = AjoCycle.Status.SETUP
                    cycle.rotation_confirmed_at = None
                    cycle.rotation_confirmed_by = None
                    cycle.save(update_fields=[
                        "status",
                        "rotation_confirmed_at",
                        "rotation_confirmed_by",
                        "updated_at",
                    ])
            create_group_notification(
                group=group,
                recipient=membership.user,
                actor=request.user,
                notification_type=(
                    GroupNotification.NotificationType.MEMBERSHIP_APPROVED
                ),
                title="Membership approved",
                message=(
                    f"Your request to join {group.name} "
                    "has been approved."
                ),
            )

            messages.success(
                request,
                f"{membership.user.full_name} has been approved."
            )

    return redirect(
    f"{reverse('groups:group_workspace', args=[group.id])}?tab=members"
)


@login_required
@require_POST
def reject_member(request, group_id, membership_id):

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        membership = get_object_or_404(
            GroupMembership.objects.select_for_update(),
            id=membership_id,
            group=group,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING
        )

        membership.status = GroupMembership.Status.REJECTED
        membership.reviewed_by = request.user
        membership.reviewed_at = timezone.now()

        membership.save(update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at"
        ])

        create_group_notification(
            group=group,
            recipient=membership.user,
            actor=request.user,
            notification_type=(
                GroupNotification.NotificationType.MEMBERSHIP_REJECTED
            ),
            title="Membership request declined",
            message=(
                f"Your request to join {group.name} was declined."
            ),
        )

        messages.success(
            request,
            f"{membership.user.full_name}'s request has been rejected."
        )

    return redirect(
        f"{reverse('groups:group_workspace', args=[group.id])}?tab=members"
    )

@login_required
@require_POST
def remove_member(request, group_id, membership_id):

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        allowed_statuses = [
            AjoGroup.Status.DRAFT,
            AjoGroup.Status.OPEN,
            AjoGroup.Status.CLOSED,
            AjoGroup.Status.READY,
        ]

        started_cycle_exists = group.cycles.filter(
            status__in=[
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
            ]
        ).exists()

        if group.status not in allowed_statuses or started_cycle_exists:
            messages.error(
                request,
                "Members cannot be removed after an Ajo cycle has started."
            )
            return redirect(
    f"{reverse('groups:group_workspace', args=[group.id])}?tab=members"
)

        membership = get_object_or_404(
            GroupMembership.objects.select_for_update(),
            id=membership_id,
            group=group,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED
        )

        reason = request.POST.get("removal_reason", "").strip()[:255]
        member_name = membership.user.full_name

        # Update group membership.
        membership.status = GroupMembership.Status.REMOVED
        membership.removed_by = request.user
        membership.removed_at = timezone.now()
        membership.removal_reason = reason

        membership.save(update_fields=[
            "status",
            "removed_by",
            "removed_at",
            "removal_reason",
        ])

        # Find the member's participation in unstarted cycles.
        participants = CycleParticipant.objects.filter(
            membership=membership,
            cycle__group=group,
            cycle__status__in=[
                AjoCycle.Status.DRAFT,
                AjoCycle.Status.SETUP,
                AjoCycle.Status.READY,
            ],
            status__in=[
                CycleParticipant.Status.ACTIVE,
                CycleParticipant.Status.PENDING,
            ],
        )

        affected_cycle_ids = list(
            participants.values_list("cycle_id", flat=True)
        )

        # Withdraw participation and release payout positions.
        participants.update(
            status=CycleParticipant.Status.WITHDRAWN,
            payout_position=None,
        )

        # A changed participant list invalidates the entire rotation.
        if affected_cycle_ids:
            affected_cycles = group.cycles.filter(
                id__in=affected_cycle_ids,
            )

            # Clear every active participant's previous payout position.
            CycleParticipant.objects.filter(
                cycle_id__in=affected_cycle_ids,
                status=CycleParticipant.Status.ACTIVE,
            ).update(
                payout_position=None,
            )

            # Require the owner to arrange and confirm the rotation again.
            affected_cycles.update(
                status=AjoCycle.Status.SETUP,
                rotation_confirmed_at=None,
                rotation_confirmed_by=None,
                updated_at=timezone.now(),
            )

        # Preserve removal history.
        GroupMembershipHistory.objects.create(
            membership=membership,
            event_type=GroupMembershipHistory.EventType.REMOVED,
            performed_by=request.user,
            reason=reason,
        )

        create_group_notification(
            group=group,
            recipient=membership.user,
            actor=request.user,
            notification_type=(
                GroupNotification.NotificationType.MEMBER_REMOVED
            ),
            title="Membership ended",
            message=f"You have been removed from {group.name}.",
        )

        messages.success(
            request,
            f"{member_name} has been removed from the group."
        )

    return redirect(
    f"{reverse('groups:group_workspace', args=[group.id])}?tab=members"
)

@login_required
@require_POST
def readd_member(request, group_id, membership_id):

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        allowed_statuses = [
            AjoGroup.Status.DRAFT,
            AjoGroup.Status.OPEN,
            AjoGroup.Status.CLOSED,
            AjoGroup.Status.READY,
        ]

        started_cycle_exists = group.cycles.filter(
            status__in=[
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
            ]
        ).exists()

        if group.status not in allowed_statuses or started_cycle_exists:
            messages.error(
                request,
                "Members cannot be re-added after an Ajo cycle has started."
            )
            return redirect(
    f"{reverse('groups:group_workspace', args=[group.id])}?tab=members"
)

        membership = get_object_or_404(
            GroupMembership.objects.select_for_update(),
            id=membership_id,
            group=group,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.REMOVED
        )

        approved_count = group.memberships.filter(
            status=GroupMembership.Status.APPROVED
        ).count()

        if approved_count >= group.max_members:
            messages.error(
                request,
                "Your group is full. You cannot re-add this member yet."
            )
            return redirect(
    f"{reverse('groups:group_workspace', args=[group.id])}?tab=members"
)

        member_name = membership.user.full_name

        # Restore group membership.
        membership.status = GroupMembership.Status.APPROVED
        membership.reviewed_by = request.user
        membership.reviewed_at = timezone.now()

        # Clear current removal fields.
        # Historical removal details remain in GroupMembershipHistory.
        membership.removed_by = None
        membership.removed_at = None
        membership.removal_reason = ""

        membership.save(update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "removed_by",
            "removed_at",
            "removal_reason",
        ])

        # Find previously withdrawn participation in unstarted cycles.
        participants = CycleParticipant.objects.filter(
            membership=membership,
            cycle__group=group,
            cycle__status__in=[
                AjoCycle.Status.DRAFT,
                AjoCycle.Status.SETUP,
                AjoCycle.Status.READY,
            ],
            status=CycleParticipant.Status.WITHDRAWN,
        )

        # Identify cycles affected by this member rejoining.
        affected_cycle_ids = list(
            participants.values_list("cycle_id", flat=True)
        )

        # Restore participation without restoring an old payout position.
        participants.update(
            status=CycleParticipant.Status.ACTIVE,
            payout_position=None,
        )

        # A changed participant list invalidates the entire rotation.
        if affected_cycle_ids:
            affected_cycles = group.cycles.filter(
                id__in=affected_cycle_ids,
            )

            # Clear every active participant's previous payout position.
            CycleParticipant.objects.filter(
                cycle_id__in=affected_cycle_ids,
                status=CycleParticipant.Status.ACTIVE,
            ).update(
                payout_position=None,
            )

            # Require the owner to arrange and confirm the rotation again.
            affected_cycles.update(
                status=AjoCycle.Status.SETUP,
                rotation_confirmed_at=None,
                rotation_confirmed_by=None,
                updated_at=timezone.now(),
            )
        # Preserve rejoining history.
        GroupMembershipHistory.objects.create(
            membership=membership,
            event_type=GroupMembershipHistory.EventType.REJOINED,
            performed_by=request.user,
            reason="Re-added by group owner.",
        )

        messages.success(
            request,
            f"{member_name} has been added back to the group."
        )

    return redirect(
    f"{reverse('groups:group_workspace', args=[group.id])}?tab=members"
)

@login_required
def create_cycle(request, group_id):

    with transaction.atomic():

        # Lock the group to prevent simultaneous cycle creation.
        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        # Get the latest cycle.
        latest_cycle = (
            group.cycles
            .select_for_update()
            .order_by("-cycle_number")
            .first()
        )

        # A new cycle can only be created after the previous one
        # has been completed.
        if not latest_cycle:
            messages.error(
                request,
                "This group has no existing cycle. Please contact support."
            )
            return redirect("groups:cycle_overview", group_id=group.id)

        if latest_cycle.status != AjoCycle.Status.COMPLETED:
            messages.error(
                request,
                "You can only create a new cycle after the previous cycle has been completed."
            )
            return redirect("groups:cycle_overview", group_id=group.id)

        if request.method == "POST":

            form = AjoCycleForm(
                request.POST,
                group=group
            )

            if form.is_valid():

                # Create the next cycle.
                cycle = form.save(commit=False)

                cycle.group = group
                cycle.cycle_number = latest_cycle.cycle_number + 1
                cycle.onboarding_type = AjoCycle.OnboardingType.NEW
                cycle.status = AjoCycle.Status.DRAFT

                cycle.save()

                # Add the selected members as cycle participants.
                selected_members = form.cleaned_data["participants"]

                CycleParticipant.objects.bulk_create([
                    CycleParticipant(
                        cycle=cycle,
                        membership=membership,
                        status=CycleParticipant.Status.ACTIVE
                    )
                    for membership in selected_members
                ])

                notify_cycle_participants(
                    cycle=cycle,
                    actor=request.user,
                    notification_type=(
                        GroupNotification.NotificationType.CYCLE_CREATED
                    ),
                    title="New Ajo cycle created",
                    message=(
                        f"Cycle {cycle.cycle_number} has been created "
                        f"for {group.name}. Review the cycle details."
                    ),
                )

                messages.success(
                    request,
                    f"Cycle {cycle.cycle_number} has been created successfully."
                )

                return redirect(
                    "groups:cycle_overview",
                    group_id=group.id
                )

        else:
            form = AjoCycleForm(group=group)

    return render(
        request,
        "groups/create_cycle.html",
        {
            "form": form,
            "group": group,
            "latest_cycle": latest_cycle,
        }
    )

def assign_payout_positions(participants, ordered_ids):
    """
    Assign consecutive payout positions safely.

    Existing positions are temporarily cleared to prevent
    unique constraint conflicts when participants swap places.
    """

    CycleParticipant.objects.filter(
        cycle=participants[0].cycle
    ).update(payout_position=None)

    participant_map = {
        participant.id: participant
        for participant in participants
    }

    for position, participant_id in enumerate(ordered_ids, start=1):
        participant_map[participant_id].payout_position = position

    CycleParticipant.objects.bulk_update(
        participants,
        ["payout_position"]
    )


@login_required
def manage_rotation(request, group_id, cycle_id):

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        cycle = get_object_or_404(
            AjoCycle.objects.select_for_update(),
            id=cycle_id,
            group=group
        )

        if (
            cycle.rotation_confirmed_at
            or cycle.status in [
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
                AjoCycle.Status.CANCELLED,
            ]
        ):
            messages.error(
                request,
                "This payout rotation is locked."
            )
            return redirect(
                "groups:cycle_overview",
                group_id=group.id
            )

        participants = list(
            CycleParticipant.objects
            .select_for_update()
            .filter(
                cycle=cycle,
                status=CycleParticipant.Status.ACTIVE
            )
            .select_related("membership__user")
            .order_by("payout_position", "joined_at")
        )

        if request.method == "POST":

            ordered_ids = request.POST.getlist("participant_order")

            participant_ids = {
                participant.id
                for participant in participants
            }

            try:
                submitted_ids = [int(value) for value in ordered_ids]
            except (ValueError, TypeError):
                submitted_ids = []

            if (
                len(submitted_ids) != len(participant_ids)
                or set(submitted_ids) != participant_ids
            ):
                messages.error(
                    request,
                    "Invalid payout arrangement. Please arrange all active participants."
                )

            elif len(participants) < 2:
                messages.error(
                    request,
                    "A rotation requires at least two active participants."
                )

            else:
                assign_payout_positions(
                    participants,
                    submitted_ids
                )

                cycle.status = AjoCycle.Status.SETUP
                cycle.save(update_fields=[
                    "status",
                    "updated_at"
                ])

                messages.success(
                    request,
                    "Payout positions have been saved. Review and confirm the rotation when ready."
                )

                return redirect(
                    "groups:manage_rotation",
                    group_id=group.id,
                    cycle_id=cycle.id
                )

    return render(
        request,
        "groups/manage_rotation.html",
        {
            "group": group,
            "cycle": cycle,
            "participants": participants,
        }
    )

@login_required
def manage_existing_ajo_participants(request, group_id, cycle_id):
    with transaction.atomic():
        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            pk=group_id,
            owner=request.user,
        )

        cycle = get_object_or_404(
            AjoCycle.objects.select_for_update(),
            pk=cycle_id,
            group=group,
            onboarding_type=AjoCycle.OnboardingType.EXISTING,
        )

        if (
            cycle.status not in [
                AjoCycle.Status.DRAFT,
                AjoCycle.Status.SETUP,
            ]
            or cycle.rotation_confirmed_at
            or cycle.rounds.exists()
            or hasattr(cycle, "historical_import")
        ):
            messages.error(
                request,
                "Participants can no longer be changed for this Ajo cycle.",
            )
            return redirect(
                "groups:cycle_overview",
                group_id=group.id,
            )

        existing_participants = (
            CycleParticipant.objects
            .filter(
                cycle=cycle,
                status=CycleParticipant.Status.ACTIVE,
            )
            .select_related("membership__user")
            .order_by("joined_at")
        )

        if request.method == "POST":
            form = ExistingAjoParticipantsForm(
                request.POST,
                cycle=cycle,
            )

            if form.is_valid():
                selected_members = list(
                    form.cleaned_data["participants"]
                )

                for selected_membership in selected_members:
                    participant, created = CycleParticipant.objects.get_or_create(
                        cycle=cycle,
                        membership=selected_membership,
                        defaults={"status": CycleParticipant.Status.ACTIVE},
                    )
                    if not created and participant.status == CycleParticipant.Status.WITHDRAWN:
                        participant.status = CycleParticipant.Status.ACTIVE
                        participant.payout_position = None
                        participant.save(update_fields=["status", "payout_position"])

                # Adding or restoring a participant invalidates the old order.
                if selected_members:
                    CycleParticipant.objects.filter(
                        cycle=cycle,
                        status=CycleParticipant.Status.ACTIVE,
                    ).update(payout_position=None)

                cycle.status = AjoCycle.Status.SETUP
                cycle.save(update_fields=["status", "updated_at"])

                messages.success(
                    request,
                    f"{len(selected_members)} participant(s) added successfully."
                    if selected_members
                    else "Your participant list is up to date.",
                )

                return redirect(
                    "groups:manage_existing_ajo_participants",
                    group_id=group.id,
                    cycle_id=cycle.id,
                )
        else:
            form = ExistingAjoParticipantsForm(cycle=cycle)

    return render(
        request,
        "groups/manage_existing_ajo_participants.html",
        {
            "group": group,
            "cycle": cycle,
            "form": form,
            "existing_participants": existing_participants,
            "withdrawn_participants": (
                CycleParticipant.objects
                .filter(cycle=cycle, status=CycleParticipant.Status.WITHDRAWN)
                .select_related("membership__user")
                .order_by("joined_at")
            ),
        },
    )

@login_required
@require_POST
def remove_existing_ajo_participant(request, group_id, cycle_id, participant_id):
    """
    Withdraw a participant from an existing Ajo cycle before its
    rotation is confirmed or any rounds/history are created.
    This does not remove the person from the group itself.
    """
    with transaction.atomic():
        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            pk=group_id,
            owner=request.user,
        )
        cycle = get_object_or_404(
            AjoCycle.objects.select_for_update(),
            pk=cycle_id,
            group=group,
            onboarding_type=AjoCycle.OnboardingType.EXISTING,
        )

        if (
            cycle.status not in [AjoCycle.Status.DRAFT, AjoCycle.Status.SETUP]
            or cycle.rotation_confirmed_at
            or cycle.rounds.exists()
            or hasattr(cycle, "historical_import")
        ):
            messages.error(
                request,
                "Participants can only be removed before the payout order is confirmed.",
            )
            return redirect(
                "groups:manage_existing_ajo_participants",
                group_id=group.id,
                cycle_id=cycle.id,
            )

        participant = get_object_or_404(
            CycleParticipant.objects.select_for_update().select_related(
                "membership__user"
            ),
            pk=participant_id,
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
        )

        if participant.membership.role == GroupMembership.Role.OWNER:
            messages.error(request, "The group owner cannot be removed from the cycle here.")
            return redirect(
                "groups:manage_existing_ajo_participants",
                group_id=group.id,
                cycle_id=cycle.id,
            )

        participant_name = (
            participant.membership.user.full_name
            or participant.membership.user.email
        )
        participant.status = CycleParticipant.Status.WITHDRAWN
        participant.payout_position = None
        participant.save(update_fields=["status", "payout_position"])

        # Any previous ordering is now stale; the owner must arrange it again.
        CycleParticipant.objects.filter(
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
        ).update(payout_position=None)
        cycle.status = AjoCycle.Status.SETUP
        cycle.rotation_confirmed_at = None
        cycle.rotation_confirmed_by = None
        cycle.save(update_fields=[
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
            "updated_at",
        ])

        messages.success(
            request,
            f"{participant_name} was removed from this cycle. The payout order needs to be arranged again.",
        )

    return redirect(
        "groups:manage_existing_ajo_participants",
        group_id=group.id,
        cycle_id=cycle.id,
    )


@login_required
@require_POST
def generate_random_rotation(request, group_id, cycle_id):

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        cycle = get_object_or_404(
            AjoCycle.objects.select_for_update(),
            id=cycle_id,
            group=group,
            payout_method=AjoGroup.PayoutMethod.RANDOM
        )

        if (
            cycle.rotation_confirmed_at
            or cycle.status in [
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
                AjoCycle.Status.CANCELLED,
            ]
        ):
            messages.error(
                request,
                "This payout rotation can no longer be changed."
            )

            return redirect(
                "groups:cycle_overview",
                group_id=group.id
            )

        participants = list(
            CycleParticipant.objects
            .select_for_update()
            .filter(
                cycle=cycle,
                status=CycleParticipant.Status.ACTIVE
            )
        )

        if len(participants) < 2:

            messages.error(
                request,
                "At least two active participants are required."
            )

        else:

            random.shuffle(participants)

            ordered_ids = [
                participant.id
                for participant in participants
            ]

            assign_payout_positions(
                participants,
                ordered_ids
            )

            cycle.status = AjoCycle.Status.SETUP

            cycle.save(update_fields=[
                "status",
                "updated_at"
            ])

            messages.success(
                request,
                "A new random payout order has been generated. You can still adjust the positions."
            )

    return redirect(
        "groups:manage_rotation",
        group_id=group.id,
        cycle_id=cycle.id
    )


@login_required
@require_POST
def confirm_rotation(request, group_id, cycle_id):

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user
        )

        cycle = get_object_or_404(
            AjoCycle.objects.select_for_update(),
            id=cycle_id,
            group=group
        )

        if (
            cycle.rotation_confirmed_at
            or cycle.status in [
                AjoCycle.Status.ACTIVE,
                AjoCycle.Status.PAUSED,
                AjoCycle.Status.COMPLETED,
                AjoCycle.Status.CANCELLED,
            ]
        ):
            messages.error(
                request,
                "This rotation has already been locked or is no longer editable."
            )

            return redirect(
                "groups:cycle_overview",
                group_id=group.id
            )

        participants = list(
            CycleParticipant.objects
            .select_for_update()
            .filter(
                cycle=cycle,
                status=CycleParticipant.Status.ACTIVE
            )
        )

        positions = sorted(
            participant.payout_position
            for participant in participants
            if participant.payout_position is not None
        )

        expected_positions = list(
            range(1, len(participants) + 1)
        )

        if len(participants) < 2:

            messages.error(
                request,
                "At least two active participants are required."
            )

        elif positions != expected_positions:

            messages.error(
                request,
                "Every participant must have a unique, consecutive payout position before confirmation."
            )

        else:

            cycle.rotation_confirmed_at = timezone.now()
            cycle.rotation_confirmed_by = request.user
            cycle.status = AjoCycle.Status.READY

            cycle.save(update_fields=[
                "rotation_confirmed_at",
                "rotation_confirmed_by",
                "status",
                "updated_at"
            ])

            notify_cycle_participants(
                cycle=cycle,
                actor=request.user,
                notification_type=(
                    GroupNotification.NotificationType.ROTATION_CONFIRMED
                ),
                title="Payout rotation confirmed",
                message=(
                    f"The payout order for Cycle {cycle.cycle_number} "
                    f"in {group.name} has been confirmed and locked."
                ),
            )

            messages.success(
                request,
                "Payout rotation confirmed successfully. The arrangement is now locked."
            )

    return redirect(
        "groups:cycle_overview",
        group_id=group.id
    )

@login_required
def manage_historical_import(request, group_id, cycle_id):
    group = get_object_or_404(AjoGroup, pk=group_id, owner=request.user)
    cycle = get_object_or_404(
        AjoCycle,
        pk=cycle_id,
        group=group,
        onboarding_type=AjoCycle.OnboardingType.EXISTING,
    )

    if (
        cycle.status != AjoCycle.Status.READY
        or not cycle.rotation_confirmed_at
    ):
        messages.error(
            request,
            "Confirm and lock the payout rotation before importing historical records.",
        )
        return redirect("groups:cycle_overview", group_id=group.id)

    batch = getattr(cycle, "historical_import", None)
    form = HistoricalImportSetupForm(cycle=cycle) if not batch else None
    submitted_payout_form = None
    submitted_contribution_form = None
    submitted_round_id = None

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create_import" and not batch:
            form = HistoricalImportSetupForm(request.POST, cycle=cycle)
            if form.is_valid():
                paid = list(form.cleaned_data["paid_participants"])
                try:
                    with transaction.atomic():
                        batch = create_historical_import_batch(
                            cycle_id=cycle.id,
                            actor=request.user,
                            total_completed_rounds=len(paid),
                            migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
                            notes="Detailed historical records supplied by the group owner.",
                        )
                        create_historical_rounds(
                            batch_id=batch.id,
                            actor=request.user,
                            paid_participant_ids=[participant.id for participant in paid],
                        )
                except ValidationError as exc:
                    batch = None
                    for error in exc.messages:
                        form.add_error(None, error)
                else:
                    messages.success(request, "Historical rounds created. Record the actual payout details for each completed round.")
                    return redirect("groups:manage_historical_import", group_id=group.id, cycle_id=cycle.id)

        elif action == "record_payout" and batch:
            round_id = request.POST.get("round_id")
            payout_form = HistoricalPayoutForm(request.POST)
            submitted_payout_form = payout_form
            submitted_round_id = str(round_id)
            if payout_form.is_valid():
                try:
                    record_historical_payout(
                        batch_id=batch.id,
                        round_id=round_id,
                        actor=request.user,
                        **payout_form.cleaned_data,
                    )
                except ValidationError as exc:
                    for error in exc.messages:
                        payout_form.add_error(None, error)
                else:
                    messages.success(request, "Historical payout details saved.")
                    return redirect("groups:manage_historical_import", group_id=group.id, cycle_id=cycle.id)

        elif action == "update_payout" and batch:
            payout_id = request.POST.get("payout_id")
            payout = get_object_or_404(HistoricalPayout, pk=payout_id, batch=batch)
            payout_form = HistoricalPayoutForm(request.POST)
            submitted_payout_form = payout_form
            submitted_round_id = str(payout.ajo_round_id)
            if payout_form.is_valid():
                try:
                    update_historical_payout(
                        payout_id=payout.id,
                        actor=request.user,
                        **payout_form.cleaned_data,
                    )
                except ValidationError as exc:
                    for error in exc.messages:
                        payout_form.add_error(None, error)
                else:
                    messages.success(request, "Historical payout correction saved.")
                    return redirect("groups:manage_historical_import", group_id=group.id, cycle_id=cycle.id)

        elif action == "record_contribution" and batch:
            round_id = request.POST.get("round_id")
            contribution_form = HistoricalContributionForm(
                request.POST,
                cycle=cycle,
            )
            submitted_contribution_form = contribution_form
            submitted_round_id = str(round_id)
            if contribution_form.is_valid():
                try:
                    contribution_data = contribution_form.cleaned_data.copy()
                    participant = contribution_data.pop("participant")
                    create_historical_contribution(
                        batch_id=batch.id,
                        round_id=round_id,
                        participant_id=participant.id,
                        actor=request.user,
                        **contribution_data,
                    )
                except ValidationError as exc:
                    for error in exc.messages:
                        contribution_form.add_error(None, error)
                else:
                    messages.success(request, "Historical contribution saved.")
                    return redirect("groups:manage_historical_import", group_id=group.id, cycle_id=cycle.id)

        elif action == "update_contribution" and batch:
            contribution_id = request.POST.get("contribution_id")
            contribution = get_object_or_404(
                HistoricalContribution,
                pk=contribution_id,
                batch=batch,
            )
            contribution_form = HistoricalContributionForm(
                request.POST,
                cycle=cycle,
            )
            submitted_contribution_form = contribution_form
            submitted_round_id = str(contribution.ajo_round_id)
            if contribution_form.is_valid():
                try:
                    contribution_data = contribution_form.cleaned_data.copy()
                    participant = contribution_data.pop("participant")
                    if participant.id != contribution.participant_id:
                        raise ValidationError(
                            "A historical contribution cannot be reassigned to another participant."
                        )
                    update_historical_contribution(
                        contribution_id=contribution.id,
                        actor=request.user,
                        **contribution_data,
                    )
                except ValidationError as exc:
                    for error in exc.messages:
                        contribution_form.add_error(None, error)
                else:
                    messages.success(request, "Historical contribution correction saved.")
                    return redirect("groups:manage_historical_import", group_id=group.id, cycle_id=cycle.id)

        elif action == "request_review" and batch:
            completed_rounds = list(
                batch.cycle.rounds.filter(
                    record_source=AjoRound.RecordSource.HISTORICAL,
                    status=AjoRound.Status.COMPLETED,
                ).only("id", "round_number")
            )
            completed_round_ids = [item.id for item in completed_rounds]
            active_participants = list(
                cycle.participants.filter(
                    status=CycleParticipant.Status.ACTIVE
                ).only("id", "payout_position")
            )
            recorded_pairs = set(
                batch.contributions.filter(
                    ajo_round_id__in=completed_round_ids,
                    participant_id__in=[item.id for item in active_participants],
                ).values_list("ajo_round_id", "participant_id")
            )
            missing_contributions = [
                (ajo_round.round_number, participant.payout_position)
                for ajo_round in completed_rounds
                for participant in active_participants
                if (ajo_round.id, participant.id) not in recorded_pairs
            ]
            recorded_payout_round_ids = set(
                batch.payouts.values_list("ajo_round_id", flat=True)
            )
            if len(completed_rounds) != len(recorded_payout_round_ids):
                messages.error(request, "Record the actual payout amount and date for every completed historical round before requesting member review.")
            elif missing_contributions:
                messages.error(
                    request,
                    "Record the actual contribution amount and date for every participant in every completed round before requesting review.",
                )
            else:
                try:
                    request_historical_record_review(batch_id=batch.id, actor=request.user)
                except ValidationError as exc:
                    for error in exc.messages:
                        messages.error(request, error)
                else:
                    notify_cycle_participants(
                        cycle=cycle,
                        actor=request.user,
                        notification_type=GroupNotification.NotificationType.HISTORICAL_REVIEW_REQUESTED,
                        title="Review existing Ajo records",
                        message=f"The owner has submitted the historical records for {group.name} for your confirmation.",
                    )
                    messages.success(request, "Historical records have been sent to participants for review.")
                    return redirect("groups:cycle_overview", group_id=group.id)

    rounds = []
    payout_count = 0
    if batch:
        historical_rounds = list(
            batch.cycle.rounds.filter(
                record_source=AjoRound.RecordSource.HISTORICAL
            ).select_related(
                "participant__membership__user"
            ).order_by("round_number")
        )
        historical_round_ids = [item.id for item in historical_rounds]

        payouts = list(batch.payouts.all())
        payouts_by_round = {
            payout.ajo_round_id: payout
            for payout in payouts
        }
        payout_count = len(payouts)

        contributions_by_round = {}
        contributions = batch.contributions.filter(
            ajo_round_id__in=historical_round_ids
        ).select_related("participant__membership__user")
        for contribution in contributions:
            contributions_by_round.setdefault(
                contribution.ajo_round_id, []
            ).append(contribution)

        participant_choice_form = HistoricalContributionForm(cycle=cycle)
        participant_choices = list(
            participant_choice_form.fields["participant"].choices
        )
        if submitted_contribution_form is not None:
            submitted_contribution_form.fields["participant"].choices = (
                participant_choices
            )

        for ajo_round in historical_rounds:
            payout = payouts_by_round.get(ajo_round.id)
            round_contributions = contributions_by_round.get(
                ajo_round.id, []
            )
            rounds.append({
                "round": ajo_round,
                "payout": payout,
                "payout_edit_form": (
                    submitted_payout_form
                    if submitted_round_id == str(ajo_round.id)
                    and submitted_payout_form is not None
                    and request.POST.get("payout_id")
                    else HistoricalPayoutForm(
                        initial={
                            "amount": payout.amount,
                            "payout_date": payout.payout_date,
                            "reference": payout.reference,
                            "notes": payout.notes,
                        }
                    ) if payout else None
                ),
                "form": (
                    submitted_payout_form
                    if submitted_round_id == str(ajo_round.id)
                    and submitted_payout_form is not None
                    else HistoricalPayoutForm()
                ),
                "contribution_form": (
                    submitted_contribution_form
                    if submitted_round_id == str(ajo_round.id)
                    and submitted_contribution_form is not None
                    else HistoricalContributionForm(
                        cycle=cycle,
                        participant_choices=participant_choices,
                    )
                ),
                "contributions": [
                    {
                        "record": contribution,
                        "form": (
                            submitted_contribution_form
                            if submitted_round_id == str(ajo_round.id)
                            and submitted_contribution_form is not None
                            and request.POST.get("contribution_id") == str(contribution.id)
                            else HistoricalContributionForm(
                                cycle=cycle,
                                participant_choices=participant_choices,
                                initial={
                                    "participant": contribution.participant_id,
                                    "amount": contribution.amount,
                                    "contribution_date": contribution.contribution_date,
                                    "reference": contribution.reference,
                                    "notes": contribution.notes,
                                },
                            )
                        ),
                    }
                    for contribution in round_contributions
                ],
            })

    return render(
        request,
        "groups/manage_historical_import.html",
        {
            "group": group,
            "cycle": cycle,
            "batch": batch,
            "form": form,
            "rounds": rounds,
            "payout_count": payout_count,
        },
    )


@login_required
def review_historical_import(request, group_id, cycle_id):
    group = get_object_or_404(AjoGroup, pk=group_id)
    membership = get_object_or_404(
        GroupMembership,
        group=group,
        user=request.user,
        status=GroupMembership.Status.APPROVED,
    )
    cycle = get_object_or_404(
        AjoCycle,
        pk=cycle_id,
        group=group,
        onboarding_type=AjoCycle.OnboardingType.EXISTING,
        participants__membership=membership,
        participants__status=CycleParticipant.Status.ACTIVE,
    )
    batch = get_object_or_404(
        HistoricalImportBatch,
        cycle=cycle,
        migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
        status__in=[
            HistoricalImportBatch.Status.REVIEW,
            HistoricalImportBatch.Status.DISPUTED,
        ],
    )
    review = get_object_or_404(
        HistoricalRecordReview,
        batch=batch,
        participant__membership=membership,
    )

    if request.method == "POST":
        form = HistoricalReviewForm(request.POST)
        if form.is_valid():
            try:
                submit_historical_record_review(
                    batch_id=batch.id,
                    actor=request.user,
                    decision=form.cleaned_data["decision"],
                    dispute_reason=form.cleaned_data["dispute_reason"],
                )
            except ValidationError as exc:
                for error in exc.messages:
                    form.add_error(None, error)
            else:
                messages.success(request, "Your historical record review has been submitted.")
                return redirect("groups:cycle_overview", group_id=group.id)
    else:
        form = HistoricalReviewForm()

    return render(
        request,
        "groups/review_historical_import.html",
        {
            "group": group,
            "cycle": cycle,
            "batch": batch,
            "review": review,
            "form": form,
            "historical_rounds": batch.cycle.rounds.filter(
                record_source=AjoRound.RecordSource.HISTORICAL
            ).select_related("participant__membership__user").order_by("round_number"),
        },
    )


@login_required
def resolve_historical_import_disputes(request, group_id, cycle_id):
    group = get_object_or_404(AjoGroup, pk=group_id, owner=request.user)
    cycle = get_object_or_404(
        AjoCycle,
        pk=cycle_id,
        group=group,
        onboarding_type=AjoCycle.OnboardingType.EXISTING,
    )
    batch = get_object_or_404(
        HistoricalImportBatch,
        cycle=cycle,
        migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
        status=HistoricalImportBatch.Status.DISPUTED,
    )

    if request.method == "POST":
        review_id = request.POST.get("review_id")
        form = HistoricalDisputeResolutionForm(request.POST)
        if form.is_valid():
            try:
                review = resolve_historical_record_dispute(
                    review_id=review_id,
                    actor=request.user,
                    resolution_note=form.cleaned_data["resolution_note"],
                )
            except ValidationError as exc:
                for error in exc.messages:
                    form.add_error(None, error)
            else:
                create_group_notification(
                    group=group,
                    recipient=review.participant.membership.user,
                    actor=request.user,
                    notification_type=GroupNotification.NotificationType.HISTORICAL_REVIEW_REQUESTED,
                    title="Historical record dispute addressed",
                    message=f"The owner has addressed your dispute for {group.name}. Please review the records again.",
                )
                batch.refresh_from_db()
                messages.success(request, "Dispute resolution saved. The participant has been asked to review the records again.")
                if batch.status == HistoricalImportBatch.Status.DISPUTED:
                    return redirect(
                        "groups:resolve_historical_import_disputes",
                        group_id=group.id,
                        cycle_id=cycle.id,
                    )
                return redirect("groups:cycle_overview", group_id=group.id)
    else:
        form = HistoricalDisputeResolutionForm()

    disputed_reviews = batch.member_reviews.filter(
        status=HistoricalRecordReview.Status.DISPUTED
    ).select_related("participant__membership__user")

    return render(
        request,
        "groups/resolve_historical_import_disputes.html",
        {
            "group": group,
            "cycle": cycle,
            "batch": batch,
            "disputed_reviews": disputed_reviews,
            "form": form,
        },
    )


@login_required
def activate_cycle(request, group_id, cycle_id):
    group = get_object_or_404(
        AjoGroup,
        id=group_id,
        owner=request.user,
    )

    cycle = get_object_or_404(
        AjoCycle,
        id=cycle_id,
        group=group,
    )

    # New cycles and existing Ajo cycles that deliberately skip
    # historical imports can use the standard activation workflow.
    if (
        cycle.status != AjoCycle.Status.READY
        or not cycle.rotation_confirmed_at
        or (
            cycle.onboarding_type == AjoCycle.OnboardingType.EXISTING
            and hasattr(cycle, "historical_import")
            and cycle.historical_import.status != HistoricalImportBatch.Status.READY
        )
    ):
        messages.error(
            request,
            "This cycle is not eligible for activation.",
        )
        return redirect(
            "groups:cycle_overview",
            group_id=group.id,
        )

    payment_details = GroupPaymentDetails.objects.filter(group=group).first()

    participants = (
        CycleParticipant.objects
        .filter(
            cycle=cycle,
            status=CycleParticipant.Status.ACTIVE,
        )
        .select_related("membership__user")
        .order_by("payout_position")
    )

    if request.method == "POST":
        form = ActivateNewCycleForm(request.POST, cycle=cycle)

        if not payment_details:
            form.add_error(
                None,
                "Add the group's contribution bank details before activating this cycle. Open Group Settings and save the bank account first.",
            )
        if form.is_valid() and payment_details:
            try:
                if (
                    cycle.onboarding_type == AjoCycle.OnboardingType.EXISTING
                    and hasattr(cycle, "historical_import")
                ):
                    finalize_historical_import(
                        batch_id=cycle.historical_import.id,
                        actor=request.user,
                        first_payout_date=form.cleaned_data["first_payout_date"],
                    )
                elif (
                    cycle.onboarding_type == AjoCycle.OnboardingType.EXISTING
                    and form.cleaned_data["already_paid_participants"].exists()
                ):
                    with transaction.atomic():
                        paid_participants = list(
                            form.cleaned_data["already_paid_participants"]
                        )
                        batch = create_historical_import_batch(
                            cycle_id=cycle.id,
                            actor=request.user,
                            total_completed_rounds=len(paid_participants),
                            migration_mode=(
                                HistoricalImportBatch.MigrationMode.BASIC
                            ),
                            notes=(
                                "Basic migration: previously paid participants "
                                "were identified without importing financial details."
                            ),
                        )
                        create_historical_rounds(
                            batch_id=batch.id,
                            actor=request.user,
                            paid_participant_ids=[
                                participant.id
                                for participant in paid_participants
                            ],
                        )
                        finalize_historical_import(
                            batch_id=batch.id,
                            actor=request.user,
                            first_payout_date=form.cleaned_data[
                                "first_payout_date"
                            ],
                        )
                else:
                    activate_new_cycle(
                        cycle_id=cycle.id,
                        actor=request.user,
                        first_payout_date=form.cleaned_data[
                            "first_payout_date"
                        ],
                        allow_existing=(
                            cycle.onboarding_type
                            == AjoCycle.OnboardingType.EXISTING
                        ),
                    )

            except ValidationError as exc:
                for error in exc.messages:
                    form.add_error(None, error)

            else:
                messages.success(
                    request,
                    f"Cycle {cycle.cycle_number} has been activated successfully.",
                )

                return redirect(
                    "groups:cycle_overview",
                    group_id=group.id,
                )

    else:
        form = ActivateNewCycleForm(
            cycle=cycle,
            initial={
                "first_payout_date": cycle.start_date,
            }
        )

    return render(
        request,
        "groups/activate_cycle.html",
        {
            "group": group,
            "cycle": cycle,
            "form": form,
            "participants": participants,
            "historical_batch": getattr(cycle, "historical_import", None),
            "payment_details": payment_details,
            "bank_details_configured": bool(payment_details),
        },
    )


@login_required
@require_POST
def end_cycle_round(request, group_id, cycle_id):
    """
    Let the group owner close the active platform round and activate
    the next scheduled round.
    """
    group = get_object_or_404(
        AjoGroup,
        pk=group_id,
        owner=request.user,
    )
    cycle = get_object_or_404(
        AjoCycle,
        pk=cycle_id,
        group=group,
    )

    try:
        next_round = advance_round(
            cycle_id=cycle.id,
            actor=request.user,
        )
    except ValidationError as exc:
        for error in exc.messages:
            messages.error(request, error)
    else:
        if next_round:
            messages.success(
                request,
                f"Round {next_round.round_number} is now active.",
            )
        else:
            messages.success(
                request,
                f"Cycle {cycle.cycle_number} has been completed.",
            )

    if request.POST.get("return_to") == "payouts":
        return redirect(
            f"{reverse('groups:group_workspace', args=[group.id])}?tab=payouts"
        )

    return redirect(
        "groups:cycle_overview",
        group_id=group.id,
    )


@login_required
def group_financial_report(request, group_id):
    group = get_object_or_404(AjoGroup, pk=group_id)
    membership = get_object_or_404(
        GroupMembership.objects.select_related("group", "user"),
        group=group,
        user=request.user,
        status=GroupMembership.Status.APPROVED,
    )
    context = build_group_report(group=group, membership=membership)
    return render(request, "groups/group_report.html", context)


@login_required
def notification_list(request):
    notifications = (
        GroupNotification.objects
        .filter(recipient=request.user)
        .select_related("group", "actor")
        .order_by("-created_at")
    )

    unread_count = notifications.filter(is_read=False).count()

    return render(
        request,
        "groups/notifications.html",
        {
            "notifications": notifications,
            "unread_count": unread_count,
        },
    )


@login_required
@require_POST
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(
        GroupNotification,
        pk=notification_id,
        recipient=request.user,
    )

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = timezone.now()
        notification.save(update_fields=["is_read", "read_at"])

    if notification.notification_type in {
        GroupNotification.NotificationType.MEMBERSHIP_REJECTED,
        GroupNotification.NotificationType.MEMBER_REMOVED,
    }:
        return redirect("groups:my_groups")

    destination_tabs = {
        GroupNotification.NotificationType.MEMBERSHIP_REQUESTED: "members",
        GroupNotification.NotificationType.MEMBERSHIP_APPROVED: "cycles",
        GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED: (
            "settings" if notification.group.owner_id == request.user.id else "contributions"
        ),
        GroupNotification.NotificationType.CYCLE_CREATED: "cycles",
        GroupNotification.NotificationType.ROTATION_CONFIRMED: "cycles",
        GroupNotification.NotificationType.CYCLE_ACTIVATED: "cycles",
        GroupNotification.NotificationType.ROUND_ACTIVATED: "payouts",
        GroupNotification.NotificationType.HISTORICAL_REVIEW_REQUESTED: "cycles",
        GroupNotification.NotificationType.CYCLE_COMPLETED: "cycles",
        GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED: "contributions",
        GroupNotification.NotificationType.CONTRIBUTION_VERIFIED: "contributions",
        GroupNotification.NotificationType.CONTRIBUTION_REJECTED: "contributions",
        GroupNotification.NotificationType.PAYOUT_RECORDED: "payouts",
        GroupNotification.NotificationType.PAYOUT_CONFIRMED: "payouts",
        GroupNotification.NotificationType.PAYOUT_DISPUTED: "payouts",
        GroupNotification.NotificationType.PAYOUT_FAILED: "payouts",
        GroupNotification.NotificationType.PAYOUT_REVERSED: "payouts",
    }
    tab = destination_tabs.get(notification.notification_type, "overview")
    return redirect(
        f"{reverse('groups:group_workspace', args=[notification.group_id])}?tab={tab}"
    )

@login_required
def notification_status(request):
    unread_count = GroupNotification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).count()
    return JsonResponse({"unread_count": unread_count})


@login_required
@require_POST
def mark_all_notifications_read(request):
    now = timezone.now()

    updated_count = GroupNotification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).update(
        is_read=True,
        read_at=now,
    )

    return redirect("groups:notification_list")


@login_required
def contribution_submit(request, group_id):

    group = get_object_or_404(AjoGroup, pk=group_id)

    membership = get_object_or_404(
        GroupMembership.objects.select_related("group", "user"),
        group=group,
        user=request.user,
        status=GroupMembership.Status.APPROVED,
    )

    # Find an active cycle in which this member participates.
    cycle = (
        AjoCycle.objects
        .filter(
            group=group,
            status=AjoCycle.Status.ACTIVE,
            participants__membership=membership,
            participants__status=CycleParticipant.Status.ACTIVE,
        )
        .order_by("-cycle_number")
        .first()
    )

    if not cycle:
        messages.error(
            request,
            "You do not have an active cycle available for contributions.",
        )
        return redirect(
            f"{reverse('groups:group_workspace', args=[group.id])}?tab=cycles"
        )

    participant = get_object_or_404(
        CycleParticipant,
        cycle=cycle,
        membership=membership,
        status=CycleParticipant.Status.ACTIVE,
    )

    ajo_round = (
        AjoRound.objects
        .filter(
            cycle=cycle,
            status=AjoRound.Status.ACTIVE,
        )
        .first()
    )

    if not ajo_round:
        messages.error(
            request,
            "There is currently no active contribution round.",
        )
        return redirect(
            f"{reverse('groups:group_workspace', args=[group.id])}?tab=cycles"
        )

    payment_details = (
        GroupPaymentDetails.objects
        .filter(group=group)
        .first()
    )

    if not payment_details:
        messages.error(
            request,
            "The group owner has not configured contribution bank details yet.",
        )
        return redirect(
            f"{reverse('groups:group_workspace', args=[group.id])}?tab=cycles"
        )

    submissions = (
        ContributionSubmission.objects
        .filter(
            ajo_round=ajo_round,
            participant=participant,
        )
        .order_by("-submitted_at")
    )

    verified_total = (
        submissions
        .filter(status=ContributionSubmission.Status.VERIFIED)
        .aggregate(total=Sum("amount"))["total"]
        or 0
    )

    pending_total = (
        submissions
        .filter(status=ContributionSubmission.Status.PENDING)
        .aggregate(total=Sum("amount"))["total"]
        or 0
    )

    outstanding = max(
        cycle.contribution_amount - verified_total - pending_total,
        0,
    )

    if request.method == "POST":
        form = ContributionSubmissionForm(
            request.POST,
            request.FILES,
        )

        if form.is_valid():

            try:
                submission = submit_contribution(
                    round_id=ajo_round.id,
                    participant_id=participant.id,
                    actor=request.user,
                    amount=form.cleaned_data["amount"],
                    payment_reference=form.cleaned_data["payment_reference"],
                    evidence=form.cleaned_data.get("evidence"),
                )

            except ValidationError as error:
                for error_message in error.messages:
                    form.add_error(None, error_message)

            else:
                # Notify the group owner, but avoid notifying the
                # same user when the owner makes their own submission.
                if group.owner_id != request.user.id:
                    create_group_notification(
                        group=group,
                        recipient=group.owner,
                        actor=request.user,
                        notification_type=(
                            GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED
                        ),
                        title="New contribution submitted",
                        message=(
                            f"{request.user.full_name} submitted a "
                            f"₦{submission.amount:,.2f} contribution "
                            f"for Cycle {cycle.cycle_number}, "
                            f"Round {ajo_round.round_number}."
                        ),
                    )

                messages.success(
                    request,
                    "Your contribution has been submitted and is awaiting verification.",
                )

                return redirect(
                    "groups:contribution_submit",
                    group_id=group.id,
                )

    else:
        form = ContributionSubmissionForm()

    context = {
        "group": group,
        "membership": membership,
        "cycle": cycle,
        "participant": participant,
        "ajo_round": ajo_round,
        "payment_details": payment_details,
        "form": form,
        "submissions": submissions,
        "verified_total": verified_total,
        "pending_total": pending_total,
        "outstanding": outstanding,
    }

    return render(
        request,
        "groups/contribution_submit.html",
        context,
    )

@login_required
def contribution_management(request, group_id):
    group = get_object_or_404(
        AjoGroup,
        pk=group_id,
        owner=request.user,
    )

    submissions = (
        ContributionSubmission.objects
        .filter(ajo_round__cycle__group=group)
        .select_related(
            "ajo_round__cycle",
            "participant__membership__user",
            "reviewed_by",
        )
        .prefetch_related("review_events")
        .order_by("-submitted_at")
    )

    pending_submissions = submissions.filter(
        status=ContributionSubmission.Status.PENDING
    )

    totals = submissions.aggregate(
        verified=Sum(
            "amount",
            filter=Q(
                status=ContributionSubmission.Status.VERIFIED
            ),
        ),
        pending=Sum(
            "amount",
            filter=Q(
                status=ContributionSubmission.Status.PENDING
            ),
        ),
        rejected=Sum(
            "amount",
            filter=Q(
                status=ContributionSubmission.Status.REJECTED
            ),
        ),
    )

    context = {
        "group": group,
        "submissions": submissions,
        "pending_submissions": pending_submissions,
        "pending_count": pending_submissions.count(),
        "verified_total": totals["verified"] or 0,
        "pending_total": totals["pending"] or 0,
        "rejected_total": totals["rejected"] or 0,
    }

    return render(
        request,
        "groups/contribution_management.html",
        context,
    )


@login_required
@require_POST
def verify_contribution(request, group_id, submission_id):
    group = get_object_or_404(
        AjoGroup,
        pk=group_id,
        owner=request.user,
    )

    get_object_or_404(
        ContributionSubmission,
        pk=submission_id,
        ajo_round__cycle__group=group,
    )

    try:
        submission = verify_contribution_submission(
            submission_id=submission_id,
            actor=request.user,
        )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        if submission.ajo_round.cycle.group_id != group.id:
            raise Http404

        messages.success(
            request,
            "Contribution successfully verified.",
        )

    return redirect(
        f"{reverse('groups:group_workspace', args=[group.id])}?tab=contributions"
    )


@login_required
@require_POST
def reject_contribution(request, group_id, submission_id):
    group = get_object_or_404(
        AjoGroup,
        pk=group_id,
        owner=request.user,
    )

    submission = get_object_or_404(
        ContributionSubmission,
        pk=submission_id,
        ajo_round__cycle__group=group,
    )

    form = ContributionRejectionForm(request.POST)

    if not form.is_valid():
        messages.error(
            request,
            " ".join(
                error
                for errors in form.errors.values()
                for error in errors
            ),
        )
        return redirect(
            f"{reverse('groups:group_workspace', args=[group.id])}?tab=contributions"
        )

    try:
        reject_contribution_submission(
            submission_id=submission.id,
            actor=request.user,
            reason=form.cleaned_data["reason"],
        )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(
            request,
            "Contribution rejected. The member has been notified.",
        )

    return redirect(
        f"{reverse('groups:group_workspace', args=[group.id])}?tab=contributions"
    )



@login_required
def download_contribution_evidence(request, group_id, submission_id):
    group = get_object_or_404(AjoGroup, pk=group_id)

    submission = get_object_or_404(
        ContributionSubmission.objects.select_related(
            "ajo_round__cycle__group",
            "participant__membership__user",
        ),
        pk=submission_id,
        ajo_round__cycle__group=group,
    )

    is_group_owner = group.owner_id == request.user.id
    is_submitter = (
        submission.participant.membership.user_id == request.user.id
    )

    if not (is_group_owner or is_submitter):
        raise Http404

    if not submission.evidence:
        raise Http404

    extension = ""
    if "." in submission.evidence.name:
        extension = "." + submission.evidence.name.rsplit(".", 1)[-1].lower()

    content_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".pdf": "application/pdf",
    }

    content_type = content_types.get(extension)

    if not content_type:
        raise Http404

    try:
        evidence_file = submission.evidence.open("rb")
    except (FileNotFoundError, OSError, ValueError):
        raise Http404

    view_inline = request.GET.get("view") == "1"

    response = FileResponse(
        evidence_file,
        as_attachment=not view_inline,
        filename=f"contribution-evidence-{submission.id}{extension}",
        content_type=content_type,
    )

    if view_inline:
        response["Content-Disposition"] = (
            f'inline; filename="contribution-evidence-{submission.id}{extension}"'
        )

    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    response["X-Frame-Options"] = "SAMEORIGIN"

    return response
@login_required
@require_POST
def record_round_payout(request, group_id, round_id):

    group = get_object_or_404(
        AjoGroup,
        pk=group_id,
        owner=request.user,
    )

    ajo_round = get_object_or_404(
        AjoRound,
        pk=round_id,
        cycle__group=group,
        record_source=AjoRound.RecordSource.PLATFORM,
    )

    form = PayoutRecordForm(
        request.POST,
        request.FILES,
    )

    if not form.is_valid():
        messages.error(
            request,
            "Please correct the payout details and try again.",
        )
        return redirect(
            f"{reverse('groups:group_workspace', args=[group.id])}?tab=payouts"
        )

    try:
        record_payout(
            round_id=ajo_round.id,
            actor=request.user,
            amount=form.cleaned_data["amount"],
            transfer_reference=form.cleaned_data["transfer_reference"],
            payout_date=form.cleaned_data["payout_date"],
            evidence=form.cleaned_data.get("evidence"),
        )

    except ValidationError as error:
        messages.error(
            request,
            " ".join(error.messages),
        )
    else:
        messages.success(
            request,
            "Payout recorded successfully. The recipient has been notified.",
        )

    return redirect(
        f"{reverse('groups:group_workspace', args=[group.id])}?tab=payouts"
    )

@login_required
@require_POST
def confirm_round_payout(request, group_id, payout_id):
    payout = get_object_or_404(
        Payout.objects.select_related(
            "ajo_round__cycle__group",
            "ajo_round__participant__membership__user",
        ),
        pk=payout_id,
        ajo_round__cycle__group_id=group_id,
    )

    try:
        confirm_payout(
            payout_id=payout.id,
            actor=request.user,
        )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(
            request,
            "Payout receipt confirmed successfully.",
        )

    return redirect(
        f"{reverse('groups:group_workspace', args=[group_id])}?tab=payouts"
    )


@login_required
@require_POST
def resolve_round_payout_dispute(request, group_id, payout_id):
    group = get_object_or_404(
        AjoGroup,
        pk=group_id,
        owner=request.user,
    )
    payout = get_object_or_404(
        Payout,
        pk=payout_id,
        ajo_round__cycle__group=group,
    )
    form = PayoutDisputeResolutionForm(request.POST)

    if not form.is_valid():
        messages.error(
            request,
            "Please choose an outcome and provide a clear resolution note.",
        )
        return redirect(
            f"{reverse('groups:group_workspace', args=[group.id])}?tab=payouts"
        )

    try:
        resolve_payout_dispute(
            payout_id=payout.id,
            actor=request.user,
            outcome=form.cleaned_data["outcome"],
            resolution_note=form.cleaned_data["resolution_note"],
        )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(
            request,
            "The payout dispute has been resolved. You can now record a replacement transfer if required.",
        )

    return redirect(
        f"{reverse('groups:group_workspace', args=[group.id])}?tab=payouts"
    )


@login_required
@require_POST
def dispute_round_payout(request, group_id, payout_id):
    payout = get_object_or_404(
        Payout.objects.select_related(
            "ajo_round__cycle__group",
            "ajo_round__participant__membership__user",
        ),
        pk=payout_id,
        ajo_round__cycle__group_id=group_id,
    )

    reason = request.POST.get("reason", "").strip()

    try:
        dispute_payout(
            payout_id=payout.id,
            actor=request.user,
            reason=reason,
        )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(
            request,
            "Your payout dispute has been submitted.",
        )

    return redirect(
        f"{reverse('groups:group_workspace', args=[group_id])}?tab=payouts"
    )


@login_required
def download_payout_evidence(request, group_id, payout_id):
    payout = get_object_or_404(
        Payout.objects.select_related(
            "ajo_round__cycle__group",
            "ajo_round__participant__membership__user",
        ),
        pk=payout_id,
        ajo_round__cycle__group_id=group_id,
    )

    group = payout.ajo_round.cycle.group

    is_group_owner = group.owner_id == request.user.id
    is_recipient = (
        payout.ajo_round.participant.membership.user_id == request.user.id
    )

    if not (is_group_owner or is_recipient):
        raise Http404

    if not payout.evidence:
        raise Http404

    extension = ""
    if "." in payout.evidence.name:
        extension = "." + payout.evidence.name.rsplit(".", 1)[-1].lower()

    content_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".pdf": "application/pdf",
    }

    content_type = content_types.get(extension)

    if not content_type:
        raise Http404

    try:
        evidence_file = payout.evidence.open("rb")
    except (FileNotFoundError, OSError, ValueError):
        raise Http404

    view_inline = request.GET.get("view") == "1"

    response = FileResponse(
        evidence_file,
        as_attachment=not view_inline,
        filename=f"payout-evidence-{payout.id}{extension}",
        content_type=content_type,
    )

    if view_inline:
        response["Content-Disposition"] = (
            f'inline; filename="payout-evidence-{payout.id}{extension}"'
        )

    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    response["X-Frame-Options"] = "SAMEORIGIN"

    return response