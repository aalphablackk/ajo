import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse

logger = logging.getLogger(__name__)


def send_notification_email(notification):
    try:
        recipient = notification.recipient
        if not recipient or not recipient.email or not recipient.email_verified:
            return

        site_url = settings.SITE_URL.rstrip("/")
        context = {
            "recipient": recipient,
            "notification": notification,
            "group": notification.group,
            "notification_url": f"{site_url}{reverse('groups:notification_list')}",
            "logo_url": f"{site_url}{static('images/ajocircle-logo.png')}",
        }
        subject = f"{notification.title} | AjoCircle"
        text_body = render_to_string("emails/notification.txt", context)
        html_body = render_to_string("emails/notification.html", context)

        send_mail(
            subject=subject,
            message=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient.email],
            html_message=html_body,
            fail_silently=False,
        )
    except Exception:
        # Email delivery must not undo a committed Ajo record or notification.
        logger.exception(
            "Unable to deliver AjoCircle notification email (notification_id=%s)",
            notification.pk,
        )


def queue_notification_email(notification):
    transaction.on_commit(
        lambda notification=notification: send_notification_email(notification)
    )
