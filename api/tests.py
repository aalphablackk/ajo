from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from groups.models import (
    AjoGroup, AjoCycle, AjoRound, CycleParticipant,
    GroupMembership, Payout, ContributionSubmission,
)
from groups.services import update_group_payment_details

User = get_user_model()


class ApiTestDataMixin:
    @staticmethod
    def create_user(email, **overrides):
        values = {
            "email": email,
            "full_name": email.split("@")[0],
            "password": "Safe-test-password-123!",
            "email_verified": True,
            "is_active": True,
        }
        values.update(overrides)
        return User.objects.create_user(**values)


class CurrentUserApiTests(ApiTestDataMixin, APITestCase):
    def setUp(self):
        self.url = "/api/v1/me/"

    def test_anonymous_user_is_rejected(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_verified_active_user_can_read_own_profile(self):
        user = self.create_user("member@example.com")
        self.client.force_authenticate(user=user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["id"], user.id)
        self.assertEqual(response.data["data"]["email"], user.email)
        self.assertEqual(response.data["data"]["full_name"], user.full_name)
        self.assertNotIn("password", response.data["data"])

    def test_unverified_user_is_rejected(self):
        user = self.create_user("unverified@example.com", email_verified=False)
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_inactive_user_is_rejected(self):
        user = self.create_user("inactive@example.com", is_active=False)
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.url).status_code, 403)


