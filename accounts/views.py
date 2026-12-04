
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

from django.db.models import Count, Q

from groups.models import AjoGroup, GroupMembership, CycleParticipant, AjoCycle

from .forms import RegistrationForm, ProfileEditForm



def register_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":
        form = RegistrationForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "Your account has been created. You can now log in."
            )

            return redirect("accounts:login")
    else:
        form = RegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)

        if form.is_valid():
            user = form.get_user()
            login(request, user)

            messages.success(request, "Welcome back!")

            return redirect("accounts:dashboard")
    else:
        form = AuthenticationForm()

    return render(request, "accounts/login.html", {"form": form})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You have logged out successfully.")

    return redirect("accounts:login")




@login_required
def profile_edit_view(request):
    if request.method == "POST":
        form = ProfileEditForm(
            request.POST,
            request.FILES,
            instance=request.user,
        )
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile_edit")
    else:
        form = ProfileEditForm(instance=request.user)

    return render(
        request,
        "accounts/profile_edit.html",
        {"form": form},
    )

@login_required
def dashboard_view(request):
    memberships = (
        GroupMembership.objects
        .filter(
            user=request.user,
            status=GroupMembership.Status.APPROVED,
        )
        .select_related("group")
        .order_by("-joined_at")
    )

    owned_groups = AjoGroup.objects.filter(owner=request.user)

    pending_requests = GroupMembership.objects.filter(
        group__owner=request.user,
        status=GroupMembership.Status.PENDING,
    ).count()

    active_cycle_count = (
        CycleParticipant.objects
        .filter(
            membership__user=request.user,
            membership__status=GroupMembership.Status.APPROVED,
            status=CycleParticipant.Status.ACTIVE,
            cycle__status=AjoCycle.Status.ACTIVE,
        )
        .values("cycle_id")
        .distinct()
        .count()
    )

    recent_groups = memberships[:4]

    context = {
        "total_groups": memberships.count(),
        "owned_group_count": owned_groups.count(),
        "pending_requests": pending_requests,
        "active_cycle_count": active_cycle_count,
        "recent_groups": recent_groups,
    }

    return render(request, "accounts/dashboard.html", context)
