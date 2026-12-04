import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.urls import reverse

from .models import AjoOwnerAccessRequest

logger = logging.getLogger(__name__)


def notify_applicant_owner_request_received(request_id):
    """Confirm receipt so applicants know the request was saved."""
    try:
        owner_request = AjoOwnerAccessRequest.objects.get(pk=request_id)
        dashboard_url = settings.SITE_URL.rstrip("/") + reverse("accounts:dashboard")
        send_mail(
            subject="AjoCircle: we received your AjoCircle Owner request",
            message=(
                f"Hello {owner_request.full_name},\n\n"
                "Thank you for asking to become an AjoCircle Owner. "
                "We have received your request and it is now waiting for review.\n\n"
                "What happens next?\n"
                "1. Our team will review the information you submitted.\n"
                "2. We will email you when a decision has been made.\n"
                "3. If approved, you can create and manage your Ajo groups.\n\n"
                f"You can check your request status from your dashboard: {dashboard_url}\n\n"
                "Please do not send your password, PIN or bank verification details by email.\n\n"
                "Thank you,\nAjoCircle Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[owner_request.email],
            fail_silently=False,
        )
        return True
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
        send_mail(
            subject=f"AjoCircle | Owner access review needed: {owner_request.full_name}",
            message=(
                "A new Ajo Owner access request is waiting for your review.\n\n"
                f"Applicant: {owner_request.full_name}\n"
                f"Email: {owner_request.email}\n"
                f"Phone: {owner_request.phone_number}\n"
                f"Submitted: {owner_request.created_at.strftime('%d %b %Y, %H:%M %Z')}\n\n"
                "REASON FOR REQUEST\n"
                f"{owner_request.reason}\n\n"
                "RELEVANT EXPERIENCE\n"
                f"{owner_request.experience or 'Not provided'}\n\n"
                "Please review the application in the secure AjoCircle admin area. "
                "Sign in with your administrator account if prompted.\n"
                f"{admin_url}\n\n"
                "This is an automated platform notification.\nAjoCircle"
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
                f"Hello {owner_request.full_name},\n\n"
                "Good news — your request to become an AjoCircle Owner has been approved.\n\n"
                "You can now create and manage Ajo groups from your dashboard. "
                "Please keep your group information and payment details accurate, "
                "and make sure members can clearly understand your contribution rules.\n\n"
                "Go to your dashboard to get started:\n"
                f"{settings.SITE_URL.rstrip('/')}{reverse('accounts:dashboard')}\n\n"
                "Thank you for choosing AjoCircle.\nAjoCircle Team"
            )
            subject = "AjoCircle | Your Owner access is approved"
        else:
            message = (
                f"Hello {owner_request.full_name},\n\n"
                "Thank you for your interest in becoming an AjoCircle Owner. "
                "After reviewing your request, we are unable to approve it at this time.\n\n"
                "You may review the details you submitted and send a new request "
                "from your dashboard if you have additional information.\n"
            )
            if owner_request.admin_note:
                message += f"\nReview note: {owner_request.admin_note}\n"
            message += (
                "\nIf you need clarification, please contact the AjoCircle support team.\n\n"
                "Thank you,\nAjoCircle Team"
            )
            subject = "AjoCircle | Update on your Owner access request"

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