class GroupApiAccessTests(ApiTestDataMixin, APITestCase):
    def setUp(self):
        self.owner = self.create_user("owner@example.com")
        self.member = self.create_user("member@example.com")
        self.outsider = self.create_user("outsider@example.com")
        self.group = AjoGroup.objects.create(
            owner=self.owner,
            name="Community Ajo",
            description="Test group",
            contribution_amount="5000.00",
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=10,
        )
        self.membership = GroupMembership.objects.create(
            group=self.group,
            user=self.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )

    def test_owner_and_approved_member_can_see_group(self):
        for user in (self.owner, self.member):
            self.client.force_authenticate(user=user)
            response = self.client.get(f"/api/v1/groups/{self.group.pk}/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["data"]["id"], self.group.pk)

    def test_unrelated_user_cannot_retrieve_group(self):
        self.client.force_authenticate(user=self.outsider)
        response = self.client.get(f"/api/v1/groups/{self.group.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_group_list_excludes_unrelated_groups(self):
        self.client.force_authenticate(user=self.member)
        response = self.client.get("/api/v1/groups/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data["data"]], [self.group.pk])

    def test_non_owner_only_sees_own_membership(self):
        GroupMembership.objects.create(
            group=self.group,
            user=self.outsider,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        self.client.force_authenticate(user=self.member)
        response = self.client.get(f"/api/v1/groups/{self.group.pk}/memberships/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]), 1)
        self.assertEqual(response.data["data"][0]["user_id"], self.member.pk)

    def test_anonymous_user_cannot_list_groups(self):
        self.assertEqual(self.client.get("/api/v1/groups/").status_code, 403)


class ContributionApiWorkflowTests(ApiTestDataMixin, APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = cls.create_user("workflow-owner@example.com")
        cls.member = cls.create_user("workflow-member@example.com")
        cls.outsider = cls.create_user("workflow-outsider@example.com")
        cls.group = AjoGroup.objects.create(
            owner=cls.owner,
            name="Workflow Ajo",
            description="API workflow tests",
            contribution_amount=Decimal("5000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=5,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )
        cls.owner_membership = GroupMembership.objects.create(
            group=cls.group, user=cls.owner,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
        )
        cls.member_membership = GroupMembership.objects.create(
            group=cls.group, user=cls.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        cls.cycle = AjoCycle.objects.create(
            group=cls.group, cycle_number=1,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=cls.group.contribution_amount,
            frequency=cls.group.frequency,
            payout_method=cls.group.payout_method,
            status=AjoCycle.Status.ACTIVE,
        )
        cls.owner_participant = CycleParticipant.objects.create(
            cycle=cls.cycle, membership=cls.owner_membership,
            status=CycleParticipant.Status.ACTIVE,
        )
        cls.member_participant = CycleParticipant.objects.create(
            cycle=cls.cycle, membership=cls.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )
        cls.ajo_round = AjoRound.objects.create(
            cycle=cls.cycle, round_number=1,
            participant=cls.member_participant,
            status=AjoRound.Status.ACTIVE,
        )
        update_group_payment_details(
            group_id=cls.group.pk, actor=cls.owner,
            bank_name="Test Bank", account_name=cls.owner.full_name,
            account_number="1234567890",
            reason="API workflow test setup",
        )
        cls.contributions_url = f"/api/v1/groups/{cls.group.pk}/contributions/"

    def test_cycle_participant_summary_is_limited_to_group_members(self):
        self.client.force_authenticate(user=self.member)
        response = self.client.get(
            f"/api/v1/groups/{self.group.pk}/cycles/{self.cycle.pk}/"
        )
        self.assertEqual(response.status_code, 200)
        participant_ids = {item["user_id"] for item in response.data["participants"]}
        self.assertEqual(participant_ids, {self.owner.pk, self.member.pk})

        self.client.force_authenticate(user=self.outsider)
        denied = self.client.get(
            f"/api/v1/groups/{self.group.pk}/cycles/{self.cycle.pk}/"
        )
        self.assertEqual(denied.status_code, 404)

    def create_private_cycle_for_other_member(self):
        other_member = self.create_user("other-cycle-member@example.com")
        other_membership = GroupMembership.objects.create(
            group=self.group,
            user=other_member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        other_cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=2,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=self.group.contribution_amount,
            frequency=self.group.frequency,
            payout_method=self.group.payout_method,
            status=AjoCycle.Status.ACTIVE,
        )
        other_participant = CycleParticipant.objects.create(
            cycle=other_cycle,
            membership=other_membership,
            status=CycleParticipant.Status.ACTIVE,
        )
        other_round = AjoRound.objects.create(
            cycle=other_cycle,
            round_number=1,
            participant=other_participant,
            status=AjoRound.Status.ACTIVE,
        )
        return other_cycle, other_round

    def test_member_cycle_list_only_includes_cycles_they_join(self):
        other_cycle, _ = self.create_private_cycle_for_other_member()
        self.client.force_authenticate(user=self.member)
        response = self.client.get(f"/api/v1/groups/{self.group.pk}/cycles/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in response.data["data"]],
            [self.cycle.pk],
        )
        self.assertNotIn(other_cycle.pk, [item["id"] for item in response.data["data"]])

    def test_member_cannot_read_cycle_they_do_not_participate_in(self):
        other_cycle, _ = self.create_private_cycle_for_other_member()
        self.client.force_authenticate(user=self.member)
        response = self.client.get(
            f"/api/v1/groups/{self.group.pk}/cycles/{other_cycle.pk}/"
        )
        self.assertEqual(response.status_code, 404)

    def test_member_cannot_read_rounds_for_cycle_they_do_not_join(self):
        other_cycle, _ = self.create_private_cycle_for_other_member()
        self.client.force_authenticate(user=self.member)
        response = self.client.get(
            f"/api/v1/groups/{self.group.pk}/cycles/{other_cycle.pk}/rounds/"
        )
        self.assertEqual(response.status_code, 404)

    def test_owner_can_read_all_group_cycles_and_rounds(self):
        other_cycle, other_round = self.create_private_cycle_for_other_member()
        self.client.force_authenticate(user=self.owner)
        cycle_response = self.client.get(f"/api/v1/groups/{self.group.pk}/cycles/")
        self.assertEqual(cycle_response.status_code, 200)
        self.assertEqual(
            {item["id"] for item in cycle_response.data["data"]},
            {self.cycle.pk, other_cycle.pk},
        )
        round_response = self.client.get(
            f"/api/v1/groups/{self.group.pk}/cycles/{other_cycle.pk}/rounds/"
        )
        self.assertEqual(round_response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in round_response.data["data"]],
            [other_round.pk],
        )

    def submit_as(self, user, reference):
        self.client.force_authenticate(user=user)
        return self.client.post(self.contributions_url, {
            "round_id": self.ajo_round.pk,
            "amount": "5000.00",
            "payment_reference": reference,
        }, format="json")

    def test_approved_active_member_can_submit_own_contribution(self):
        response = self.submit_as(self.member, "API-MEMBER-001")
        self.assertEqual(response.status_code, 201)
        submission = ContributionSubmission.objects.get(pk=response.data["data"]["id"])
        self.assertEqual(submission.participant, self.member_participant)
        self.assertEqual(submission.status, ContributionSubmission.Status.PENDING)
        self.assertNotIn("evidence_url", response.data["data"])

    def test_owner_can_submit_only_when_the_owner_is_a_cycle_participant(self):
        response = self.submit_as(self.owner, "API-OWNER-001")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            ContributionSubmission.objects.get(pk=response.data["data"]["id"]).participant,
            self.owner_participant,
        )

    def test_member_cannot_submit_for_another_participant(self):
        self.client.force_authenticate(user=self.outsider)
        response = self.client.post(self.contributions_url, {
            "round_id": self.ajo_round.pk,
            "amount": "5000.00",
            "payment_reference": "API-FORGED-001",
        }, format="json")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(ContributionSubmission.objects.count(), 0)

    def test_member_cannot_verify_a_contribution(self):
        submission_response = self.submit_as(self.member, "API-VERIFY-001")
        submission_id = submission_response.data["data"]["id"]
        self.client.force_authenticate(user=self.member)
        response = self.client.post(
            f"{self.contributions_url}{submission_id}/verify/", {}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_owner_can_verify_a_contribution(self):
        submission_response = self.submit_as(self.member, "API-VERIFY-002")
        submission_id = submission_response.data["data"]["id"]
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            f"{self.contributions_url}{submission_id}/verify/", {}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        submission = ContributionSubmission.objects.get(pk=submission_id)
        self.assertEqual(submission.status, ContributionSubmission.Status.VERIFIED)
        self.assertEqual(submission.reviewed_by, self.owner)

    def test_owner_can_reject_a_contribution_with_a_reason(self):
        submission_response = self.submit_as(self.member, "API-REJECT-001")
        submission_id = submission_response.data["data"]["id"]
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            f"{self.contributions_url}{submission_id}/reject/",
            {"reason": "Payment reference could not be verified."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        submission = ContributionSubmission.objects.get(pk=submission_id)
        self.assertEqual(submission.status, ContributionSubmission.Status.REJECTED)
        self.assertEqual(submission.rejection_reason, "Payment reference could not be verified.")

    def test_member_cannot_review_another_members_submission(self):
        submission_response = self.submit_as(self.member, "API-REVIEW-001")
        submission_id = submission_response.data["data"]["id"]
        self.client.force_authenticate(user=self.outsider)
        response = self.client.post(
            f"{self.contributions_url}{submission_id}/verify/", {}, format="json"
        )
        self.assertEqual(response.status_code, 404)

    def test_member_contribution_list_does_not_include_other_participants(self):
        self.submit_as(self.member, "API-LIST-MEMBER-001")
        self.client.force_authenticate(user=self.owner)
        owner_response = self.client.post(self.contributions_url, {
            "round_id": self.ajo_round.pk,
            "amount": "5000.00",
            "payment_reference": "API-LIST-OWNER-001",
        }, format="json")
        self.assertEqual(owner_response.status_code, 201)

        self.client.force_authenticate(user=self.member)
        response = self.client.get(self.contributions_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]), 1)
        self.assertEqual(response.data["data"][0]["participant_id"], self.member_participant.pk)


class PayoutApiWorkflowTests(ContributionApiWorkflowTests):
    def setUp(self):
        super().setUp()
        self.payouts_url = f"/api/v1/groups/{self.group.pk}/payouts/"

    def fully_fund_round(self):
        for user, reference in (
            (self.member, "API-FUND-MEMBER"),
            (self.owner, "API-FUND-OWNER"),
        ):
            response = self.submit_as(user, reference)
            self.assertEqual(response.status_code, 201, response.data)
            submission_id = response.data["data"]["id"]
            self.client.force_authenticate(user=self.owner)
            review = self.client.post(
                f"{self.contributions_url}{submission_id}/verify/", {}, format="json"
            )
            self.assertEqual(review.status_code, 200, review.data)

    def record_payout(self):
        self.fully_fund_round()
        self.client.force_authenticate(user=self.owner)
        return self.client.post(self.payouts_url, {
            "round_id": self.ajo_round.pk,
            "amount": "10000.00",
            "transfer_reference": "API-PAYOUT-001",
            "payout_date": timezone.localdate().isoformat(),
        }, format="json")

    def test_group_owner_can_record_fully_funded_payout(self):
        response = self.record_payout()
        self.assertEqual(response.status_code, 201, response.data)
        payout = Payout.objects.get(pk=response.data["data"]["id"])
        self.assertEqual(payout.recorded_by, self.owner)
        self.assertEqual(payout.status, Payout.Status.AWAITING_CONFIRMATION)
        self.assertNotIn("evidence_url", response.data["data"])

    def test_non_owner_cannot_record_payout(self):
        self.client.force_authenticate(user=self.member)
        response = self.client.post(self.payouts_url, {
            "round_id": self.ajo_round.pk,
            "amount": "10000.00",
            "transfer_reference": "API-NONOWNER-001",
            "payout_date": timezone.localdate().isoformat(),
        }, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Payout.objects.count(), 0)

    def test_designated_recipient_can_confirm_payout(self):
        response = self.record_payout()
        payout_id = response.data["data"]["id"]
        self.client.force_authenticate(user=self.member)
        confirm = self.client.post(f"{self.payouts_url}{payout_id}/confirm/", {}, format="json")
        self.assertEqual(confirm.status_code, 200, confirm.data)
        self.assertEqual(Payout.objects.get(pk=payout_id).status, Payout.Status.CONFIRMED)

    def test_group_owner_cannot_confirm_a_payout_designated_for_a_member(self):
        response = self.record_payout()
        payout_id = response.data["data"]["id"]
        self.client.force_authenticate(user=self.owner)
        action = self.client.post(f"{self.payouts_url}{payout_id}/confirm/", {}, format="json")
        self.assertEqual(action.status_code, 400)
        self.assertEqual(
            Payout.objects.get(pk=payout_id).status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

    def test_designated_recipient_can_dispute_and_owner_can_resolve(self):
        response = self.record_payout()
        payout_id = response.data["data"]["id"]
        self.client.force_authenticate(user=self.member)
        dispute = self.client.post(
            f"{self.payouts_url}{payout_id}/dispute/",
            {"reason": "The transfer has not reflected in my account."},
            format="json",
        )
        self.assertEqual(dispute.status_code, 200, dispute.data)
        self.assertEqual(Payout.objects.get(pk=payout_id).status, Payout.Status.DISPUTED)

        self.client.force_authenticate(user=self.owner)
        resolution = self.client.post(
            f"{self.payouts_url}{payout_id}/resolve/",
            {
                "outcome": "failed",
                "resolution_note": "The bank confirmed that the transfer failed.",
            },
            format="json",
        )
        self.assertEqual(resolution.status_code, 200, resolution.data)
        self.assertEqual(Payout.objects.get(pk=payout_id).status, Payout.Status.FAILED)

    def test_non_owner_cannot_resolve_a_payout_dispute(self):
        response = self.record_payout()
        payout_id = response.data["data"]["id"]
        self.client.force_authenticate(user=self.member)
        dispute = self.client.post(
            f"{self.payouts_url}{payout_id}/dispute/",
            {"reason": "The transfer has not reflected in my account."},
            format="json",
        )
        self.assertEqual(dispute.status_code, 200, dispute.data)
        resolution = self.client.post(
            f"{self.payouts_url}{payout_id}/resolve/",
            {"outcome": "failed", "resolution_note": "Bank confirmed failure."},
            format="json",
        )
        self.assertEqual(resolution.status_code, 403)

    def test_member_payout_list_contains_only_their_own_payouts(self):
        response = self.record_payout()
        self.assertEqual(response.status_code, 201, response.data)
        self.client.force_authenticate(user=self.member)
        listing = self.client.get(self.payouts_url)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.data["data"]), 1)
        self.assertEqual(listing.data["data"][0]["recipient_id"], self.member.pk)


from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.urls import reverse


class ContributionReminderCronTests(SimpleTestCase):
    url = reverse("vercel_contribution_reminders")
    token = "test-only-cron-secret-with-more-than-32-characters"

    @override_settings(CRON_SECRET=token)
    @patch("api.cron.send_due_contribution_reminders")
    def test_valid_bearer_token_runs_existing_reminder_service(self, run_reminders):
        from datetime import date

        run_reminders.return_value = {
            "checked_on": date(2026, 12, 6),
            "created": 3,
            "skipped": 2,
        }
        response = self.client.get(
            self.url,
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "ok": True,
                "checked_on": "2026-12-06",
                "created": 3,
                "skipped": 2,
            },
        )
        run_reminders.assert_called_once_with()

    @override_settings(CRON_SECRET=token)
    @patch("api.cron.send_due_contribution_reminders")
    def test_invalid_bearer_token_is_rejected(self, run_reminders):
        response = self.client.get(
            self.url,
            HTTP_AUTHORIZATION="Bearer incorrect-token",
        )
        self.assertEqual(response.status_code, 403)
        run_reminders.assert_not_called()

    @override_settings(CRON_SECRET="")
    @patch("api.cron.send_due_contribution_reminders")
    def test_missing_cron_secret_fails_closed(self, run_reminders):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)
        run_reminders.assert_not_called()

    @override_settings(CRON_SECRET=token)
    def test_cron_endpoint_accepts_get_only(self):
        response = self.client.post(
            self.url,
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 405)
