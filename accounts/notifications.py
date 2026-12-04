import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from .models import AjoOwnerAccessRequest

logger = logging.getLogger(__name__)


def _owner_email_context(owner_request, **extra):
    site_url = settings.SITE_URL.rstrip("/")
    context = {
        "owner_request": owner_request,
        "logo_url": f"{site_url}{settings.STATIC_URL.rstrip('/')}/images/ajocircle-logo.png",
    }
    context.update(extra)
    return context


def _send_owner_access_email(*, subject, template_name, context, recipients):
    """Send a branded HTML email with a readable plain-text alternative."""
    text_body = render_to_string(f"emails/{template_name}.txt", context)
    html_body = render_to_string(f"emails/{template_name}.html", context)
    sent_count = send_mail(
        subject=subject,
        message=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipients,
        html_message=html_body,
        fail_silently=False,
    )
    return sent_count == len(recipients)


def notify_applicant_owner_request_received(request_id):
    """Confirm receipt so applicants know the request was saved."""
    try:
        owner_request = AjoOwnerAccessRequest.objects.get(pk=request_id)
        dashboard_url = settings.SITE_URL.rstrip("/") + reverse("accounts:dashboard")
        context = _owner_email_context(
            owner_request,
            dashboard_url=dashboard_url,
        )
        return _send_owner_access_email(
            subject="AjoCircle: we received your AjoCircle Owner request",
            template_name="owner_access_received",
            context=context,
            recipients=[owner_request.email],
        )
    except Exception:
        logger.exception("Could not send receipt notice for owner request %s.", request_id)
        return False


def notify_admins_of_owner_request(request_id):
    try:
        owner_request = AjoOwnerAccessRequest.objects.select_related("user").get(pk=request_id)
        User = get_user_model()
        recipients = list(
            User.objects.filter(
                is_active=True,
                is_superuser=True,
            ).exclude(email="").values_list("email", flat=True)
        )
        if not recipients:
            logger.warning(
                "Owner request %s was submitted, but no active superuser email was found.",
                request_id,
            )
            return False

        admin_url = settings.SITE_URL.rstrip("/") + reverse(
            "admin:accounts_ajoowneraccessrequest_change",
            args=[owner_request.pk],
        )
        context = _owner_email_context(
            owner_request,
            admin_url=admin_url,
        )
        return _send_owner_access_email(
            subject=f"AjoCircle | Owner access review needed: {owner_request.full_name}",
            template_name="owner_access_admin",
            context=context,
            recipients=recipients,
        )
    except Exception:
        logger.exception("Could not send admin notice for owner request %s.", request_id)
        return False


def notify_owner_request_decision(request_id):
    try:
        owner_request = AjoOwnerAccessRequest.objects.select_related("user").get(pk=request_id)
        if owner_request.status not in (
            AjoOwnerAccessRequest.Status.APPROVED,
            AjoOwnerAccessRequest.Status.REJECTED,
        ):
            return False

        is_approved = owner_request.status == AjoOwnerAccessRequest.Status.APPROVED
        dashboard_url = settings.SITE_URL.rstrip("/") + reverse("accounts:dashboard")
        context = _owner_email_context(
            owner_request,
            dashboard_url=dashboard_url,
            is_approved=is_approved,
        )
        if is_approved:
            subject = "AjoCircle | Your Owner access is approved"
        else:
            subject = "AjoCircle | Update on your Owner access request"

        return _send_owner_access_email(
            subject=subject,
            template_name="owner_access_decision",
            context=context,
            recipients=[owner_request.email],
        )
    except Exception:
        logger.exception("Could not send decision notice for owner request %s.", request_id)
        return False
