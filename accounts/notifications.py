import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.urls import reverse

from .models import AjoOwnerAccessRequest

logger = logging.getLogger(__name__)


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
            "admin:accounts_ajoowneraccessrequest_changelist"
        )
        send_mail(
            subject="AjoCircle: new owner access request",
            message=(
                f"{owner_request.full_name} has asked for permission to create Ajo groups.\n\n"
                f"Email: {owner_request.email}\n"
                f"Phone: {owner_request.phone_number}\n"
                f"Submitted: {owner_request.created_at.strftime('%d %b %Y, %H:%M %Z')}\n\n"
                f"Why they want to manage a group:\n{owner_request.reason}\n\n"
                f"Experience:\n{owner_request.experience or 'Not provided'}\n\n"
                f"Review the request in the admin area: {admin_url}"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipients,
            fail_silently=False,
        )
        return True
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

        if owner_request.status == AjoOwnerAccessRequest.Status.APPROVED:
            message = (
                "Your request has been approved. You can now create and manage Ajo groups "
                "from your AjoCircle dashboard."
            )
            subject = "AjoCircle: owner access approved"
        else:
            message = (
                "Your request was not approved at this time. You can review your details "
                "and submit a new request from your dashboard."
            )
            if owner_request.admin_note:
                message += f"\n\nNote: {owner_request.admin_note}"
            subject = "AjoCircle: owner access request update"

        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[owner_request.email],
            fail_silently=False,
        )
        return True
    except Exception:
        logger.exception("Could not send decision notice for owner request %s.", request_id)
        return False
