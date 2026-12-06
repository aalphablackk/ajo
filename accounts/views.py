
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils.http import urlencode
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST, require_http_methods
from django.core.cache import cache
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode, url_has_allowed_host_and_scheme
import hashlib

from django.db import IntegrityError, transaction
from django.db.models import Count, Q

from groups.models import AjoGroup, GroupMembership, CycleParticipant, AjoCycle

from .forms import RegistrationForm, ProfileEditForm, AjoOwnerAccessRequestForm
from .models import AjoOwnerAccessRequest
from .services import submit_ajo_owner_request
from .notifications import (
    notify_admins_of_owner_request,
    notify_applicant_owner_request_received,
)
from .email_verification import email_verification_token, send_email_verification
from .dashboard_actions import get_dashboard_actions



def register_view(request):
    next_url = _safe_next_url(
        request,
        request.POST.get("next") or request.GET.get("next"),
    )
    if request.user.is_authenticated:
        return redirect(next_url or "accounts:dashboard")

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
                email_sent = send_email_verification(user, next_url=next_url)
                if email_sent:
                    messages.success(
                        request,
                        "Your account has been created. Verify your email address before signing in. Check your inbox and Spam/Junk folder for the verification link. If it lands in Spam/Junk, mark it as Not spam so future AjoCircle emails reach your inbox."
                    )
                else:
                    messages.warning(
                        request,
                        "Your account has been created, but we could not send the verification email. Try signing in again shortly to request another link, and check your inbox and Spam/Junk folder."
                    )

                return redirect(f"{reverse('accounts:login')}?{urlencode({'next': next_url})}" if next_url else "accounts:login")
    else:
        form = RegistrationForm()

    return render(request, "accounts/register.html", {"form": form, "next": next_url})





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


def _safe_next_url(request, candidate):
    """Return a same-site redirect target, or an empty string for unsafe input."""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return ""


def login_view(request):
    next_url = _safe_next_url(
        request,
        request.POST.get("next") or request.GET.get("next"),
    )

    if request.user.is_authenticated:
        if request.user.email_verified:
            return redirect(next_url or "accounts:dashboard")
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
                    if send_email_verification(user, next_url=next_url):
                        messages.warning(
                            request,
                            "Your email address is not verified yet. We have sent you a fresh verification link. Check your inbox and Spam/Junk folder. If it lands in Spam/Junk, mark it as Not spam so future AjoCircle emails reach your inbox.",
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
                        "Your email address is not verified. Check your inbox and Spam/Junk folder for the verification link, or wait a minute before requesting another.",
                    )
                form.add_error(None, "Verify your email address before signing in.")
            else:
                login(request, user)
                messages.success(request, "Welcome back!")
                return redirect(next_url or "accounts:dashboard")
        else:
            _record_login_failure(request)
    else:
        form = AuthenticationForm()

    return render(request, "accounts/login.html", {"form": form, "next": next_url})




@require_http_methods(["GET", "POST"])
def verify_email(request, uidb64, token):
    next_url = _safe_next_url(
        request,
        request.POST.get("next") or request.GET.get("next"),
    )
    login_url = reverse("accounts:login")
    if next_url:
        login_url = f"{login_url}?{urlencode({'next': next_url})}"

    UserModel = get_user_model()
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        user = UserModel.objects.get(pk=user_id)
    except (TypeError, ValueError, OverflowError, UserModel.DoesNotExist):
        user = None

    if user and user.email_verified:
        messages.info(request, "Your email address is already verified.")
        return redirect(login_url)

    if not user or not email_verification_token.check_token(user, token):
        messages.error(
            request,
            "This verification link is invalid or has expired. Sign in and request a new link.",
        )
        return redirect(login_url)

    if request.method == "POST":
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        messages.success(request, "Your email address has been verified.")
        return redirect(login_url)

    # Email security scanners often prefetch links with GET. Render an
    # explicit confirmation form and only change account state on POST.
    return render(
        request,
        "accounts/verify_email_confirm.html",
        {
            "uidb64": uidb64,
            "token": token,
            "next": next_url,
        },
    )


@login_required
@require_POST
def resend_email_verification(request):
    if request.user.email_verified:
        messages.info(request, "Your email address is already verified.")
    else:
        key = f"ajo:verification-resend:{request.user.pk}"
        if cache.add(key, 1, timeout=60):
            if send_email_verification(request.user):
                messages.success(request, "A new verification link has been sent to your email address. Check your inbox and Spam/Junk folder. If it lands in Spam/Junk, mark it as Not spam so future AjoCircle emails reach your inbox.")
            else:
                cache.delete(key)
                messages.error(
                    request,
                    "We could not send the verification email. Please try again shortly or contact support if the problem continues.",
                )
        else:
            messages.info(request, "Please wait a minute before requesting another verification email. Check your inbox and Spam/Junk folder for the latest link.")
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

    memberships = (
        GroupMembership.objects
        .filter(user=user, status=GroupMembership.Status.APPROVED)
        .select_related("group")
        .order_by("-joined_at")
    )
    owned_group_count = AjoGroup.objects.filter(owner=user).count()
    owned_groups = (
        AjoGroup.objects.filter(owner=user)
        .order_by("-updated_at")[:4]
    )

    owner_access_request = (
        AjoOwnerAccessRequest.objects
        .filter(user=user)
        .order_by("-created_at")
        .first()
    )
    has_owner_access = (
        user.is_superuser
        or AjoOwnerAccessRequest.objects.filter(
            user=user,
            status=AjoOwnerAccessRequest.Status.APPROVED,
        ).exists()
    )

    pending_requests = 0
    if has_owner_access:
        pending_requests = GroupMembership.objects.filter(
            group__owner=user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        ).count()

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

    context = {
        "total_groups": memberships.count(),
        "owned_group_count": owned_group_count,
        "pending_requests": pending_requests,
        "active_cycle_count": active_cycle_count,
        "recent_groups": memberships[:5],
        "owned_groups": owned_groups,
        "owner_access_request": owner_access_request,
        "has_owner_access": has_owner_access,
        "dashboard_actions": get_dashboard_actions(user),
    }
    return render(request, "accounts/dashboard.html", context)


