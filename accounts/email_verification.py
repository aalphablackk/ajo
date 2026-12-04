import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.http import urlencode
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "accounts.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        return f"{super()._make_hash_value(user, timestamp)}-{user.email_verified}"


email_verification_token = EmailVerificationTokenGenerator()


def send_email_verification(user, next_url=""):
    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    site_url = settings.SITE_URL.rstrip("/")
    verification_path = reverse(
        "accounts:verify_email",
        kwargs={"uidb64": uidb64, "token": token},
    )
    verification_query = urlencode({"next": next_url}) if next_url else ""
    verification_url = f"{site_url}{verification_path}"
    if verification_query:
        verification_url = f"{verification_url}?{verification_query}"
    context = {
        "user": user,
        "verification_url": verification_url,
        "logo_url": f"{site_url}{settings.STATIC_URL.rstrip('/')}/images/ajocircle-logo.png",
    }

    try:
        sent_count = send_mail(
            subject="Verify your AjoCircle email address",
            message=render_to_string("emails/email_verification.txt", context),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            html_message=render_to_string("emails/email_verification.html", context),
            fail_silently=False,
        )
        if sent_count != 1:
            logger.error(
                "Email verification backend did not accept message (user_id=%s)",
                user.pk,
            )
            return False
        return True
    except Exception:
        logger.exception(
            "Unable to send AjoCircle email verification (user_id=%s)",
            user.pk,
        )
        return False


def queue_email_verification(user, next_url=""):
    transaction.on_commit(
        lambda user=user, next_url=next_url: send_email_verification(
            user,
            next_url=next_url,
        )
    )
