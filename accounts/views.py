
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.core.cache import cache
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
import hashlib

from django.db import IntegrityError, transaction
from django.db.models import Count, Q

from groups.models import AjoGroup, GroupMembership, CycleParticipant, AjoCycle

from .forms import RegistrationForm, ProfileEditForm
from .email_verification import queue_email_verification, email_verification_token, send_email_verification



def register_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":
        form = RegistrationForm(request.POST)

        if form.is_valid():
            try:
                # The database unique constraint remains the final authority.
                # Catch a duplicate submitted in parallel with another request
                # and turn it into a normal form error instead of a 500 page.
                with transaction.atomic():
                    user = form.save()
            except IntegrityError:
                email = form.cleaned_data.get("email", "").strip().lower()
                UserModel = get_user_model()
                if UserModel.objects.filter(email__iexact=email).exists():
                    form.add_error(
                        "email",
                        "An account with this email already exists. Sign in or reset your password instead.",
                    )
                elif UserModel.objects.filter(
                    phone_number=form.cleaned_data.get("phone_number")
                ).exists():
                    form.add_error(
                        "phone_number",
                        "This phone number is already linked to another account.",
                    )
                else:
                    raise
            else:
                queue_email_verification(user)
                messages.success(
                    request,
                    "Your account has been created. Verify your email address before signing in. Check your inbox for the verification link."
                )

                return redirect("accounts:login")
    else:
        form = RegistrationForm()

    return render(request, "accounts/register.html", {"form": form})





class RateLimitedPasswordResetView(auth_views.PasswordResetView):
    def post(self, request, *args, **kwargs):
        remote_ip = request.META.get("REMOTE_ADDR", "unknown")
        digest = hashlib.sha256(remote_ip.encode("utf-8")).hexdigest()
        key = f"ajo:password-reset-attempts:{digest}"
        limit = settings.PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS

        if cache.get(key, 0) >= limit:
            # Keep the same response as a normal reset request to avoid
            # exposing whether an email address belongs to an account.
            return redirect(self.get_success_url())

        if not cache.add(
            key,
            1,
            timeout=settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS,
        ):
            try:
                cache.incr(key)
            except ValueError:
                cache.set(
                    key,
                    1,
                    timeout=settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS,
                )

        return super().post(request, *args, **kwargs)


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
        if request.user.email_verified:
            return redirect("accounts:dashboard")
        logout(request)

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)

        if _login_attempts_exceeded(request):
            form.add_error(
                None,
                "Too many unsuccessful sign-in attempts. Please wait before trying again.",
            )
        elif form.is_valid():
            user = form.get_user()
            cache.delete(_login_attempt_cache_key(request))

            if not user.email_verified:
                key = f"ajo:verification-resend:{user.pk}"
                if cache.add(key, 1, timeout=60):
                    if send_email_verification(user):
                        messages.warning(
                            request,
                            "Your email address is not verified yet. We have sent you a fresh verification link. Check your inbox and spam folder.",
                        )
                    else:
                        cache.delete(key)
                        messages.error(
                            request,
                            "Your email address is not verified and we could not send the verification email. Please try again shortly or contact support.",
                        )
                else:
                    messages.warning(
                        request,
                        "Your email address is not verified. Check your inbox for the verification link or wait a minute before requesting another.",
                    )
                form.add_error(None, "Verify your email address before signing in.")
            else:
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

    if user and email_verification_token.check_token(user, token):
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
        key = f"ajo:verification-resend:{request.user.pk}"
        if cache.add(key, 1, timeout=60):
            queue_email_verification(request.user)
            messages.success(request, "A new verification link has been sent to your email address.")
        else:
            messages.info(request, "Please wait a minute before requesting another verification email.")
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
    user = request.user
    attention_filter = Q(
        group__notifications__recipient=user,
        group__notifications__is_read=False,
    )

    memberships = (
        GroupMembership.objects
        .filter(
            user=user,
            status=GroupMembership.Status.APPROVED,
        )
        .select_related("group")
        .annotate(
            unread_notification_count=Count(
                "group__notifications",
                filter=attention_filter,
                distinct=True,
            ),
        )
        .order_by("-joined_at")
    )

    owned_groups = AjoGroup.objects.filter(owner=user)

    pending_requests = GroupMembership.objects.filter(
        group__owner=user,
        role=GroupMembership.Role.MEMBER,
        status=GroupMembership.Status.PENDING,
    ).count()

    # Build an actionable, group-by-group list. Pending requests are relevant
    # to owners; unread notifications are relevant to their recipients.
    groups_needing_attention = (
        AjoGroup.objects
        .filter(
            Q(owner=user)
            | Q(
                memberships__user=user,
                memberships__status=GroupMembership.Status.APPROVED,
            )
        )
        .annotate(
            pending_request_count=Count(
                "memberships",
                filter=Q(
                    memberships__role=GroupMembership.Role.MEMBER,
                    memberships__status=GroupMembership.Status.PENDING,
                ),
                distinct=True,
            ),
            unread_notification_count=Count(
                "notifications",
                filter=Q(
                    notifications__recipient=user,
                    notifications__is_read=False,
                ),
                distinct=True,
            ),
        )
        .filter(
            Q(pending_request_count__gt=0)
            | Q(unread_notification_count__gt=0)
        )
        .order_by(
            "-pending_request_count",
            "-unread_notification_count",
            "name",
        )
    )

    active_cycle_count = (
        CycleParticipant.objects
        .filter(
            membership__user=user,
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
        "groups_needing_attention": groups_needing_attention,
    }

    return render(request, "accounts/dashboard.html", context)