@login_required
def owner_access_request_view(request):
    user = request.user

    if not user.email_verified:
        messages.warning(
            request,
            "Please verify your email before asking for owner access.",
        )
        return redirect("accounts:dashboard")

    if user.is_superuser or AjoOwnerAccessRequest.objects.filter(
        user=user,
        status=AjoOwnerAccessRequest.Status.APPROVED,
    ).exists():
        messages.info(request, "You already have permission to create Ajo groups.")
        return redirect("accounts:dashboard")

    latest_request = (
        AjoOwnerAccessRequest.objects
        .filter(user=user)
        .order_by("-created_at")
        .first()
    )

    if latest_request and latest_request.status == AjoOwnerAccessRequest.Status.PENDING:
        return render(
            request,
            "accounts/owner_access_request.html",
            {"owner_request": latest_request, "form": None},
        )

    if request.method == "POST":
        form = AjoOwnerAccessRequestForm(request.POST, user=user)
        if form.is_valid():
            try:
                owner_request = submit_ajo_owner_request(
                    user=user,
                    cleaned_data=form.cleaned_data,
                )
            except ValidationError as exc:
                form.add_error(None, exc.messages[0])
            else:
                transaction.on_commit(
                    lambda request_id=owner_request.pk: notify_admins_of_owner_request(request_id)
                )
                transaction.on_commit(
                    lambda request_id=owner_request.pk: notify_applicant_owner_request_received(request_id)
                )
                messages.success(
                    request,
                    "Your request has been sent. We will email you after it is reviewed.",
                )
                return redirect("accounts:dashboard")
    else:
        initial = None
        if latest_request and latest_request.status == AjoOwnerAccessRequest.Status.REJECTED:
            initial = {
                "full_name": latest_request.full_name,
                "email": latest_request.email,
                "phone_number": latest_request.phone_number,
                "reason": latest_request.reason,
                "experience": latest_request.experience,
            }
        form = AjoOwnerAccessRequestForm(user=user, initial=initial)

    return render(
        request,
        "accounts/owner_access_request.html",
        {"form": form, "owner_request": latest_request},
    )


# Public legal information and member support
from .models import SupportTicket, SupportMessage
from .support_forms import SupportTicketForm, SupportReplyForm


def privacy_policy_view(request):
    return render(request, "legal/privacy_policy.html")


def terms_of_service_view(request):
    return render(request, "legal/terms_of_service.html")


def support_ticket_list_view(request):
    if not request.user.is_authenticated:
        return render(request, "accounts/support/support_landing.html")
    tickets = SupportTicket.objects.filter(requester=request.user).order_by("-updated_at")
    return render(request, "accounts/support/ticket_list.html", {"tickets": tickets})


@login_required
def support_ticket_create_view(request):
    if request.method == "POST":
        form = SupportTicketForm(request.POST)
        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.requester = request.user
            ticket.save()
            messages.success(
                request,
                f"Your support request has been submitted. Reference: {str(ticket.reference)[:8].upper()}",
            )
            return redirect("accounts:support_ticket_detail", reference=ticket.reference)
    else:
        form = SupportTicketForm()
    return render(request, "accounts/support/ticket_form.html", {"form": form})


@login_required
def support_ticket_detail_view(request, reference):
    ticket = get_object_or_404(
        SupportTicket.objects.prefetch_related("messages__author"),
        reference=reference,
        requester=request.user,
    )
    reply_form = SupportReplyForm()
    visible_messages = ticket.messages.filter(is_internal=False)
    return render(request, "accounts/support/ticket_detail.html", {
        "ticket": ticket,
        "ticket_messages": visible_messages,
        "reply_form": reply_form,
    })


@login_required
@require_POST
def support_ticket_reply_view(request, reference):
    ticket = get_object_or_404(
        SupportTicket, reference=reference, requester=request.user
    )
    if ticket.status in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED):
        messages.error(request, "This ticket is closed. Open a new request if you still need help.")
        return redirect("accounts:support_ticket_detail", reference=reference)

    form = SupportReplyForm(request.POST)
    if form.is_valid():
        reply = form.save(commit=False)
        reply.ticket = ticket
        reply.author = request.user
        reply.is_staff_reply = False
        reply.save()
        if ticket.status == SupportTicket.Status.WAITING_USER:
            ticket.status = SupportTicket.Status.IN_PROGRESS
            ticket.save(update_fields=["status", "updated_at"])
        else:
            ticket.save(update_fields=["updated_at"])
        messages.success(request, "Your reply has been added.")
    else:
        messages.error(request, form.errors.get("message", ["Please check your reply."])[0])
    return redirect("accounts:support_ticket_detail", reference=reference)
