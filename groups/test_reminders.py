from datetime import date, timedelta
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase

from .models import (
    AjoCycle,
    AjoGroup,
    AjoRound,
    ContributionReminder,
    ContributionSubmission,
    GroupPaymentDetailsHistory,
    CycleParticipant,
    GroupMembership,
    GroupNotification,
)
from .reminders import reminder_stage_for_round
from .tests import GroupTestBase


class ReminderStageCalculationTests(TestCase):
    def test_daily_cycle_only_reminds_on_deadline(self):
        due_date = date(2026, 12, 10)

        self.assertEqual(
            reminder_stage_for_round(
                frequency="daily",
                scheduled_date=due_date,
                today=due_date,
            ),
            ContributionReminder.ReminderType.DUE,
        )
        self.assertIsNone(
            reminder_stage_for_round(
                frequency="daily",
                scheduled_date=due_date,
                today=due_date - timedelta(days=2),
            )
        )
        self.assertIsNone(
            reminder_stage_for_round(
                frequency="daily",
                scheduled_date=due_date,
                today=due_date + timedelta(days=3),
            )
        )

    def test_non_daily_cycle_has_pre_due_due_and_overdue_stages(self):
        due_date = date(2026, 12, 10)

        expected = [
            (due_date - timedelta(days=2), ContributionReminder.ReminderType.UPCOMING),
            (due_date, ContributionReminder.ReminderType.DUE),
            (due_date + timedelta(days=3), ContributionReminder.ReminderType.OVERDUE),
        ]
        for run_date, stage in expected:
            with self.subTest(run_date=run_date):
                self.assertEqual(
                    reminder_stage_for_round(
                        frequency="weekly",
                        scheduled_date=due_date,
                        today=run_date,
                    ),
                    stage,
                )

    def test_missing_scheduled_date_has_no_reminder(self):
        self.assertIsNone(
            reminder_stage_for_round(
                frequency="monthly",
                scheduled_date=None,
                today=date(2026, 12, 10),
            )
        )


class ContributionReminderCommandTests(GroupTestBase):
    def setUp(self):
        super().setUp()
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.frequency = AjoGroup.Frequency.MONTHLY
        self.cycle.save(update_fields=["status", "frequency"])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = self.cycle.created_at
        self.member_membership.save(
            update_fields=["status", "reviewed_by", "reviewed_at"]
        )
        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        self.ajo_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.cycle.participants.get(membership=self.owner_membership),
            record_source=AjoRound.RecordSource.PLATFORM,
            scheduled_date=date(2026, 12, 10),
            status=AjoRound.Status.ACTIVE,
            contributions_open=True,
        )

    def run_reminders(self, run_date):
        call_command(
            "send_contribution_reminders",
            "--date",
            run_date.isoformat(),
            verbosity=0,
        )

    def test_command_creates_one_notification_per_owing_active_participant(self):
        self.run_reminders(date(2026, 12, 8))

        self.assertEqual(
            GroupNotification.objects.filter(
                notification_type=GroupNotification.NotificationType.CONTRIBUTION_REMINDER
            ).count(),
            2,
        )
        self.assertEqual(
            ContributionReminder.objects.filter(
                ajo_round=self.ajo_round,
                reminder_type=ContributionReminder.ReminderType.UPCOMING,
            ).count(),
            2,
        )

    def test_participant_with_full_pending_submission_is_not_reminded(self):
        payment_history = GroupPaymentDetailsHistory.objects.create(
            group=self.group,
            version=1,
            new_bank_name="Test Bank",
            new_account_name="Group Owner",
            new_account_number="1234567890",
            changed_by=self.owner,
            reason="Reminder test fixture",
        )
        ContributionSubmission.objects.create(
            ajo_round=self.ajo_round,
            participant=self.member_participant,
            payment_details_history=payment_history,
            amount=Decimal("10000.00"),
            payment_reference="REMINDER-PAID-MEMBER",
            status=ContributionSubmission.Status.PENDING,
        )

        self.run_reminders(date(2026, 12, 8))

        member_reminder_exists = ContributionReminder.objects.filter(
            ajo_round=self.ajo_round,
            participant=self.member_participant,
            reminder_type=ContributionReminder.ReminderType.UPCOMING,
        ).exists()
        self.assertFalse(member_reminder_exists)
        self.assertEqual(
            GroupNotification.objects.filter(
                notification_type=GroupNotification.NotificationType.CONTRIBUTION_REMINDER
            ).count(),
            1,
        )

    def test_repeated_command_run_does_not_duplicate_reminders(self):
        run_date = date(2026, 12, 8)
        self.run_reminders(run_date)
        self.run_reminders(run_date)

        self.assertEqual(
            GroupNotification.objects.filter(
                notification_type=GroupNotification.NotificationType.CONTRIBUTION_REMINDER
            ).count(),
            2,
        )

    def test_overdue_reminder_is_created_once_three_days_after_deadline(self):
        run_date = date(2026, 12, 13)
        self.run_reminders(run_date)
        self.run_reminders(run_date)

        self.assertEqual(
            ContributionReminder.objects.filter(
                ajo_round=self.ajo_round,
                reminder_type=ContributionReminder.ReminderType.OVERDUE,
            ).count(),
            2,
        )

    def test_historical_rounds_are_not_reminded(self):
        self.ajo_round.record_source = AjoRound.RecordSource.HISTORICAL
        self.ajo_round.save(update_fields=["record_source"])

        self.run_reminders(date(2026, 12, 8))

        self.assertFalse(
            GroupNotification.objects.filter(
                notification_type=GroupNotification.NotificationType.CONTRIBUTION_REMINDER
            ).exists()
        )

    def test_inactive_cycle_is_not_reminded(self):
        self.cycle.status = AjoCycle.Status.PAUSED
        self.cycle.save(update_fields=["status"])

        self.run_reminders(date(2026, 12, 8))

        self.assertFalse(
            GroupNotification.objects.filter(
                notification_type=GroupNotification.NotificationType.CONTRIBUTION_REMINDER
            ).exists()
        )
