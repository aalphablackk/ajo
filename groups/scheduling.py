
import calendar
from datetime import date, timedelta

from django.core.exceptions import ValidationError

from .models import AjoGroup


def calculate_payout_dates(*, start_date, frequency, number_of_rounds):
    """
    Generate payout dates from the confirmed first payout date.

    Monthly dates preserve the original day of the month.
    If a month is shorter, use its final valid day.
    Each monthly date is calculated from the original start date,
    preventing date drift after a shortened month.
    """

    if not isinstance(start_date, date):
        raise ValidationError("A valid first payout date is required.")

    if not isinstance(number_of_rounds, int) or isinstance(
        number_of_rounds, bool
    ):
        raise ValidationError("The number of rounds must be a whole number.")

    if number_of_rounds < 1:
        raise ValidationError("At least one payout round is required.")

    if frequency == AjoGroup.Frequency.DAILY:
        interval_days = 1

    elif frequency == AjoGroup.Frequency.WEEKLY:
        interval_days = 7

    elif frequency == AjoGroup.Frequency.BIWEEKLY:
        interval_days = 14

    elif frequency == AjoGroup.Frequency.MONTHLY:
        dates = []

        for month_offset in range(number_of_rounds):
            month_index = start_date.month - 1 + month_offset
            year = start_date.year + month_index // 12
            month = month_index % 12 + 1

            last_day = calendar.monthrange(year, month)[1]
            day = min(start_date.day, last_day)

            dates.append(date(year, month, day))

        return dates

    else:
        raise ValidationError("Unsupported payout frequency.")

    return [
        start_date + timedelta(days=interval_days * offset)
        for offset in range(number_of_rounds)
    ]
