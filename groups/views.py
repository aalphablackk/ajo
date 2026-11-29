from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from django.urls import reverse
from django.views.decorators.http import require_POST
from .forms import AjoGroupForm, AjoCycleForm, AjoGroupCreationForm, ActivateNewCycleForm
from .models import AjoGroup, GroupMembership, GroupMembershipHistory,AjoCycle,CycleParticipant
from django.db.models import Count, Q
import random
from django.core.exceptions import ValidationError
from .services import activate_new_cycle

@login_required
def create_group(request):

    if request.method == "POST":
        form = AjoGroupCreationForm(request.POST)

        if form.is_valid():

            with transaction.atomic():

                # Create the group.
                group = form.save(commit=False)
                group.owner = request.user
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

                # Add the owner as the first cycle participant.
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

    memberships = (
        GroupMembership.objects
        .filter(user=request.user)
        .select_related("group")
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
            "participants__membership__user"
        )
        .order_by("-cycle_number")
        .distinct()
    )

    latest_cycle = cycles.first()

    # ---------------------------------------------------------
    # WORKSPACE TABS
    # ---------------------------------------------------------
    active_tab = request.GET.get("tab", "overview")

    allowed_tabs = {"overview", "cycles"}

    if is_owner:
        allowed_tabs.update({"members", "settings"})

    if active_tab not in allowed_tabs:
        active_tab = "overview"

    workspace_tabs = [
        {"id": "overview", "label": "Overview"},
        {"id": "cycles", "label": "Cycles"},
    ]

    if is_owner:
        workspace_tabs.insert(
            1,
            {
                "id": "members",
                "label": "Members",
                "count": pending_member_count,
            },
        )
        workspace_tabs.append(
            {"id": "settings", "label": "Settings"}
        )

    # ---------------------------------------------------------
    # SETTINGS FORM
    # ---------------------------------------------------------
    form = None

    if is_owner:
        if request.method == "POST" and request.POST.get("workspace_action") == "update_settings":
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

        elif active_tab == "settings":
            form = AjoGroupForm(instance=group)

    context = {
        "group": group,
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
            participants__membership=membership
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
            "participants__membership__user"
        )
        .order_by("cycle_number")
    )
    latest_cycle = (
        group.cycles
        .order_by("-cycle_number")
        .first()
    )
    return render(
        request,
        "groups/cycle_overview.html",
        {
            "group": group,
            "cycles": cycles,
            "membership": membership,
            "latest_cycle": latest_cycle,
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

    with transaction.atomic():

        group = get_object_or_404(
            AjoGroup.objects.select_for_update(),
            id=group_id,
            owner=request.user,
            status=AjoGroup.Status.DRAFT,
        )

        memberships = group.memberships.select_for_update()

        owner_membership = memberships.filter(
            user=request.user,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
        )

        if memberships.count() != 1 or not owner_membership.exists():
            messages.error(
                request,
                "This group cannot be deleted because it has membership history."
            )
            return redirect("groups:group_workspace", group_id=group.id)

        group_name = group.name
        group.delete()

    messages.success(
        request,
        f"{group_name} was deleted successfully."
    )

    return redirect("groups:my_groups")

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
                    messages.success(request, "Your new request has been submitted.")

        else:
            approved_count = group.memberships.filter(
                status=GroupMembership.Status.APPROVED
            ).count()

            if approved_count >= group.max_members:
                messages.error(request, "This group is already full.")
            else:
                GroupMembership.objects.create(
                    group=group,
                    user=request.user,
                    role=GroupMembership.Role.MEMBER,
                    status=GroupMembership.Status.PENDING,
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

            # Add the approved member to the initial cycle
            # if the cycle has not started yet.
            cycle = AjoCycle.objects.filter(
                group=group,
                cycle_number=1,
                status__in=[
                    AjoCycle.Status.DRAFT,
                    AjoCycle.Status.SETUP,
                    AjoCycle.Status.READY,
                ],
            ).first()

            if cycle:
                CycleParticipant.objects.get_or_create(
                    cycle=cycle,
                    membership=membership,
                    defaults={
                        "status": CycleParticipant.Status.ACTIVE,
                    },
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

            messages.success(
                request,
                "Payout rotation confirmed successfully. The arrangement is now locked."
            )

    return redirect(
        "groups:cycle_overview",
        group_id=group.id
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

    # Only a new cycle with a confirmed rotation can be activated.
    if (
        cycle.onboarding_type != AjoCycle.OnboardingType.NEW
        or cycle.status != AjoCycle.Status.READY
        or not cycle.rotation_confirmed_at
    ):
        messages.error(
            request,
            "This cycle is not eligible for activation.",
        )
        return redirect(
            "groups:cycle_overview",
            group_id=group.id,
        )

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
        form = ActivateNewCycleForm(request.POST)

        if form.is_valid():
            try:
                activate_new_cycle(
                    cycle_id=cycle.id,
                    actor=request.user,
                    first_payout_date=form.cleaned_data[
                        "first_payout_date"
                    ],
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
        },
    )