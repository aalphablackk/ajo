from django.contrib.auth import get_user_model
from django.test import TestCase
from django.db import connection
from django.test.utils import CaptureQueriesContext
from unittest.mock import patch
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from groups.models import (
    AjoCycle,
    AjoGroup,
    AjoRound,
    ContributionSubmission,
    CycleParticipant,
    GroupMembership,
    GroupPaymentDetailsHistory,
    GroupNotification,
    HistoricalImportBatch,
    HistoricalRecordReview,
    Payout,
)

from .dashboard_actions import get_dashboard_actions

User = get_user_model()


class DashboardActionCentreTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            email="action-owner@example.com",
            full_name="Action Owner",
            password="StrongPassword!2026",
        )
        cls.member = User.objects.create_user(
            email="action-member@example.com",
            full_name="Action Member",
            password="StrongPassword!2026",
        )
        cls.other_user = User.objects.create_user(
            email="action-other@example.com",
            full_name="Other User",
            password="StrongPassword!2026",
        )
        cls.group = AjoGroup.objects.create(
            owner=cls.owner,
            name="Action Centre Ajo",
            contribution_amount="5000.00",
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=5,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )
        cls.owner_membership = GroupMembership.objects.create(
            group=cls.group,
            user=cls.owner,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
        )
        cls.member_membership = GroupMembership.objects.create(
            group=cls.group,
            user=cls.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        cls.cycle = AjoCycle.objects.create(
            group=cls.group,
            cycle_number=1,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount="5000.00",
            frequency=AjoGroup.Frequency.MONTHLY,
            status=AjoCycle.Status.ACTIVE,
        )
        cls.participant = CycleParticipant.objects.create(
            cycle=cls.cycle,
            membership=cls.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )
        cls.ajo_round = AjoRound.objects.create(
            cycle=cls.cycle,
            round_number=1,
            participant=cls.participant,
            record_source=AjoRound.RecordSource.PLATFORM,
            status=AjoRound.Status.ACTIVE,
        )

    def _actions(self, user):
        return get_dashboard_actions(user)

    def test_owner_sees_pending_membership_and_contribution_actions(self):
        GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        payment_history = GroupPaymentDetailsHistory.objects.create(
            group=self.group,
            version=1,
            new_bank_name="Test Bank",
            new_account_name=self.owner.full_name,
            new_account_number="0123456789",
            changed_by=self.owner,
            reason="Initial payment setup",
        )
        ContributionSubmission.objects.create(
            ajo_round=self.ajo_round,
            participant=self.participant,
            payment_details_history=payment_history,
            amount="5000.00",
            payment_reference="ACTION-CONTRIB-001",
            status=ContributionSubmission.Status.PENDING,
        )

        actions = self._actions(self.owner)
        by_key = {item["key"]: item for item in actions}

        self.assertEqual(by_key["membership_requests"]["count"], 1)
        self.assertEqual(by_key["contribution_reviews"]["count"], 1)
        self.assertIn("#membership-request-", by_key["membership_requests"]["url"])
        self.assertIn("#contribution-submission-", by_key["contribution_reviews"]["url"])
        self.assertEqual(by_key["membership_requests"]["member_name"], "Other User")
        self.assertEqual(by_key["contribution_reviews"]["member_name"], "Action Member")

    def test_owner_sees_disputed_payout_until_it_is_resolved(self):
        payout = Payout.objects.create(
            ajo_round=self.ajo_round,
            amount="5000.00",
            transfer_reference="ACTION-PAYOUT-001",
            payout_date="2026-12-01",
            recorded_by=self.owner,
            status=Payout.Status.DISPUTED,
            disputed_at="2026-12-02T10:00:00Z",
            dispute_reason="Recipient has not received the transfer.",
        )

        actions = self._actions(self.owner)
        dispute_action = next(
            item for item in actions if item["key"] == "payout_disputes"
        )
        self.assertEqual(dispute_action["count"], 1)
        self.assertIn(f"#payout-attempt-{payout.pk}", dispute_action["url"])
        self.assertEqual(dispute_action["member_name"], "Action Member")

        payout.status = Payout.Status.FAILED
        payout.resolved_at = "2026-12-03T10:00:00Z"
        payout.resolution_note = "Transfer confirmed as failed."
        payout.save(update_fields=["status", "resolved_at", "resolution_note"])

        self.assertFalse(
            any(item["key"] == "payout_disputes" for item in self._actions(self.owner))
        )

    def test_later_confirmed_payout_closes_older_dispute_action(self):
        disputed_attempt = Payout.objects.create(
            ajo_round=self.ajo_round,
            amount="40000.00",
            transfer_reference="ACTION-PAYOUT-DISPUTED-OLD",
            payout_date="2026-12-01",
            recorded_by=self.owner,
            status=Payout.Status.DISPUTED,
            disputed_at="2026-12-01T15:10:00Z",
            dispute_reason="Recipient reported not receiving the transfer.",
        )

        self.assertTrue(
            any(item["key"] == "payout_disputes" for item in self._actions(self.owner))
        )

        confirmed_replacement = Payout.objects.create(
            ajo_round=self.ajo_round,
            amount="40000.00",
            transfer_reference="ACTION-PAYOUT-CONFIRMED-NEW",
            payout_date="2026-12-01",
            recorded_by=self.owner,
            status=Payout.Status.CONFIRMED,
            confirmed_at="2026-12-01T18:33:00Z",
        )

        self.assertGreater(confirmed_replacement.recorded_at, disputed_attempt.recorded_at)
        self.assertEqual(disputed_attempt.status, Payout.Status.DISPUTED)
        self.assertTrue(Payout.objects.filter(pk=disputed_attempt.pk).exists())
        self.assertFalse(
            any(item["key"] == "payout_disputes" for item in self._actions(self.owner))
        )

    def test_recipient_sees_only_their_awaiting_confirmation_payout(self):
        payout = Payout.objects.create(
            ajo_round=self.ajo_round,
            amount="5000.00",
            transfer_reference="ACTION-PAYOUT-002",
            payout_date="2026-12-01",
            recorded_by=self.owner,
            status=Payout.Status.AWAITING_CONFIRMATION,
        )

        member_actions = self._actions(self.member)
        payout_action = next(
            item for item in member_actions if item["key"] == "payout_confirmations"
        )
        self.assertEqual(payout_action["count"], 1)

        other_actions = self._actions(self.other_user)
        self.assertFalse(
            any(item["key"] == "payout_confirmations" for item in other_actions)
        )

        payout.status = Payout.Status.CONFIRMED
        payout.confirmed_at = "2026-12-03T10:00:00Z"
        payout.save(update_fields=["status", "confirmed_at"])
        self.assertFalse(
            any(
                item["key"] == "payout_confirmations"
                for item in self._actions(self.member)
            )
        )

    def test_member_historical_review_is_visible_and_links_to_existing_review(self):
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.SETUP
        self.cycle.save(update_fields=["onboarding_type", "status"])
        batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
            status=HistoricalImportBatch.Status.REVIEW,
            created_by=self.owner,
        )
        HistoricalRecordReview.objects.create(
            batch=batch,
            participant=self.participant,
            status=HistoricalRecordReview.Status.PENDING,
        )

        actions = self._actions(self.member)
        review_action = next(
            item for item in actions if item["key"] == "historical_reviews"
        )
        self.assertEqual(review_action["count"], 1)
        self.assertEqual(
            review_action["url"],
            reverse(
                "groups:review_historical_import",
                args=[self.group.id, self.cycle.id],
            ),
        )

    def test_owner_historical_dispute_is_visible_until_member_review_is_requested(self):
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.SETUP
        self.cycle.save(update_fields=["onboarding_type", "status"])
        batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
            status=HistoricalImportBatch.Status.DISPUTED,
            created_by=self.owner,
        )
        HistoricalRecordReview.objects.create(
            batch=batch,
            participant=self.participant,
            status=HistoricalRecordReview.Status.DISPUTED,
            dispute_reason="The imported payout date is incorrect.",
        )

        actions = self._actions(self.owner)
        dispute_action = next(
            item for item in actions if item["key"] == "historical_disputes"
        )
        self.assertEqual(dispute_action["count"], 1)
        self.assertEqual(dispute_action["member_name"], "Action Member")
        self.assertEqual(dispute_action["cycle_number"], 1)
        self.assertEqual(
            dispute_action["url"],
            reverse(
                "groups:resolve_historical_import_disputes",
                args=[self.group.id, self.cycle.id],
            ),
        )

    def test_member_does_not_see_owner_only_review_actions(self):
        GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        payment_history = GroupPaymentDetailsHistory.objects.create(
            group=self.group,
            version=1,
            new_bank_name="Test Bank",
            new_account_name=self.owner.full_name,
            new_account_number="0123456789",
            changed_by=self.owner,
            reason="Initial payment setup",
        )
        ContributionSubmission.objects.create(
            ajo_round=self.ajo_round,
            participant=self.participant,
            payment_details_history=payment_history,
            amount="5000.00",
            payment_reference="ACTION-CONTRIB-ROLE-001",
            status=ContributionSubmission.Status.PENDING,
        )

        member_action_keys = {
            item["key"] for item in self._actions(self.member)
        }
        self.assertNotIn("membership_requests", member_action_keys)
        self.assertNotIn("contribution_reviews", member_action_keys)

    def test_read_notifications_do_not_hide_pending_workflow_actions(self):
        GroupNotification.objects.create(
            group=self.group,
            recipient=self.owner,
            notification_type=GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED,
            title="Contribution submitted",
            message="A contribution is awaiting verification.",
            is_read=True,
        )
        payment_history = GroupPaymentDetailsHistory.objects.create(
            group=self.group,
            version=1,
            new_bank_name="Test Bank",
            new_account_name=self.owner.full_name,
            new_account_number="0123456789",
            changed_by=self.owner,
            reason="Initial payment setup",
        )
        ContributionSubmission.objects.create(
            ajo_round=self.ajo_round,
            participant=self.participant,
            payment_details_history=payment_history,
            amount="5000.00",
            payment_reference="ACTION-CONTRIB-READ-001",
            status=ContributionSubmission.Status.PENDING,
        )

        actions = self._actions(self.owner)
        self.assertTrue(
            any(item["key"] == "contribution_reviews" for item in actions)
        )


    def test_owner_sees_overdue_contribution_using_reminder_threshold_and_balance(self):
        self.ajo_round.scheduled_date = timezone.localdate() - timedelta(days=5)
        self.ajo_round.save(update_fields=["scheduled_date"])
        payment_history = GroupPaymentDetailsHistory.objects.create(
            group=self.group,
            version=1,
            new_bank_name="Test Bank",
            new_account_name=self.owner.full_name,
            new_account_number="0123456789",
            changed_by=self.owner,
            reason="Initial payment setup",
        )
        ContributionSubmission.objects.create(
            ajo_round=self.ajo_round,
            participant=self.participant,
            payment_details_history=payment_history,
            amount="2000.00",
            payment_reference="ACTION-OVERDUE-PARTIAL",
            status=ContributionSubmission.Status.PENDING,
        )

        action = next(
            item for item in self._actions(self.owner)
            if item["key"] == "overdue_contributions"
        )
        self.assertEqual(action["member_name"], "Action Member")
        self.assertEqual(action["cycle_number"], 1)
        self.assertEqual(action["round_number"], 1)
        self.assertIn("₦3,000.00", action["detail"])
        self.assertIn("?tab=contributions#contribution-management", action["url"])
        self.assertFalse(
            any(
                item["key"] == "overdue_contributions"
                for item in self._actions(self.member)
            )
        )

    def test_pending_and_verified_submissions_prevent_false_overdue_action(self):
        self.ajo_round.scheduled_date = timezone.localdate() - timedelta(days=5)
        self.ajo_round.save(update_fields=["scheduled_date"])
        payment_history = GroupPaymentDetailsHistory.objects.create(
            group=self.group,
            version=1,
            new_bank_name="Test Bank",
            new_account_name=self.owner.full_name,
            new_account_number="0123456789",
            changed_by=self.owner,
            reason="Initial payment setup",
        )
        ContributionSubmission.objects.create(
            ajo_round=self.ajo_round,
            participant=self.participant,
            payment_details_history=payment_history,
            amount="5000.00",
            payment_reference="ACTION-OVERDUE-FULL-PENDING",
            status=ContributionSubmission.Status.PENDING,
        )
        ContributionSubmission.objects.create(
            ajo_round=self.ajo_round,
            participant=self.participant,
            payment_details_history=payment_history,
            amount="3000.00",
            payment_reference="ACTION-OVERDUE-VERIFIED",
            status=ContributionSubmission.Status.VERIFIED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )
        self.assertFalse(
            any(
                item["key"] == "overdue_contributions"
                for item in self._actions(self.owner)
            )
        )

    def test_daily_frequency_does_not_create_overdue_action(self):
        self.cycle.frequency = AjoGroup.Frequency.DAILY
        self.cycle.save(update_fields=["frequency"])
        self.ajo_round.scheduled_date = timezone.localdate() - timedelta(days=5)
        self.ajo_round.save(update_fields=["scheduled_date"])
        self.assertFalse(
            any(
                item["key"] == "overdue_contributions"
                for item in self._actions(self.owner)
            )
        )

    def test_round_progression_respects_next_round_scheduled_date(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        next_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=2,
            participant=self.participant,
            record_source=AjoRound.RecordSource.PLATFORM,
            status=AjoRound.Status.UPCOMING,
            scheduled_date=tomorrow,
        )
        self.assertFalse(
            any(
                item["key"] == "round_progression"
                for item in self._actions(self.owner)
            )
        )

        next_round.scheduled_date = timezone.localdate() - timedelta(days=1)
        next_round.save(update_fields=["scheduled_date"])
        action = next(
            item for item in self._actions(self.owner)
            if item["key"] == "round_progression"
        )
        self.assertEqual(action["member_name"], "Action Member")
        self.assertEqual(action["cycle_number"], 1)
        self.assertEqual(action["round_number"], 1)
        self.assertIn("Next: Round 2", action["detail"])
        self.assertIn(f"#cycle-{self.cycle.pk}", action["url"])

    def test_final_round_is_eligible_for_cycle_completion(self):
        action = next(
            item for item in self._actions(self.owner)
            if item["key"] == "round_progression"
        )
        self.assertEqual(action["detail"], "Final scheduled round")
        self.assertFalse(
            any(
                item["key"] == "round_progression"
                for item in self._actions(self.member)
            )
        )

    def test_dashboard_renders_action_centre_for_real_pending_work(self):
        GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        self.client.force_login(self.owner)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Action Centre")
        self.assertContains(response, "Membership requests")
        self.assertContains(response, "Action Centre Ajo")
        self.assertContains(response, "Other User")
        self.assertContains(response, "Person:")


class DashboardActionBatchingRegressionTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.owner = User.objects.create_user(
            email="dashboard-batching-owner@example.com",
            full_name="Dashboard Owner",
            password="StrongPassword!2026",
        )
        self.group = AjoGroup.objects.create(
            owner=self.owner,
            name="Dashboard Batching Ajo",
            contribution_amount="5000.00",
            frequency=AjoGroup.Frequency.WEEKLY,
            max_members=10,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )
        self.owner_membership = GroupMembership.objects.create(
            group=self.group,
            user=self.owner,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
        )

    def create_active_cycle(self, cycle_number, *, frequency=None, next_date=None):
        cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=cycle_number,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=self.group.contribution_amount,
            frequency=frequency or AjoGroup.Frequency.WEEKLY,
            payout_method=self.group.payout_method,
            start_date=self.today - timedelta(days=30),
            status=AjoCycle.Status.ACTIVE,
        )
        participant = CycleParticipant.objects.create(
            cycle=cycle,
            membership=self.owner_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=1,
        )
        AjoRound.objects.create(
            cycle=cycle,
            round_number=1,
            participant=participant,
            record_source=AjoRound.RecordSource.PLATFORM,
            scheduled_date=self.today - timedelta(days=4),
            status=AjoRound.Status.ACTIVE,
        )
        AjoRound.objects.create(
            cycle=cycle,
            round_number=2,
            participant=participant,
            record_source=AjoRound.RecordSource.PLATFORM,
            scheduled_date=next_date or self.today,
            status=AjoRound.Status.UPCOMING,
        )
        return cycle, participant

    def test_overdue_actions_keep_threshold_and_eligible_participant_rules(self):
        member = User.objects.create_user(
            email="dashboard-batching-member@example.com",
            full_name="Approved Member",
            password="StrongPassword!2026",
        )
        withdrawn_user = User.objects.create_user(
            email="dashboard-batching-withdrawn@example.com",
            full_name="Withdrawn Member",
            password="StrongPassword!2026",
        )
        member_membership = GroupMembership.objects.create(
            group=self.group,
            user=member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        withdrawn_membership = GroupMembership.objects.create(
            group=self.group,
            user=withdrawn_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        cycle, _ = self.create_active_cycle(1)
        boundary_round = cycle.rounds.get(round_number=1)
        boundary_round.scheduled_date = self.today - timedelta(days=3)
        boundary_round.save(update_fields=["scheduled_date"])
        CycleParticipant.objects.create(
            cycle=cycle,
            membership=member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        CycleParticipant.objects.create(
            cycle=cycle,
            membership=withdrawn_membership,
            status=CycleParticipant.Status.WITHDRAWN,
        )

        daily_cycle, _ = self.create_active_cycle(
            2,
            frequency=AjoGroup.Frequency.DAILY,
        )
        daily_round = daily_cycle.rounds.get(round_number=1)
        daily_round.scheduled_date = self.today - timedelta(days=10)
        daily_round.save(update_fields=["scheduled_date"])

        with patch("accounts.dashboard_actions.timezone.localdate", return_value=self.today):
            actions = get_dashboard_actions(self.owner)

        overdue = [
            action for action in actions
            if action["key"] == "overdue_contributions"
        ]
        self.assertEqual(
            {action["member_name"] for action in overdue},
            {"Dashboard Owner", "Approved Member"},
        )
        self.assertNotIn(
            "Withdrawn Member",
            {action["member_name"] for action in overdue},
        )
        self.assertFalse(
            any(
                action["cycle_number"] == daily_cycle.cycle_number
                for action in overdue
            )
        )


    def test_round_two_days_past_due_is_not_yet_an_overdue_action(self):
        cycle, _ = self.create_active_cycle(1)
        ajo_round = cycle.rounds.get(round_number=1)
        ajo_round.scheduled_date = self.today - timedelta(days=2)
        ajo_round.save(update_fields=["scheduled_date"])

        with patch("accounts.dashboard_actions.timezone.localdate", return_value=self.today):
            actions = get_dashboard_actions(self.owner)

        self.assertFalse(
            any(action["key"] == "overdue_contributions" for action in actions)
        )

    def test_dashboard_query_count_does_not_grow_with_active_cycles(self):
        self.create_active_cycle(1)
        with patch("accounts.dashboard_actions.timezone.localdate", return_value=self.today):
            with CaptureQueriesContext(connection) as baseline_queries:
                get_dashboard_actions(self.owner)

        for cycle_number in range(2, 6):
            self.create_active_cycle(cycle_number)

        with patch("accounts.dashboard_actions.timezone.localdate", return_value=self.today):
            with CaptureQueriesContext(connection) as expanded_queries:
                actions = get_dashboard_actions(self.owner)

        self.assertEqual(
            len([action for action in actions if action["key"] == "round_progression"]),
            5,
        )
        self.assertEqual(
            len([action for action in actions if action["key"] == "overdue_contributions"]),
            5,
        )
        self.assertEqual(
            len(expanded_queries),
            len(baseline_queries),
            msg=(
                "Dashboard query count grew when active cycles were added: "
                f"{len(baseline_queries)} -> {len(expanded_queries)}"
            ),
        )

    def test_future_next_round_does_not_create_progression_action(self):
        self.create_active_cycle(
            1,
            next_date=self.today + timedelta(days=2),
        )

        with patch("accounts.dashboard_actions.timezone.localdate", return_value=self.today):
            actions = get_dashboard_actions(self.owner)

        self.assertFalse(
            any(action["key"] == "round_progression" for action in actions)
        )
