from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from groups.reminders import send_due_contribution_reminders


class Command(BaseCommand):
    help = (
        "Send scheduled AjoCircle contribution reminders. "
        "Run daily at 8:00 PM Africa/Lagos."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            dest="run_date",
            help="Override the local run date (YYYY-MM-DD), mainly for testing.",
        )

    def handle(self, *args, **options):
        run_date = options.get("run_date")
        if run_date:
            try:
                today = date.fromisoformat(run_date)
            except ValueError as exc:
                raise CommandError("Use --date in YYYY-MM-DD format.") from exc
        else:
            today = timezone.localdate()

        result = send_due_contribution_reminders(today=today)
        self.stdout.write(
            self.style.SUCCESS(
                "Contribution reminders processed for "
                f"{result['checked_on']}: "
                f"{result['created']} created, {result['skipped']} skipped."
            )
        )
