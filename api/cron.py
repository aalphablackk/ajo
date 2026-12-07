"""Authenticated HTTP entrypoint used by Vercel Cron."""

import logging
import secrets

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from groups.reminders import send_due_contribution_reminders

logger = logging.getLogger(__name__)


@require_GET
def contribution_reminders_cron(request):
    """Run the existing idempotent reminder service after Bearer-token auth."""
    expected_token = settings.CRON_SECRET
    supplied_header = request.headers.get("Authorization", "")
    expected_header = f"Bearer {expected_token}"

    if not expected_token or not secrets.compare_digest(supplied_header, expected_header):
        return JsonResponse({"ok": False, "detail": "Forbidden."}, status=403)

    try:
        result = send_due_contribution_reminders()
    except Exception:
        logger.exception("Vercel contribution-reminder job failed.")
        return JsonResponse(
            {"ok": False, "detail": "Reminder processing failed."},
            status=500,
        )

    logger.info(
        "Vercel contribution reminders completed: checked_on=%s created=%s skipped=%s",
        result["checked_on"],
        result["created"],
        result["skipped"],
    )
    return JsonResponse(
        {
            "ok": True,
            "checked_on": result["checked_on"].isoformat(),
            "created": result["created"],
            "skipped": result["skipped"],
        }
    )
