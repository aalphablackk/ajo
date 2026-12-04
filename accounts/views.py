
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.core.cache import cache
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
import hashlib

from django.db.models import Count, Q

from groups.models import AjoGroup, GroupMembership, CycleParticipant, AjoCycle

from .forms import RegistrationForm, ProfileEditForm
from .email_verification import queue_email_verification



def register_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":
        form = RegistrationForm(request.POST)

        if form.is_valid():
            user = form.save()
            queue_email_verification(user)

            messages.success(
                request,
                "Your account has been created. Check your email for a verification link. You can sign in while verification is pending."
            )

            return redirect("accounts:login")
    else:
        form = RegistrationForm()

    return render(request, "accounts/register.html", {"form": form})





def _login_attempt_cache_key(request):
    remote_ip = request.META.get("REMOTE_ADDR", "unknown")
    digest = hashlib.sha256(remote_ip.encode("utf-8")).hexdigest()
    return f"ajo:login-attempts:{digest}"


def _login_attempts_exceeded(request):
    return cache.get(_login_attempt_cache_key(request), 0) >= settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS


def _record_login_failure(request):
    key = _login_attempt_cache_key(request)
    if not cache.add(key, 1, timeout=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS):
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)

        if _login_attempts_exceeded(request):
            form.add_error(
                None,
                "Too many unsuccessful sign-in attempts. Please wait before trying again.",
            )
        elif form.is_valid():
            cache.delete(_login_attempt_cache_key(request))
            user = form.get_user()
            login(request, user)

            messages.success(request, "Welcome back!")

            return redirect("accounts:dashboard")
        else:
            _record_login_failure(request)
    else:
        form = AuthenticationForm()

    return render(request, "accounts/login.html", {"form": form})





def verify_email(request, uidb64, token):
    UserModel = get_user_model()
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        user = UserModel.objects.get(pk=user_id)
    except (TypeError, ValueError, OverflowError, UserModel.DoesNotExist):
        user = None

    if user and default_token_generator.check_token(user, token):
        if not user.email_verified:
            user.email_verified = True
            user.save(update_fields=["email_verified"])
        messages.success(request, "Your email address has been verified.")
    else:
        messages.error(
            request,
            "This verification link is invalid or has expired. Sign in and request a new link.",
        )

    return redirect("accounts:login")


@login_required
@require_POST
def resend_email_verification(request):
    if request.user.email_verified:
        messages.info(request, "Your email address is already verified.")
    else:
        queue_email_verification(request.user)
        messages.success(request, "A new verification link has been sent to your email address.")
    return redirect("accounts:profile_edit")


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
