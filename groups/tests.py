from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.db import IntegrityError, transaction, connection
from .models import (
    AjoGroup,
    GroupMembership,
    GroupMembershipHistory,
    AjoCycle,
    CycleParticipant,
    HistoricalImportBatch,
    HistoricalRecordReview,
    HistoricalRecordReviewEvent,
    AjoRound,
    HistoricalContribution,
    HistoricalPayout,
    GroupPaymentDetails,
    GroupPaymentDetailsHistory,
    GroupNotification,
    ContributionSubmission,
    ContributionReviewEvent,
    Payout,
    PayoutReviewEvent,
)
from datetime import date, timedelta
from .services import (
    activate_new_cycle,
    update_group_payment_details,
    notify_group_members,
    notify_cycle_participants,
    submit_contribution,
    verify_contribution_submission,
    reject_contribution_submission,
    get_round_funding_summary,
    record_payout,
    advance_round,
    confirm_payout,
    dispute_payout,
    resolve_payout_dispute,
    record_historical_payout,
    request_historical_record_review,
    submit_historical_record_review,
    resolve_historical_record_dispute,
    update_historical_payout,
    update_historical_contribution,
    finalize_historical_import,
)
from .scheduling import calculate_payout_dates
from django.core.exceptions import ValidationError
from django.core import mail
from .services import create_group_notification
from .services import create_historical_import_batch
from .services import create_historical_rounds
from .services import create_historical_contribution
from django.http import HttpResponse
from accounts.models import AjoOwnerAccessRequest
from django.core.files.uploadedfile import SimpleUploadedFile
from .forms import ContributionSubmissionForm, PayoutRecordForm
from django.test.utils import CaptureQueriesContext

User = get_user_model()


class GroupTestBase(TestCase):

    @classmethod
    def setUpTestData(cls):
        # These fixtures are immutable defaults for each test method.
        # Django deep-copies TestCase class attributes per test, so derived
        # test classes can safely mutate their instance-level model objects.
        cls.owner = User.objects.create_user(
            email="owner@example.com",
            full_name="Group Owner",
            password="StrongPassword123!"
        )

        cls.member = User.objects.create_user(
            email="member@example.com",
            full_name="Group Member",
            password="StrongPassword123!"
        )

        cls.other_user = User.objects.create_user(
            email="other@example.com",
            full_name="Other User",
            password="StrongPassword123!"
        )

        cls.group = AjoGroup.objects.create(
            owner=cls.owner,
            name="Test Ajo Group",
            contribution_amount=Decimal("10000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=3,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )

        cls.owner_membership = GroupMembership.objects.create(
            group=cls.group,
            user=cls.owner,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=cls.owner,
            reviewed_at=timezone.now(),
        )

        cls.member_membership = GroupMembership.objects.create(
            group=cls.group,
            user=cls.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        cls.cycle = AjoCycle.objects.create(
            group=cls.group,
            cycle_number=1,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=cls.group.contribution_amount,
            frequency=cls.group.frequency,
            payout_method=cls.group.payout_method,
            start_date=cls.group.start_date,
            status=AjoCycle.Status.SETUP,
        )

        CycleParticipant.objects.create(
            cycle=cls.cycle,
            membership=cls.owner_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

    def setUp(self):
        self.client.force_login(self.owner)


class GroupModelTests(GroupTestBase):

    def test_group_is_created(self):
        self.assertEqual(self.group.name, "Test Ajo Group")
        self.assertEqual(self.group.owner, self.owner)

    def test_owner_membership_is_approved(self):
        self.assertEqual(
            self.owner_membership.status,
            GroupMembership.Status.APPROVED
        )

        self.assertEqual(
            self.owner_membership.role,
            GroupMembership.Role.OWNER
        )

    def test_membership_starts_as_pending(self):
        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.PENDING
        )

    def test_group_has_unique_user_membership(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                GroupMembership.objects.create(
                    group=self.group,
                    user=self.member,
                    role=GroupMembership.Role.MEMBER,
                    status=GroupMembership.Status.APPROVED,
                )


class MembershipManagementTests(GroupTestBase):

    def test_owner_can_view_members(self):
        response = self.client.get(
            reverse(
                "groups:manage_members",
                args=[self.group.id]
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.member.full_name)

    def test_non_owner_cannot_manage_members(self):
        self.client.force_login(self.member)

        response = self.client.get(
            reverse(
                "groups:manage_members",
                args=[self.group.id]
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_membership_decisions_require_post(self):
        for action in ("approve_member", "reject_member"):
            with self.subTest(action=action):
                response = self.client.get(
                    reverse(
                        f"groups:{action}",
                        args=[self.group.id, self.member_membership.id],
                    )
                )
                self.assertEqual(response.status_code, 405)

                self.member_membership.refresh_from_db()
                self.assertEqual(
                    self.member_membership.status,
                    GroupMembership.Status.PENDING,
                )

                self.assertFalse(
                    CycleParticipant.objects.filter(
                        cycle=self.cycle,
                        membership=self.member_membership,
                    ).exists()
                )

    def test_owner_can_approve_member(self):
        response = self.client.post(
            reverse(
                "groups:approve_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.APPROVED
        )

        self.assertEqual(
            self.member_membership.reviewed_by,
            self.owner
        )

        expected_url = (
            f"{reverse('groups:group_workspace', args=[self.group.id])}"
            "?tab=members"
        )

        self.assertRedirects(response, expected_url)

        participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.member_membership,
        )

        self.assertEqual(
            participant.status,
            CycleParticipant.Status.ACTIVE,
        )

    def test_owner_can_reject_member(self):
        response = self.client.post(
            reverse(
                "groups:reject_member",
                args=[self.group.id, self.member_membership.id]
            )
        )
        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.REJECTED
        )

        self.assertEqual(
            self.member_membership.reviewed_by,
            self.owner
        )

    def test_approval_is_blocked_when_group_is_full(self):

        GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )

        self.group.max_members = 2
        self.group.save()

        response = self.client.post(
            reverse(
                "groups:approve_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.PENDING
        )

        self.assertFalse(
            CycleParticipant.objects.filter(
                cycle=self.cycle,
                membership=self.member_membership,
            ).exists()
        )

class MembershipRemovalTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

    def test_owner_can_remove_approved_member(self):
        response = self.client.post(
            reverse(
                "groups:remove_member",
                args=[self.group.id, self.member_membership.id]
            ),
            {"removal_reason": "Failed to meet group requirements."}
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.REMOVED
        )

        self.assertEqual(
            self.member_membership.removed_by,
            self.owner
        )

        self.assertEqual(
            self.member_membership.removal_reason,
            "Failed to meet group requirements."
        )

        self.assertTrue(
            GroupMembershipHistory.objects.filter(
                membership=self.member_membership,
                event_type=GroupMembershipHistory.EventType.REMOVED
            ).exists()
        )

        self.member_participant.refresh_from_db()

        self.assertEqual(
            self.member_participant.status,
            CycleParticipant.Status.WITHDRAWN
        )

        self.assertIsNone(
            self.member_participant.payout_position
        )

    def test_removal_resets_ready_cycle_to_setup(self):
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.save()

        self.client.post(
            reverse(
                "groups:remove_member",
                args=[self.group.id, self.member_membership.id]
            ),
            {"removal_reason": "Testing cycle reset."}
        )

        self.cycle.refresh_from_db()

        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.SETUP
        )

    def test_removal_invalidates_confirmed_rotation(self):
    # Prepare a confirmed rotation.
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save()

        # Give the owner an existing payout position.
        CycleParticipant.objects.update_or_create(
            cycle=self.cycle,
            membership=self.owner_membership,
            defaults={
                "status": CycleParticipant.Status.ACTIVE,
                "payout_position": 1,
            }
        )

        self.member_participant.payout_position = 2
        self.member_participant.save()

        # Remove the member.
        self.client.post(
            reverse(
                "groups:remove_member",
                args=[self.group.id, self.member_membership.id]
            ),
            {"removal_reason": "Testing rotation invalidation."}
        )

        self.cycle.refresh_from_db()
        self.member_participant.refresh_from_db()

        # The cycle must return to SETUP.
        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.SETUP
        )

        # Previous confirmation must be cleared.
        self.assertIsNone(self.cycle.rotation_confirmed_at)
        self.assertIsNone(self.cycle.rotation_confirmed_by)

        # The removed member must be withdrawn.
        self.assertEqual(
            self.member_participant.status,
            CycleParticipant.Status.WITHDRAWN
        )

        # All remaining active participants must lose old positions.
        active_participants = CycleParticipant.objects.filter(
            cycle=self.cycle,
            status=CycleParticipant.Status.ACTIVE
        )

        self.assertTrue(active_participants.exists())

        for participant in active_participants:
            self.assertIsNone(participant.payout_position)

    def test_removal_is_blocked_when_cycle_is_active(self):
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save()

        self.client.post(
            reverse(
                "groups:remove_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.member_participant.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.APPROVED
        )

        self.assertEqual(
            self.member_participant.status,
            CycleParticipant.Status.ACTIVE
        )
    def test_removal_is_blocked_after_cycle_starts(self):
        self.group.status = AjoGroup.Status.ACTIVE
        self.group.save()

        self.client.post(
            reverse(
                "groups:remove_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.APPROVED
        )

    def test_owner_cannot_remove_themselves(self):
        response = self.client.post(
            reverse(
                "groups:remove_member",
                args=[self.group.id, self.owner_membership.id]
            )
        )

        self.owner_membership.refresh_from_db()

        self.assertEqual(
            self.owner_membership.status,
            GroupMembership.Status.APPROVED
        )


class MembershipRejoinTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.member_membership.status = GroupMembership.Status.REMOVED
        self.member_membership.removed_by = self.owner
        self.member_membership.removed_at = timezone.now()
        self.member_membership.removal_reason = "Previous removal."
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.WITHDRAWN,
            payout_position=None,
        )
    def test_owner_can_readd_removed_member(self):
        response = self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.APPROVED
        )

        self.assertEqual(
            self.member_membership.reviewed_by,
            self.owner
        )

        self.assertIsNone(self.member_membership.removed_at)

        self.assertTrue(
            GroupMembershipHistory.objects.filter(
                membership=self.member_membership,
                event_type=GroupMembershipHistory.EventType.REJOINED
            ).exists()
        )

        self.member_participant.refresh_from_db()

        self.assertEqual(
            self.member_participant.status,
            CycleParticipant.Status.ACTIVE
        )

        self.assertIsNone(
            self.member_participant.payout_position
        )

    def test_rejoining_resets_ready_cycle_to_setup(self):
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.save()

        self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.cycle.refresh_from_db()

        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.SETUP
        )

    def test_rejoining_invalidates_confirmed_rotation(self):
    # Prepare a confirmed rotation.
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save()

        # Give the owner an existing payout position.
        CycleParticipant.objects.update_or_create(
            cycle=self.cycle,
            membership=self.owner_membership,
            defaults={
                "status": CycleParticipant.Status.ACTIVE,
                "payout_position": 1,
            }
        )

        # Re-add the member.
        self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.cycle.refresh_from_db()
        self.member_participant.refresh_from_db()

        # The cycle must return to SETUP.
        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.SETUP
        )

        # Previous confirmation must be cleared.
        self.assertIsNone(self.cycle.rotation_confirmed_at)
        self.assertIsNone(self.cycle.rotation_confirmed_by)

        # The member must be active again.
        self.assertEqual(
            self.member_participant.status,
            CycleParticipant.Status.ACTIVE
        )

        # All active participants must lose old positions.
        active_participants = CycleParticipant.objects.filter(
            cycle=self.cycle,
            status=CycleParticipant.Status.ACTIVE
        )

        self.assertTrue(active_participants.exists())

        for participant in active_participants:
            self.assertIsNone(participant.payout_position)

    def test_rejoining_is_blocked_when_cycle_is_active(self):
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save()

        self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()
        self.member_participant.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.REMOVED
        )

        self.assertEqual(
            self.member_participant.status,
            CycleParticipant.Status.WITHDRAWN
        )

    def test_readding_is_blocked_when_group_is_full(self):

        GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )

        self.group.max_members = 2
        self.group.save()

        response = self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.REMOVED
        )

        self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.REMOVED
        )

    def test_readding_is_blocked_after_cycle_starts(self):
        self.group.status = AjoGroup.Status.ACTIVE
        self.group.save()

        self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.member_membership.refresh_from_db()

        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.REMOVED
        )

    def test_removal_history_is_preserved_after_rejoining(self):
        GroupMembershipHistory.objects.create(
            membership=self.member_membership,
            event_type=GroupMembershipHistory.EventType.REMOVED,
            performed_by=self.owner,
            reason="Previous removal."
        )

        self.client.post(
            reverse(
                "groups:readd_member",
                args=[self.group.id, self.member_membership.id]
            )
        )

        self.assertEqual(
            GroupMembershipHistory.objects.filter(
                membership=self.member_membership
            ).count(),
            2
        )

class CycleCreationTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Approve the second member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Create the initial cycle.
        # Reuse the initial cycle created for the group.
        self.cycle = AjoCycle.objects.get(
            group=self.group,
            cycle_number=1,
        )

        # Mark it as completed so the next cycle can be created.
        self.cycle.status = AjoCycle.Status.COMPLETED
        self.cycle.save(update_fields=["status"])

        # Ensure both members are participants in the completed cycle.
        CycleParticipant.objects.update_or_create(
            cycle=self.cycle,
            membership=self.owner_membership,
            defaults={
                "status": CycleParticipant.Status.ACTIVE,
                "payout_position": 1,
            },
        )

        CycleParticipant.objects.update_or_create(
            cycle=self.cycle,
            membership=self.member_membership,
            defaults={
                "status": CycleParticipant.Status.ACTIVE,
                "payout_position": 2,
            },
        )

        self.create_url = reverse(
            "groups:create_cycle",
            args=[self.group.id]
        )

        self.valid_data = {
            "contribution_amount": "15000.00",
            "frequency": AjoGroup.Frequency.WEEKLY,
            "payout_method": AjoGroup.PayoutMethod.MANUAL,
            "start_date": "",
            "participants": [
                self.owner_membership.id,
                self.member_membership.id,
            ],
        }

    def test_owner_can_create_next_cycle(self):

        response = self.client.post(
            self.create_url,
            self.valid_data
        )

        self.assertRedirects(
            response,
            reverse("groups:cycle_overview", args=[self.group.id])
        )

        new_cycle = AjoCycle.objects.get(
            group=self.group,
            cycle_number=2
        )

        self.assertEqual(
            new_cycle.status,
            AjoCycle.Status.DRAFT
        )

        self.assertEqual(
            new_cycle.contribution_amount,
            Decimal("15000.00")
        )

        self.assertEqual(
            new_cycle.frequency,
            AjoGroup.Frequency.WEEKLY
        )

        self.assertEqual(
            new_cycle.participants.count(),
            2
        )

        self.assertEqual(
            GroupNotification.objects.filter(
                group=self.group,
                notification_type=(
                    GroupNotification.NotificationType.CYCLE_CREATED
                ),
            ).count(),
            2,
        )

    def test_cycle_number_increments_automatically(self):

        self.cycle.cycle_number = 3
        self.cycle.save()

        response = self.client.post(
            self.create_url,
            self.valid_data
        )

        self.assertTrue(
            AjoCycle.objects.filter(
                group=self.group,
                cycle_number=4
            ).exists()
        )

    def test_cannot_create_cycle_before_previous_is_completed(self):

        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save()

        response = self.client.post(
            self.create_url,
            self.valid_data
        )

        self.assertFalse(
            AjoCycle.objects.filter(
                group=self.group,
                cycle_number=2
            ).exists()
        )

    def test_non_owner_cannot_create_cycle(self):

        self.client.force_login(self.member)

        response = self.client.post(
            self.create_url,
            self.valid_data
        )

        self.assertEqual(response.status_code, 404)

        self.assertFalse(
            AjoCycle.objects.filter(
                group=self.group,
                cycle_number=2
            ).exists()
        )

    def test_cycle_requires_at_least_two_participants(self):

        invalid_data = self.valid_data.copy()

        invalid_data["participants"] = [
            self.owner_membership.id
        ]

        response = self.client.post(
            self.create_url,
            invalid_data
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            AjoCycle.objects.filter(
                group=self.group,
                cycle_number=2
            ).exists()
        )

    def test_new_cycle_participants_start_without_positions(self):

        self.client.post(
            self.create_url,
            self.valid_data
        )

        new_cycle = AjoCycle.objects.get(
            group=self.group,
            cycle_number=2
        )

        self.assertFalse(
            new_cycle.participants.filter(
                payout_position__isnull=False
            ).exists()
        )


class RotationManagementTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Approve the second member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Reuse the initial cycle.
        self.cycle = AjoCycle.objects.get(
            group=self.group,
            cycle_number=1,
        )

        self.cycle.status = AjoCycle.Status.SETUP
        self.cycle.payout_method = AjoGroup.PayoutMethod.MANUAL
        self.cycle.rotation_confirmed_at = None
        self.cycle.rotation_confirmed_by = None
        self.cycle.save()

        # Ensure both members participate in the cycle.
        CycleParticipant.objects.update_or_create(
            cycle=self.cycle,
            membership=self.owner_membership,
            defaults={
                "status": CycleParticipant.Status.ACTIVE,
                "payout_position": None,
            },
        )

        CycleParticipant.objects.update_or_create(
            cycle=self.cycle,
            membership=self.member_membership,
            defaults={
                "status": CycleParticipant.Status.ACTIVE,
                "payout_position": None,
            },
        )

        self.client.force_login(self.owner)

        self.rotation_url = reverse(
            "groups:manage_rotation",
            args=[self.group.id, self.cycle.id],
        )

        self.random_url = reverse(
            "groups:generate_random_rotation",
            args=[self.group.id, self.cycle.id],
        )

        self.confirm_url = reverse(
            "groups:confirm_rotation",
            args=[self.group.id, self.cycle.id],
        )

        self.participant_ids = list(
            self.cycle.participants.filter(
                status=CycleParticipant.Status.ACTIVE
            ).values_list("id", flat=True)
        )

    def arrange_manually(self, ordered_ids=None):

        if ordered_ids is None:
            ordered_ids = self.participant_ids

        return self.client.post(
            self.rotation_url,
            {
                "participant_order": [
                    str(participant_id)
                    for participant_id in ordered_ids
                ]
            },
        )

    def test_owner_can_assign_manual_positions(self):

        ordered_ids = list(reversed(self.participant_ids))

        response = self.arrange_manually(ordered_ids)
        self.assertEqual(response.status_code, 302)

        participants = list(
            self.cycle.participants.filter(
                status=CycleParticipant.Status.ACTIVE
            ).order_by("payout_position")
        )

        self.assertEqual(
            [p.id for p in participants],
            ordered_ids,
        )

        self.assertEqual(
            [p.payout_position for p in participants],
            [1, 2],
        )

    def test_non_owner_cannot_manage_rotation(self):

        self.client.force_login(self.member)

        response = self.client.get(self.rotation_url)

        self.assertEqual(response.status_code, 404)

    def test_random_rotation_generates_positions(self):

        self.cycle.payout_method = AjoGroup.PayoutMethod.RANDOM
        self.cycle.save(update_fields=["payout_method"])

        response = self.client.post(self.random_url)

        self.assertEqual(response.status_code, 302)

        positions = list(
            self.cycle.participants.filter(
                status=CycleParticipant.Status.ACTIVE
            ).values_list("payout_position", flat=True)
        )

        self.assertEqual(sorted(positions), [1, 2])

    def test_random_rotation_can_be_manually_adjusted(self):

        self.cycle.payout_method = AjoGroup.PayoutMethod.RANDOM
        self.cycle.save(update_fields=["payout_method"])

        self.client.post(self.random_url)

        ordered_ids = list(reversed(self.participant_ids))

        response = self.arrange_manually(ordered_ids)

        self.assertEqual(response.status_code, 302)

        participants = list(
            self.cycle.participants.filter(
                status=CycleParticipant.Status.ACTIVE
            ).order_by("payout_position")
        )

        self.assertEqual(
            [p.id for p in participants],
            ordered_ids,
        )

    def test_random_generation_requires_random_method(self):

        response = self.client.post(self.random_url)

        self.assertEqual(response.status_code, 404)

    def test_owner_can_confirm_rotation(self):

        self.arrange_manually()

        response = self.client.post(self.confirm_url)

        self.assertEqual(response.status_code, 302)

        self.cycle.refresh_from_db()

        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.READY,
        )

        self.assertIsNotNone(
            self.cycle.rotation_confirmed_at
        )

        self.assertEqual(
            self.cycle.rotation_confirmed_by,
            self.owner,
        )

        self.assertEqual(
            GroupNotification.objects.filter(
                group=self.group,
                notification_type=(
                    GroupNotification.NotificationType.ROTATION_CONFIRMED
                ),
            ).count(),
            2,
        )

    def test_cannot_confirm_rotation_without_positions(self):

        response = self.client.post(self.confirm_url)

        self.assertEqual(response.status_code, 302)

        self.cycle.refresh_from_db()

        self.assertIsNone(
            self.cycle.rotation_confirmed_at
        )

        self.assertNotEqual(
            self.cycle.status,
            AjoCycle.Status.READY,
        )

    def test_confirmed_rotation_cannot_be_changed(self):

        self.arrange_manually()

        self.client.post(self.confirm_url)

        original_positions = dict(
            self.cycle.participants.values_list(
                "id",
                "payout_position",
            )
        )

        self.arrange_manually(
            list(reversed(self.participant_ids))
        )

        updated_positions = dict(
            self.cycle.participants.values_list(
                "id",
                "payout_position",
            )
        )

        self.assertEqual(
            original_positions,
            updated_positions,
        )

    def test_confirmed_random_rotation_cannot_be_regenerated(self):

        self.cycle.payout_method = AjoGroup.PayoutMethod.RANDOM
        self.cycle.save(update_fields=["payout_method"])

        self.client.post(self.random_url)
        self.client.post(self.confirm_url)

        original_positions = dict(
            self.cycle.participants.values_list(
                "id",
                "payout_position",
            )
        )

        self.client.post(self.random_url)

        updated_positions = dict(
            self.cycle.participants.values_list(
                "id",
                "payout_position",
            )
        )

        self.assertEqual(
            original_positions,
            updated_positions,
        )

class HistoricalRecordReviewTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Approve the member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Add the member to the cycle.
        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE
        )

        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=2,
            notes="Imported records from an existing WhatsApp Ajo."
        )

        self.review = HistoricalRecordReview.objects.create(
            batch=self.batch,
            participant=self.member_participant
        )

    def test_review_is_created_as_pending(self):
        self.assertEqual(
            self.review.status,
            HistoricalRecordReview.Status.PENDING
        )

    def test_member_can_confirm_historical_records(self):
        self.review.status = HistoricalRecordReview.Status.CONFIRMED
        self.review.reviewed_at = timezone.now()
        self.review.save()

        self.review.refresh_from_db()

        self.assertEqual(
            self.review.status,
            HistoricalRecordReview.Status.CONFIRMED
        )

        self.assertIsNotNone(self.review.reviewed_at)

    def test_member_can_dispute_historical_records(self):
        self.review.status = HistoricalRecordReview.Status.DISPUTED
        self.review.dispute_reason = (
            "My second contribution was not included."
        )
        self.review.reviewed_at = timezone.now()
        self.review.save()

        self.review.refresh_from_db()

        self.assertEqual(
            self.review.status,
            HistoricalRecordReview.Status.DISPUTED
        )

        self.assertIn(
            "second contribution",
            self.review.dispute_reason
        )

    def test_participant_cannot_review_another_cycles_records(self):
        another_cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=2,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=self.group.contribution_amount,
            frequency=self.group.frequency,
            payout_method=self.group.payout_method,
            start_date=self.group.start_date,
            status=AjoCycle.Status.SETUP,
        )

        another_participant = CycleParticipant.objects.create(
            cycle=another_cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE
        )

        invalid_review = HistoricalRecordReview(
            batch=self.batch,
            participant=another_participant
        )

        with self.assertRaises(ValidationError):
            invalid_review.full_clean()

    def test_only_one_review_per_participant_per_batch(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HistoricalRecordReview.objects.create(
                    batch=self.batch,
                    participant=self.member_participant
                )

    def test_review_event_preserves_action_history(self):
        event = HistoricalRecordReviewEvent.objects.create(
            review=self.review,
            event_type=(
                HistoricalRecordReviewEvent.EventType.CONFIRMED
            ),
            performed_by=self.owner,
            notes="Member confirmed the imported records."
        )

        self.assertEqual(event.review, self.review)
        self.assertEqual(event.performed_by, self.owner)

        self.assertEqual(
            event.event_type,
            HistoricalRecordReviewEvent.EventType.CONFIRMED
        )

        self.assertEqual(self.review.events.count(), 1)


class HistoricalReviewWorkflowServiceTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "onboarding_type",
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
        ])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
        )

        self.historical_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.owner_participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )

    def request_review(self):
        return request_historical_record_review(
            batch_id=self.batch.id,
            actor=self.owner,
        )
    def test_historical_review_events_cannot_be_bulk_updated(self):
        self.request_review()

        events = HistoricalRecordReviewEvent.objects.filter(
            review__batch=self.batch
        )

        original_notes = list(events.values_list("notes", flat=True))

        with self.assertRaises(ValidationError):
            events.update(notes="Tampered audit record.")

        self.assertEqual(
            list(events.values_list("notes", flat=True)),
            original_notes,
        )

    def test_historical_review_events_cannot_be_bulk_deleted(self):
        self.request_review()

        events = HistoricalRecordReviewEvent.objects.filter(
            review__batch=self.batch
        )

        original_count = events.count()

        with self.assertRaises(ValidationError):
            events.delete()

        self.assertEqual(
            HistoricalRecordReviewEvent.objects.filter(
                review__batch=self.batch
            ).count(),
            original_count,
        )
    def test_historical_review_event_cannot_be_modified(self):
        self.request_review()

        event = HistoricalRecordReviewEvent.objects.get(
            review__batch=self.batch,
            review__participant=self.member_participant,
            event_type=(
                HistoricalRecordReviewEvent.EventType.REVIEW_REQUESTED
            ),
        )

        original_notes = event.notes
        event.notes = "Tampered audit record."

        with self.assertRaises(ValidationError):
            event.save()

        event.refresh_from_db()
        self.assertEqual(event.notes, original_notes)

    def test_historical_review_event_cannot_be_deleted(self):
        self.request_review()

        event = HistoricalRecordReviewEvent.objects.get(
            review__batch=self.batch,
            review__participant=self.member_participant,
            event_type=(
                HistoricalRecordReviewEvent.EventType.REVIEW_REQUESTED
            ),
        )

        with self.assertRaises(ValidationError):
            event.delete()

        self.assertTrue(
            HistoricalRecordReviewEvent.objects.filter(
                pk=event.pk
            ).exists()
        )
    def test_owner_can_request_member_reviews(self):
        self.request_review()

        self.batch.refresh_from_db()

        self.assertEqual(
            self.batch.status,
            HistoricalImportBatch.Status.REVIEW,
        )

        self.assertEqual(
            self.batch.member_reviews.count(),
            2,
        )

        self.assertEqual(
            HistoricalRecordReviewEvent.objects.filter(
                event_type=(
                    HistoricalRecordReviewEvent.EventType.REVIEW_REQUESTED
                )
            ).count(),
            2,
        )

    def test_non_owner_cannot_request_reviews(self):
        with self.assertRaises(ValidationError):
            request_historical_record_review(
                batch_id=self.batch.id,
                actor=self.member,
            )

        self.assertEqual(self.batch.member_reviews.count(), 0)

    def test_reviews_cannot_be_requested_before_rounds_are_created(self):
        self.batch.total_completed_rounds = 2
        self.batch.save(update_fields=["total_completed_rounds"])

        with self.assertRaises(ValidationError):
            self.request_review()

    def test_member_can_confirm_own_records(self):
        self.request_review()

        review = submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="confirm",
        )

        self.assertEqual(
            review.status,
            HistoricalRecordReview.Status.CONFIRMED,
        )
        self.assertIsNotNone(review.reviewed_at)

        self.assertTrue(
            review.events.filter(
                event_type=HistoricalRecordReviewEvent.EventType.CONFIRMED
            ).exists()
        )

    def test_member_can_dispute_own_records(self):
        self.request_review()

        review = submit_historical_record_review(            batch_id=self.batch.id,
            actor=self.member,
            decision="dispute",
            dispute_reason="My second contribution was not included.",
        )

        self.batch.refresh_from_db()

        self.assertEqual(
            review.status,
            HistoricalRecordReview.Status.DISPUTED,
        )
        self.assertEqual(
            self.batch.status,
            HistoricalImportBatch.Status.DISPUTED,
        )
        self.assertIn("second contribution", review.dispute_reason)

    def test_member_cannot_review_another_members_records(self):
        self.request_review()

        with self.assertRaises(ValidationError):
            submit_historical_record_review(
                batch_id=self.batch.id,
                actor=self.other_user,
                decision="confirm",
            )

    def test_dispute_requires_a_reason(self):
        self.request_review()

        with self.assertRaises(ValidationError):
            submit_historical_record_review(
                batch_id=self.batch.id,
                actor=self.member,
                decision="dispute",
            )

    def test_invalid_review_decision_is_rejected(self):
        self.request_review()

        with self.assertRaises(ValidationError):
            submit_historical_record_review(
                batch_id=self.batch.id,
                actor=self.member,
                decision="approve",
            )

    def test_review_cannot_be_submitted_twice(self):
        self.request_review()

        submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="confirm",
        )

        with self.assertRaises(ValidationError):
            submit_historical_record_review(
                batch_id=self.batch.id,
                actor=self.member,
                decision="confirm",
            )

    def test_batch_becomes_ready_after_all_members_confirm(self):
        self.request_review()

        submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="confirm",
        )

        submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.owner,
            decision="confirm",
        )

        self.batch.refresh_from_db()

        self.assertEqual(
            self.batch.status,
            HistoricalImportBatch.Status.READY,
        )

    def test_owner_can_resolve_a_member_dispute(self):
        self.request_review()

        review = submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="dispute",
            dispute_reason="The recorded amount is incorrect.",
        )

        resolved = resolve_historical_record_dispute(
            review_id=review.id,
            actor=self.owner,
            resolution_note="The missing contribution has been added.",
        )

        self.assertEqual(
            resolved.status,
            HistoricalRecordReview.Status.PENDING,
        )
        self.assertEqual(resolved.resolved_by, self.owner)
        self.assertIsNotNone(resolved.resolved_at)
        self.assertEqual(
            resolved.resolution_note,
            "The missing contribution has been added.",
        )

        self.assertTrue(
            resolved.events.filter(
                event_type=HistoricalRecordReviewEvent.EventType.RESOLVED
            ).exists()
        )

        self.assertTrue(
            resolved.events.filter(
                event_type=(
                    HistoricalRecordReviewEvent.EventType.REVIEW_REQUESTED
                )
            ).exists()
        )

    def test_non_owner_cannot_resolve_dispute(self):
        self.request_review()

        review = submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="dispute",
            dispute_reason="Incorrect historical record.",
        )

        with self.assertRaises(ValidationError):
            resolve_historical_record_dispute(
                review_id=review.id,
                actor=self.member,
                resolution_note="I have resolved this.",
            )

    def test_resolution_requires_a_note(self):
        self.request_review()

        review = submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="dispute",
            dispute_reason="Incorrect historical record.",
        )

        with self.assertRaises(ValidationError):
            resolve_historical_record_dispute(
                review_id=review.id,
                actor=self.owner,
                resolution_note="",
            )

    def test_resolved_member_can_confirm_again(self):
        self.request_review()

        review = submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="dispute",
            dispute_reason="Incorrect amount.",
        )

        resolve_historical_record_dispute(
            review_id=review.id,
            actor=self.owner,
            resolution_note="The amount has been corrected.",
        )

        review = submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="confirm",
        )

        self.assertEqual(
            review.status,
            HistoricalRecordReview.Status.CONFIRMED,
        )

    def test_batch_becomes_ready_after_dispute_is_resolved_and_confirmed(self):
        self.request_review()

        review = submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="dispute",
            dispute_reason="Incorrect amount.",
        )

        submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.owner,
            decision="confirm",
        )

        resolve_historical_record_dispute(
            review_id=review.id,
            actor=self.owner,
            resolution_note="The amount has been corrected.",
        )

        submit_historical_record_review(
            batch_id=self.batch.id,
            actor=self.member,
            decision="confirm",
        )

        self.batch.refresh_from_db()

        self.assertEqual(
            self.batch.status,
            HistoricalImportBatch.Status.READY,
        )


class GroupDeletionTests(GroupTestBase):

    def delete_url(self):
        return reverse(
            "groups:delete_group",
            args=[self.group.id],
        )

    def test_owner_can_delete_unstarted_group_with_members(self):
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.save(
            update_fields=["status"]
        )

        CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        response = self.client.post(self.delete_url())

        self.assertRedirects(
            response,
            reverse("groups:my_groups"),
        )

        self.assertFalse(
            AjoGroup.objects.filter(pk=self.group.pk).exists()
        )

        self.assertFalse(
            GroupMembership.objects.filter(
                pk__in=[
                    self.owner_membership.pk,
                    self.member_membership.pk,
                ]
            ).exists()
        )

        self.assertFalse(
            CycleParticipant.objects.filter(
                cycle=self.cycle
            ).exists()
        )

    def test_owner_can_delete_ready_cycle_without_rounds(self):
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.save(update_fields=["status"])

        response = self.client.post(self.delete_url())

        self.assertRedirects(
            response,
            reverse("groups:my_groups"),
        )

        self.assertFalse(
            AjoGroup.objects.filter(pk=self.group.pk).exists()
        )

    def test_owner_cannot_delete_active_cycle(self):
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save(update_fields=["status"])

        response = self.client.post(self.delete_url())

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AjoGroup.objects.filter(pk=self.group.pk).exists()
        )

    def test_owner_cannot_delete_group_with_rounds(self):
        participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )

        AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=participant,
            status=AjoRound.Status.UPCOMING,
        )

        response = self.client.post(self.delete_url())

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AjoGroup.objects.filter(pk=self.group.pk).exists()
        )

    def test_non_owner_cannot_delete_group(self):
        self.client.force_login(self.member)

        response = self.client.post(self.delete_url())

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            AjoGroup.objects.filter(pk=self.group.pk).exists()
        )

    def test_group_deletion_requires_post(self):
        response = self.client.get(self.delete_url())

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            AjoGroup.objects.filter(pk=self.group.pk).exists()
        )

    def test_anonymous_user_cannot_delete_group(self):
        self.client.logout()

        response = self.client.post(self.delete_url())

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AjoGroup.objects.filter(pk=self.group.pk).exists()
        )


class HistoricalImportFinalizationTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "onboarding_type",
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
        ])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
            status=HistoricalImportBatch.Status.READY,
        )

        self.historical_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.owner_participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )

        HistoricalPayout.objects.create(
            batch=self.batch,
            ajo_round=self.historical_round,
            amount=self.cycle.contribution_amount * 2,
            payout_date=date(2026, 12, 1),
        )
        for participant in [
            self.owner_participant,
            self.member_participant,
        ]:
            HistoricalRecordReview.objects.create(
                batch=self.batch,
                participant=participant,
                status=HistoricalRecordReview.Status.CONFIRMED,
                reviewed_at=timezone.now(),
            )

        self.first_payout_date = date(2027, 1, 15)

    def finalize(self, actor=None):
        return finalize_historical_import(
            batch_id=self.batch.id,
            actor=actor or self.owner,
            first_payout_date=self.first_payout_date,
        )
    def test_non_consecutive_historical_rounds_preserve_remaining_positions(self):
        # Expand the group to four participants.
        self.group.max_members = 4
        self.group.save(update_fields=["max_members"])

        # Create participants in original payout positions 3 and 4.
        third_user = User.objects.create_user(
            email="third@example.com",
            full_name="Third Member",
            password="StrongPassword123!",
        )

        third_membership = GroupMembership.objects.create(
            group=self.group,
            user=third_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        third_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=third_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=3,
        )

        fourth_user = User.objects.create_user(
            email="fourth@example.com",
            full_name="Fourth Member",
            password="StrongPassword123!",
        )

        fourth_membership = GroupMembership.objects.create(
            group=self.group,
            user=fourth_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        fourth_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=fourth_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=4,
        )

        # Positions 1 and 3 have already received their payouts.
        self.batch.total_completed_rounds = 2
        self.batch.save(update_fields=["total_completed_rounds"])

        third_historical_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=3,
            participant=third_participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )

        HistoricalPayout.objects.create(
            batch=self.batch,
            ajo_round=third_historical_round,
            amount=self.cycle.contribution_amount * 4,
            payout_date=date(2026, 11, 15),
        )

        # Every participant must confirm the imported historical records.
        for participant in [third_participant, fourth_participant]:
            HistoricalRecordReview.objects.create(
                batch=self.batch,
                participant=participant,
                status=HistoricalRecordReview.Status.CONFIRMED,
                reviewed_at=timezone.now(),
            )

        # Finalize the historical import.
        rounds = self.finalize()
        self.assertEqual(len(rounds), 2)

        rounds_by_number = {
            ajo_round.round_number: ajo_round
            for ajo_round in rounds
        }

        # Position 2 remains position 2.
        self.assertEqual(
            rounds_by_number[2].participant,
            self.member_participant,
        )

        # Position 4 remains position 4.
        self.assertEqual(
            rounds_by_number[4].participant,
            fourth_participant,
        )

        # Both remaining rounds are platform-managed.
        for ajo_round in rounds:
            self.assertEqual(
                ajo_round.record_source,
                AjoRound.RecordSource.PLATFORM,
            )

        # Only the first remaining round is active.
        self.assertEqual(
            rounds_by_number[2].status,
            AjoRound.Status.ACTIVE,
        )

        # The next remaining round is upcoming.
        self.assertEqual(
            rounds_by_number[4].status,
            AjoRound.Status.UPCOMING,
        )

        # Live payout dates are sequential, even though round 3 is historical.
        self.assertEqual(
            rounds_by_number[2].scheduled_date,
            date(2027, 1, 15),
        )

        self.assertEqual(
            rounds_by_number[4].scheduled_date,
            date(2027, 2, 15),
        )

        # Historical rounds remain unchanged.
        historical_rounds = AjoRound.objects.filter(
            cycle=self.cycle,
            record_source=AjoRound.RecordSource.HISTORICAL,
        ).order_by("round_number")

        self.assertEqual(
            list(historical_rounds.values_list("round_number", flat=True)),
            [1, 3],
        )
    def test_owner_can_finalize_historical_import(self):
        rounds = self.finalize()

        self.assertEqual(len(rounds), 1)
        self.assertEqual(rounds[0].round_number, 2)
        self.assertEqual(
            rounds[0].participant,
            self.member_participant,
        )
        self.assertEqual(
            rounds[0].record_source,
            AjoRound.RecordSource.PLATFORM,
        )
        self.assertEqual(
            rounds[0].status,
            AjoRound.Status.ACTIVE,
        )
        self.assertEqual(
            rounds[0].scheduled_date,
            self.first_payout_date,
        )

        self.cycle.refresh_from_db()
        self.batch.refresh_from_db()

        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.ACTIVE,
        )
        self.assertEqual(
            self.cycle.start_date,
            self.first_payout_date,
        )
        self.assertEqual(
            self.batch.status,
            HistoricalImportBatch.Status.COMPLETED,
        )

    def test_non_owner_cannot_finalize_import(self):
        with self.assertRaises(ValidationError):
            self.finalize(actor=self.member)

        self.assertEqual(
            AjoRound.objects.filter(
                cycle=self.cycle,
                record_source=AjoRound.RecordSource.PLATFORM,
            ).count(),
            0,
        )

    def test_import_must_be_ready(self):
        self.batch.status = HistoricalImportBatch.Status.REVIEW
        self.batch.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            self.finalize()

    def test_every_participant_must_confirm(self):
        review = self.batch.member_reviews.get(
            participant=self.member_participant
        )
        review.status = HistoricalRecordReview.Status.PENDING
        review.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            self.finalize()

    def test_all_historical_rounds_must_exist(self):
        HistoricalPayout.objects.filter(
            ajo_round=self.historical_round,
            batch=self.batch,
        ).delete()

        self.historical_round.delete()

        with self.assertRaises(ValidationError):
            self.finalize()

    def test_historical_round_recipient_must_match_payout_order(self):
        self.historical_round.participant = self.member_participant
        self.historical_round.save(update_fields=["participant"])

        with self.assertRaises(ValidationError):
            self.finalize()

    def test_past_first_payout_date_is_rejected(self):
        with self.assertRaises(ValidationError):
            finalize_historical_import(
                batch_id=self.batch.id,
                actor=self.owner,
                first_payout_date=timezone.localdate() - timedelta(days=1),
            )

    def test_cycle_becomes_active_and_historical_round_is_preserved(self):
        self.finalize()

        self.historical_round.refresh_from_db()

        self.assertEqual(
            self.historical_round.record_source,
            AjoRound.RecordSource.HISTORICAL,
        )
        self.assertEqual(
            self.historical_round.status,
            AjoRound.Status.COMPLETED,
        )

    def test_duplicate_finalization_is_prevented(self):
        self.finalize()

        with self.assertRaises(ValidationError):
            self.finalize()

        self.assertEqual(
            AjoRound.objects.filter(cycle=self.cycle).count(),
            2,
        )

class HistoricalImportServiceTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Mark this as an existing Ajo arrangement.
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        # Approve the second member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Add the second member to the cycle.
        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )

        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.member_participant.payout_position = 2
        self.member_participant.save(update_fields=["payout_position"])

    def test_owner_can_create_historical_import(self):

        batch = create_historical_import_batch(
            cycle_id=self.cycle.id,
            actor=self.owner,
            total_completed_rounds=1,
            notes="Imported from an existing WhatsApp Ajo.",
        )

        self.assertEqual(batch.cycle, self.cycle)
        self.assertEqual(batch.created_by, self.owner)
        self.assertEqual(batch.total_completed_rounds, 1)
        self.assertEqual(
            batch.status,
            HistoricalImportBatch.Status.DRAFT,
        )

    def test_non_owner_cannot_create_historical_import(self):

        with self.assertRaises(ValidationError):
            create_historical_import_batch(
                cycle_id=self.cycle.id,
                actor=self.member,
                total_completed_rounds=1,
            )

    def test_new_ajo_cannot_create_historical_import(self):

        self.cycle.onboarding_type = AjoCycle.OnboardingType.NEW
        self.cycle.save(update_fields=["onboarding_type"])

        with self.assertRaises(ValidationError):
            create_historical_import_batch(
                cycle_id=self.cycle.id,
                actor=self.owner,
                total_completed_rounds=1,
            )

    def test_active_cycle_cannot_create_historical_import(self):

        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_historical_import_batch(
                cycle_id=self.cycle.id,
                actor=self.owner,
                total_completed_rounds=1,
            )

    def test_completed_rounds_cannot_equal_participant_count(self):

        with self.assertRaises(ValidationError):
            create_historical_import_batch(
                cycle_id=self.cycle.id,
                actor=self.owner,
                total_completed_rounds=2,
            )

    def test_completed_rounds_cannot_be_negative(self):

        with self.assertRaises(ValidationError):
            create_historical_import_batch(
                cycle_id=self.cycle.id,
                actor=self.owner,
                total_completed_rounds=-1,
            )

    def test_duplicate_historical_import_is_prevented(self):

        create_historical_import_batch(
            cycle_id=self.cycle.id,
            actor=self.owner,
            total_completed_rounds=1,
        )

        with self.assertRaises(ValidationError):
            create_historical_import_batch(
                cycle_id=self.cycle.id,
                actor=self.owner,
                total_completed_rounds=1,
            )

class HistoricalRoundServiceTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        # Approve the second member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Create the second participant.
        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        # Assign the first position to the owner.
        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
        )

    def test_owner_can_create_historical_rounds(self):

        rounds = create_historical_rounds(
            batch_id=self.batch.id,
            actor=self.owner,
            paid_participant_ids=[self.owner_participant.id],
        )

        self.assertEqual(len(rounds), 1)

        self.assertEqual(rounds[0].round_number, 1)
        self.assertEqual(
            rounds[0].participant,
            self.owner_participant,
        )
        self.assertEqual(
            rounds[0].record_source,
            AjoRound.RecordSource.HISTORICAL,
        )
        self.assertEqual(
            rounds[0].status,
            AjoRound.Status.COMPLETED,
        )

    def test_historical_rounds_preserve_original_order(self):

        # Add a third participant so two completed rounds are possible.
        third_membership = GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        third_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=third_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=3,
        )

        self.batch.total_completed_rounds = 2
        self.batch.save(update_fields=["total_completed_rounds"])

        rounds = create_historical_rounds(
            batch_id=self.batch.id,
            actor=self.owner,
            paid_participant_ids=[
                self.owner_participant.id,
                self.member_participant.id,
            ],
        )

        self.assertEqual(len(rounds), 2)

        self.assertEqual(
            [item.round_number for item in rounds],
            [1, 2],
        )

        self.assertEqual(
            rounds[0].participant,
            self.owner_participant,
        )

        self.assertEqual(
            rounds[1].participant,
            self.member_participant,
        )

        self.assertNotEqual(
            rounds[1].participant,
            third_participant,
        )

    def test_non_owner_cannot_create_historical_rounds(self):

        with self.assertRaises(ValidationError):
            create_historical_rounds(
                batch_id=self.batch.id,
                actor=self.member,
                paid_participant_ids=[self.owner_participant.id],
            )

    def test_incomplete_payout_order_is_rejected(self):

        self.member_participant.payout_position = None
        self.member_participant.save(update_fields=["payout_position"])

        with self.assertRaises(ValidationError):
            create_historical_rounds(
                batch_id=self.batch.id,
                actor=self.owner,
                paid_participant_ids=[self.owner_participant.id],
            )

        self.assertEqual(
            AjoRound.objects.filter(cycle=self.cycle).count(),
            0,
        )

    def test_existing_rounds_prevent_duplicate_creation(self):

        AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.owner_participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )

        with self.assertRaises(ValidationError):
            create_historical_rounds(
                batch_id=self.batch.id,
                actor=self.owner,
                paid_participant_ids=[self.owner_participant.id],
            )

    def test_non_draft_batch_cannot_create_rounds(self):

        self.batch.status = HistoricalImportBatch.Status.REVIEW
        self.batch.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_historical_rounds(
                batch_id=self.batch.id,
                actor=self.owner,
                paid_participant_ids=[self.owner_participant.id],
            )

    def test_zero_completed_rounds_creates_no_historical_rounds(self):

        self.batch.total_completed_rounds = 0
        self.batch.save(update_fields=["total_completed_rounds"])

        rounds = create_historical_rounds(
            batch_id=self.batch.id,
            actor=self.owner,
            paid_participant_ids=[],
        )

        self.assertEqual(rounds, [])

        self.assertEqual(
            AjoRound.objects.filter(cycle=self.cycle).count(),
            0,
        )


class HistoricalContributionServiceTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Convert the cycle into an existing Ajo arrangement.
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        # Approve the second member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Create the second cycle participant.
        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        # Give the owner the first payout position.
        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        # Create a historical import batch.
        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
        )

        # Create one completed historical round.
        self.historical_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.owner_participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )

        self.contribution_data = {
            "batch_id": self.batch.id,
            "round_id": self.historical_round.id,
            "participant_id": self.member_participant.id,
            "actor": self.owner,
            "amount": Decimal("5000.00"),
            "contribution_date": timezone.now().date(),
            "reference": "BANK-TRANSFER-001",
            "notes": "First contribution.",
        }

    def test_owner_can_record_historical_contribution(self):
        contribution = create_historical_contribution(
            **self.contribution_data
        )

        self.assertEqual(
            contribution.amount,
            Decimal("5000.00"),
        )
        self.assertEqual(
            contribution.participant,
            self.member_participant,
        )
        self.assertEqual(
            contribution.ajo_round,
            self.historical_round,
        )
        self.assertEqual(contribution.batch, self.batch)
        self.assertEqual(
            contribution.reference,
            "BANK-TRANSFER-001",
        )

    def test_future_contribution_date_is_rejected_by_service(self):
        data = self.contribution_data.copy()
        data["contribution_date"] = timezone.localdate() + timedelta(days=1)

        with self.assertRaises(ValidationError):
            create_historical_contribution(**data)

        self.assertEqual(HistoricalContribution.objects.count(), 0)

    def test_multiple_partial_contributions_are_allowed(self):
        first_payment = create_historical_contribution(
            **self.contribution_data
        )

        second_data = self.contribution_data.copy()
        second_data["amount"] = Decimal("3000.00")
        second_data["reference"] = "BANK-TRANSFER-002"
        second_data["notes"] = "Second contribution."

        second_payment = create_historical_contribution(
            **second_data
        )

        self.assertNotEqual(
            first_payment.id,
            second_payment.id,
        )

        self.assertEqual(
            HistoricalContribution.objects.filter(
                batch=self.batch,
                ajo_round=self.historical_round,
                participant=self.member_participant,
            ).count(),
            2,
        )

        total_paid = sum(
            HistoricalContribution.objects.filter(
                batch=self.batch,
                ajo_round=self.historical_round,
                participant=self.member_participant,
            ).values_list("amount", flat=True)
        )

        self.assertEqual(total_paid, Decimal("8000.00"))

    def test_non_owner_cannot_record_contribution(self):
        data = self.contribution_data.copy()
        data["actor"] = self.member

        with self.assertRaises(ValidationError):
            create_historical_contribution(**data)

        self.assertEqual(
            HistoricalContribution.objects.count(),
            0,
        )

    def test_participant_from_another_cycle_is_rejected(self):
        another_cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=2,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=self.group.contribution_amount,
            frequency=self.group.frequency,
            payout_method=self.group.payout_method,
            start_date=self.group.start_date,
            status=AjoCycle.Status.SETUP,
        )

        another_participant = CycleParticipant.objects.create(
            cycle=another_cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        data = self.contribution_data.copy()
        data["participant_id"] = another_participant.id

        with self.assertRaises(ValidationError):
            create_historical_contribution(**data)

    def test_platform_round_cannot_receive_historical_contribution(self):
        self.historical_round.record_source = AjoRound.RecordSource.PLATFORM
        self.historical_round.save(update_fields=["record_source"])

        with self.assertRaises(ValidationError):
            create_historical_contribution(**self.contribution_data)

    def test_non_draft_batch_cannot_receive_contributions(self):
        self.batch.status = HistoricalImportBatch.Status.REVIEW
        self.batch.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_historical_contribution(**self.contribution_data)

    def test_zero_amount_is_rejected(self):
        data = self.contribution_data.copy()
        data["amount"] = Decimal("0.00")

        with self.assertRaises(ValidationError):
            create_historical_contribution(**data)

        self.assertEqual(
            HistoricalContribution.objects.count(),
            0,
        )


class HistoricalPayoutServiceTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
        )

        self.historical_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.owner_participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )

        self.payout_data = {
            "batch_id": self.batch.id,
            "round_id": self.historical_round.id,
            "actor": self.owner,
            "amount": Decimal("20000.00"),
            "payout_date": date(2026, 1, 15),
            "reference": "HIST-PAYOUT-001",
            "notes": "Historical payout recorded.",
        }

    def test_owner_can_record_historical_payout(self):
        payout = record_historical_payout(**self.payout_data)

        self.assertEqual(payout.batch, self.batch)
        self.assertEqual(payout.ajo_round, self.historical_round)
        self.assertEqual(payout.amount, Decimal("20000.00"))
        self.assertEqual(payout.reference, "HIST-PAYOUT-001")

    def test_future_payout_date_is_rejected_by_service(self):
        data = self.payout_data.copy()
        data["payout_date"] = timezone.localdate() + timedelta(days=1)

        with self.assertRaises(ValidationError):
            record_historical_payout(**data)

        self.assertEqual(HistoricalPayout.objects.count(), 0)


    def test_non_owner_cannot_record_historical_payout(self):
        data = self.payout_data.copy()
        data["actor"] = self.member

        with self.assertRaises(ValidationError):
            record_historical_payout(**data)

        self.assertEqual(HistoricalPayout.objects.count(), 0)

    def test_duplicate_payout_for_same_round_is_rejected(self):
        record_historical_payout(**self.payout_data)

        with self.assertRaises(ValidationError):
            record_historical_payout(**self.payout_data)

        self.assertEqual(HistoricalPayout.objects.count(), 1)

    def test_database_rejects_duplicate_historical_payout_for_round(self):
        record_historical_payout(**self.payout_data)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HistoricalPayout.objects.create(
                    batch=self.batch,
                    ajo_round=self.historical_round,
                    amount=Decimal("20000.00"),
                    payout_date=date(2026, 1, 15),
                    reference="HIST-PAYOUT-DUPLICATE",
                    notes="Testing database uniqueness constraint.",
                )

        self.assertEqual(
            HistoricalPayout.objects.filter(
                ajo_round=self.historical_round,
            ).count(),
            1,
        )
    def test_platform_round_cannot_receive_historical_payout(self):
        self.historical_round.record_source = AjoRound.RecordSource.PLATFORM
        self.historical_round.save(update_fields=["record_source"])

        with self.assertRaises(ValidationError):
            record_historical_payout(**self.payout_data)

        self.assertEqual(HistoricalPayout.objects.count(), 0)

    def test_non_completed_round_cannot_receive_historical_payout(self):
        self.historical_round.status = AjoRound.Status.UPCOMING
        self.historical_round.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            record_historical_payout(**self.payout_data)

    def test_non_draft_batch_cannot_receive_historical_payout(self):
        self.batch.status = HistoricalImportBatch.Status.REVIEW
        self.batch.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            record_historical_payout(**self.payout_data)

    def test_invalid_amount_is_rejected(self):
        data = self.payout_data.copy()
        data["amount"] = Decimal("0.00")

        with self.assertRaises(ValidationError):
            record_historical_payout(**data)

        self.assertEqual(HistoricalPayout.objects.count(), 0)

    def test_round_from_another_cycle_is_rejected(self):
        another_cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=2,
            onboarding_type=AjoCycle.OnboardingType.EXISTING,
            contribution_amount=self.group.contribution_amount,
            frequency=self.group.frequency,
            payout_method=self.group.payout_method,
            start_date=self.group.start_date,
            status=AjoCycle.Status.SETUP,
        )

        another_round = AjoRound.objects.create(
            cycle=another_cycle,
            round_number=1,
            participant=CycleParticipant.objects.create(
                cycle=another_cycle,
                membership=self.owner_membership,
                status=CycleParticipant.Status.ACTIVE,
            ),
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )

        data = self.payout_data.copy()
        data["round_id"] = another_round.id

        with self.assertRaises(ValidationError):
            record_historical_payout(**data)


class PayoutSchedulingTests(TestCase):

    def test_daily_schedule(self):
        dates = calculate_payout_dates(
            start_date=date(2027, 1, 1),
            frequency=AjoGroup.Frequency.DAILY,
            number_of_rounds=3,
        )

        self.assertEqual(
            dates,
            [
                date(2027, 1, 1),
                date(2027, 1, 2),
                date(2027, 1, 3),
            ],
        )

    def test_weekly_schedule(self):
        dates = calculate_payout_dates(
            start_date=date(2027, 1, 1),
            frequency=AjoGroup.Frequency.WEEKLY,
            number_of_rounds=3,
        )

        self.assertEqual(
            dates,
            [
                date(2027, 1, 1),
                date(2027, 1, 8),
                date(2027, 1, 15),
            ],
        )

    def test_biweekly_schedule(self):
        dates = calculate_payout_dates(
            start_date=date(2027, 1, 1),
            frequency=AjoGroup.Frequency.BIWEEKLY,
            number_of_rounds=3,
        )

        self.assertEqual(
            dates,
            [
                date(2027, 1, 1),
                date(2027, 1, 15),
                date(2027, 1, 29),
            ],
        )

    def test_monthly_schedule_preserves_original_day(self):
        dates = calculate_payout_dates(
            start_date=date(2027, 1, 31),
            frequency=AjoGroup.Frequency.MONTHLY,
            number_of_rounds=3,
        )

        self.assertEqual(
            dates,
            [
                date(2027, 1, 31),
                date(2027, 2, 28),
                date(2027, 3, 31),
            ],
        )

    def test_monthly_schedule_handles_leap_year(self):
        dates = calculate_payout_dates(
            start_date=date(2028, 1, 31),
            frequency=AjoGroup.Frequency.MONTHLY,
            number_of_rounds=3,
        )

        self.assertEqual(
            dates,
            [
                date(2028, 1, 31),
                date(2028, 2, 29),
                date(2028, 3, 31),
            ],
        )

    def test_monthly_schedule_crosses_year_boundary(self):
        dates = calculate_payout_dates(
            start_date=date(2027, 11, 30),
            frequency=AjoGroup.Frequency.MONTHLY,
            number_of_rounds=4,
        )

        self.assertEqual(
            dates,
            [
                date(2027, 11, 30),
                date(2027, 12, 30),
                date(2028, 1, 30),
                date(2028, 2, 29),
            ],
        )

    def test_rejects_zero_rounds(self):
        with self.assertRaises(ValidationError):
            calculate_payout_dates(
                start_date=date(2027, 1, 1),
                frequency=AjoGroup.Frequency.WEEKLY,
                number_of_rounds=0,
            )

    def test_rejects_unsupported_frequency(self):
        with self.assertRaises(ValidationError):
            calculate_payout_dates(
                start_date=date(2027, 1, 1),
                frequency="yearly",
                number_of_rounds=3,
            )


class NewCycleActivationTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Approve the second member and add them to this cycle.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.second_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        owner_participant.payout_position = 1
        owner_participant.save(update_fields=["payout_position"])

        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
            "updated_at",
        ])

        self.first_payout_date = timezone.localdate() + timedelta(days=1)

    def activate(self, **overrides):
        data = {
            "cycle_id": self.cycle.id,
            "actor": self.owner,
            "first_payout_date": self.first_payout_date,
        }
        data.update(overrides)
        return activate_new_cycle(**data)

    def test_activates_cycle_and_creates_platform_rounds(self):
        rounds = self.activate()

        self.cycle.refresh_from_db()

        self.assertEqual(self.cycle.status, AjoCycle.Status.ACTIVE)
        self.assertEqual(self.cycle.start_date, self.first_payout_date)
        self.assertEqual(len(rounds), 2)

        first_round = rounds[0]
        second_round = rounds[1]

        self.assertEqual(first_round.round_number, 1)
        self.assertEqual(first_round.participant.payout_position, 1)
        self.assertEqual(first_round.status, AjoRound.Status.ACTIVE)

        self.assertEqual(second_round.round_number, 2)
        self.assertEqual(second_round.participant.payout_position, 2)
        self.assertEqual(second_round.status, AjoRound.Status.UPCOMING)

        for ajo_round in rounds:
            self.assertEqual(
                ajo_round.record_source,
                AjoRound.RecordSource.PLATFORM,
            )
            self.assertIsNone(ajo_round.payout_date)
        self.assertEqual(
                GroupNotification.objects.filter(
                    group=self.group,
                    notification_type=(
                        GroupNotification.NotificationType.CYCLE_ACTIVATED
                    ),
                ).count(),
                2,
            )

    def test_rejects_non_owner(self):
        with self.assertRaises(ValidationError):
            self.activate(actor=self.other_user)

        self.cycle.refresh_from_db()
        self.assertEqual(self.cycle.status, AjoCycle.Status.READY)
        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_rejects_cycle_that_is_not_ready(self):
        self.cycle.status = AjoCycle.Status.SETUP
        self.cycle.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            self.activate()

        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_rejects_unconfirmed_rotation(self):
        self.cycle.rotation_confirmed_at = None
        self.cycle.rotation_confirmed_by = None
        self.cycle.save(update_fields=[
            "rotation_confirmed_at",
            "rotation_confirmed_by",
        ])

        with self.assertRaises(ValidationError):
            self.activate()

        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_rejects_past_first_payout_date(self):
        past_date = timezone.localdate() - timedelta(days=1)

        with self.assertRaises(ValidationError):
            self.activate(first_payout_date=past_date)

        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_rejects_unapproved_participant_membership(self):
        self.member_membership.status = GroupMembership.Status.PENDING
        self.member_membership.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            self.activate()

        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_rejects_non_consecutive_positions(self):
        self.second_participant.payout_position = 3
        self.second_participant.save(update_fields=["payout_position"])

        with self.assertRaises(ValidationError):
            self.activate()

        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_rejects_historical_cycle(self):
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        with self.assertRaises(ValidationError):
            self.activate()

        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_round_creation_failure_rolls_back_activation(self):
        original_start_date = self.cycle.start_date
        original_save = AjoRound.save
        save_calls = 0

        def fail_on_second_save(round_instance, *args, **kwargs):
            nonlocal save_calls
            save_calls += 1

            if save_calls == 2:
                raise RuntimeError("Simulated round creation failure.")

            return original_save(round_instance, *args, **kwargs)

        with patch.object(
            AjoRound,
            "save",
            autospec=True,
            side_effect=fail_on_second_save,
        ):
            with self.assertRaises(RuntimeError):
                self.activate()

        self.cycle.refresh_from_db()

        self.assertEqual(save_calls, 2)
        self.assertEqual(self.cycle.status, AjoCycle.Status.READY)
        self.assertEqual(self.cycle.start_date, original_start_date)
        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_rejects_duplicate_activation(self):
        self.activate()

        with self.assertRaises(ValidationError):
            self.activate()

        self.assertEqual(self.cycle.rounds.count(), 2)

    def test_rejects_participant_from_another_group(self):
        other_group = AjoGroup.objects.create(
            owner=self.other_user,
            name="Another Ajo Group",
            contribution_amount=Decimal("10000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=3,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )

        foreign_membership = GroupMembership.objects.create(
            group=other_group,
            user=self.other_user,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.other_user,
            reviewed_at=timezone.now(),
        )

        CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=foreign_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=3,
        )

        with self.assertRaises(ValidationError):
            self.activate()

        self.cycle.refresh_from_db()
        self.assertEqual(self.cycle.status, AjoCycle.Status.READY)
        self.assertEqual(self.cycle.rounds.count(), 0)


    def test_rejects_fewer_than_two_active_participants(self):
        self.second_participant.status = CycleParticipant.Status.WITHDRAWN
        self.second_participant.payout_position = None
        self.second_participant.save(
            update_fields=["status", "payout_position"]
        )

        with self.assertRaises(ValidationError):
            self.activate()

        self.cycle.refresh_from_db()
        self.assertEqual(self.cycle.status, AjoCycle.Status.READY)
        self.assertEqual(self.cycle.rounds.count(), 0)


    def test_rejects_invalid_first_payout_date_values(self):
        invalid_values = [
            None,
            timezone.now(),
            "not-a-date",
        ]

        for invalid_value in invalid_values:
            with self.subTest(value=invalid_value):
                with self.assertRaises(ValidationError):
                    self.activate(first_payout_date=invalid_value)

                self.cycle.refresh_from_db()
                self.assertEqual(self.cycle.status, AjoCycle.Status.READY)
                self.assertEqual(self.cycle.rounds.count(), 0)


    def test_existing_rounds_prevent_activation_without_changing_cycle(self):
        original_start_date = self.cycle.start_date

        AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=CycleParticipant.objects.get(
                cycle=self.cycle,
                membership=self.owner_membership,
            ),
            record_source=AjoRound.RecordSource.PLATFORM,
            scheduled_date=self.first_payout_date,
            status=AjoRound.Status.UPCOMING,
        )

        with self.assertRaises(ValidationError):
            self.activate()

        self.cycle.refresh_from_db()

        self.assertEqual(self.cycle.status, AjoCycle.Status.READY)
        self.assertEqual(self.cycle.start_date, original_start_date)
        self.assertEqual(self.cycle.rounds.count(), 1)


class ActivateCycleViewTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Approve the second member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Add the second cycle participant.
        self.second_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        # Assign the owner's payout position.
        owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        owner_participant.payout_position = 1
        owner_participant.save(update_fields=["payout_position"])

        # Prepare a confirmed, ready new cycle.
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
            "updated_at",
        ])

        self.first_payout_date = timezone.localdate() + timedelta(days=1)

        self.payment_details = GroupPaymentDetails.objects.create(
            group=self.group,
            bank_name="Access Bank",
            account_name="Group Owner",
            account_number="0123456789",
            updated_by=self.owner,
        )

        self.activation_url = reverse(
            "groups:activate_cycle",
            args=[self.group.id, self.cycle.id],
        )

    def test_non_owner_cannot_access_activation_page(self):
        self.client.force_login(self.member)

        response = self.client.get(self.activation_url)

        self.assertEqual(response.status_code, 404)

    def test_owner_can_view_activation_page(self):
        with patch(
            "groups.views.render",
            return_value=HttpResponse("Activation page"),
        ) as mock_render:

            response = self.client.get(self.activation_url)

        self.assertEqual(response.status_code, 200)

        mock_render.assert_called_once()

        args = mock_render.call_args.args

        self.assertEqual(
            args[1],
            "groups/activate_cycle.html",
        )

        context = args[2]

        self.assertEqual(context["group"], self.group)
        self.assertEqual(context["cycle"], self.cycle)
        self.assertIn("form", context)
        self.assertIn("participants", context)

    def test_invalid_date_form_does_not_activate_cycle(self):
        with patch(
            "groups.views.render",
            return_value=HttpResponse("Activation page"),
        ) as mock_render, patch(
            "groups.views.activate_new_cycle"
        ) as mock_activate:

            response = self.client.post(
                self.activation_url,
                {"first_payout_date": ""},
            )

        self.assertEqual(response.status_code, 200)
        mock_activate.assert_not_called()

        form = mock_render.call_args.args[2]["form"]

        self.assertTrue(form.errors)
        self.assertIn("first_payout_date", form.errors)

        self.cycle.refresh_from_db()

        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.READY,
        )
        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_activation_page_shows_bank_details_readiness(self):
        with patch(
            "groups.views.render",
            return_value=HttpResponse("Activation page"),
        ) as mock_render:
            response = self.client.get(self.activation_url)

        self.assertEqual(response.status_code, 200)
        context = mock_render.call_args.args[2]
        self.assertTrue(context["bank_details_configured"])
        self.assertEqual(context["payment_details"], self.payment_details)

    def test_owner_cannot_activate_cycle_without_bank_details(self):
        self.payment_details.delete()

        with patch(
            "groups.views.render",
            return_value=HttpResponse("Activation page"),
        ) as mock_render, patch(
            "groups.views.activate_new_cycle"
        ) as mock_activate:
            response = self.client.post(
                self.activation_url,
                {"first_payout_date": self.first_payout_date.isoformat()},
            )

        self.assertEqual(response.status_code, 200)
        mock_activate.assert_not_called()
        form = mock_render.call_args.args[2]["form"]
        self.assertTrue(
            any("bank details" in error.lower() for error in form.non_field_errors())
        )
        self.assertFalse(mock_render.call_args.args[2]["bank_details_configured"])
        self.cycle.refresh_from_db()
        self.assertEqual(self.cycle.status, AjoCycle.Status.READY)
        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_owner_can_activate_cycle_with_valid_date(self):
        with patch(
            "groups.views.activate_new_cycle",
            return_value=[],
        ) as mock_activate:

            response = self.client.post(
                self.activation_url,
                {
                    "first_payout_date": (
                        self.first_payout_date.isoformat()
                    ),
                },
            )

        self.assertEqual(response.status_code, 302)

        self.assertRedirects(
            response,
            reverse(
                "groups:cycle_overview",
                args=[self.group.id],
            ),
        )

        mock_activate.assert_called_once()

        kwargs = mock_activate.call_args.kwargs

        self.assertEqual(kwargs["cycle_id"], self.cycle.id)
        self.assertEqual(kwargs["actor"], self.owner)
        self.assertEqual(
            kwargs["first_payout_date"],
            self.first_payout_date,
        )

    def test_selecting_paid_participant_automatically_uses_basic_migration(self):
        from types import SimpleNamespace

        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        with patch(
            "groups.views.create_historical_import_batch",
            return_value=SimpleNamespace(id=987),
        ) as create_batch, patch(
            "groups.views.create_historical_rounds"
        ) as create_rounds, patch(
            "groups.views.finalize_historical_import"
        ) as finalize_import, patch(
            "groups.views.activate_new_cycle"
        ) as activate_new:
            response = self.client.post(
                self.activation_url,
                {
                    "first_payout_date": self.first_payout_date.isoformat(),
                    "already_paid_participants": [str(self.second_participant.id)],
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertRedirects(
            response,
            reverse("groups:cycle_overview", args=[self.group.id]),
        )
        self.assertEqual(
            create_batch.call_args.kwargs["migration_mode"],
            HistoricalImportBatch.MigrationMode.BASIC,
        )
        create_rounds.assert_called_once()
        finalize_import.assert_called_once()
        activate_new.assert_not_called()

    def test_no_paid_participants_starts_tracking_from_first_round(self):
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        with patch(
            "groups.views.activate_new_cycle",
            return_value=[],
        ) as activate_new, patch(
            "groups.views.create_historical_import_batch"
        ) as create_batch:
            response = self.client.post(
                self.activation_url,
                {"first_payout_date": self.first_payout_date.isoformat()},
            )

        self.assertEqual(response.status_code, 302)
        activate_new.assert_called_once()
        create_batch.assert_not_called()

    def test_service_validation_error_is_returned_to_owner(self):
        with patch(
            "groups.views.render",
            return_value=HttpResponse("Activation page"),
        ) as mock_render, patch(
            "groups.views.activate_new_cycle",
            side_effect=ValidationError(
                "The payout rotation is no longer valid."
            ),
        ):

            response = self.client.post(
                self.activation_url,
                {
                    "first_payout_date": (
                        self.first_payout_date.isoformat()
                    ),
                },
            )

        self.assertEqual(response.status_code, 200)
        form = mock_render.call_args.args[2]["form"]

        self.assertIn(
            "The payout rotation is no longer valid.",
            form.non_field_errors(),
        )

        self.cycle.refresh_from_db()

        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.READY,
        )
        self.assertEqual(self.cycle.rounds.count(), 0)

    def test_ineligible_cycle_cannot_be_activated(self):
        self.cycle.status = AjoCycle.Status.SETUP
        self.cycle.save(update_fields=["status"])

        with patch(
            "groups.views.activate_new_cycle"
        ) as mock_activate:

            response = self.client.get(self.activation_url)

        self.assertEqual(response.status_code, 302)

        self.assertRedirects(
            response,
            reverse(
                "groups:cycle_overview",
                args=[self.group.id],
            ),
        )

        mock_activate.assert_not_called()

class GroupPaymentDetailsServiceTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.valid_details = {
            "bank_name": "Access Bank",
            "account_name": "Group Owner",
            "account_number": "0123456789",
            "reason": "Initial contribution account setup",
        }

    def test_owner_can_create_group_payment_details(self):
        details = update_group_payment_details(
            group_id=self.group.id,
            actor=self.owner,
            **self.valid_details,
        )

        self.assertEqual(details.group, self.group)
        self.assertEqual(details.version, 1)
        self.assertEqual(details.bank_name, "Access Bank")

        self.assertEqual(
            GroupPaymentDetailsHistory.objects.filter(
                group=self.group
            ).count(),
            1,
        )

    def test_initial_setup_notifies_approved_members_only(self):
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.save(update_fields=["status"])

        update_group_payment_details(
            group_id=self.group.id,
            actor=self.owner,
            **self.valid_details,
        )

        notifications = GroupNotification.objects.filter(
            group=self.group
        )

        self.assertEqual(notifications.count(), 2)

        self.assertSetEqual(
            set(notifications.values_list("recipient_id", flat=True)),
            {self.owner.id, self.member.id},
        )

        self.assertFalse(
            notifications.filter(
                message__contains="0123456789"
            ).exists()
        )

    def test_account_name_must_match_group_owner_full_name(self):
        invalid_details = {
            **self.valid_details,
            "account_name": "Someone Else",
        }

        with self.assertRaises(ValidationError):
            update_group_payment_details(
                group_id=self.group.id,
                actor=self.owner,
                **invalid_details,
            )

        self.assertFalse(
            GroupPaymentDetails.objects.filter(group=self.group).exists()
        )

    def test_account_name_match_is_case_and_spacing_insensitive(self):
        details = update_group_payment_details(
            group_id=self.group.id,
            actor=self.owner,
            **{
                **self.valid_details,
                "account_name": "  group   owner ",
            },
        )
        self.assertEqual(details.account_name, "group owner")

    def test_non_owner_cannot_change_payment_details(self):
        with self.assertRaises(ValidationError):
            update_group_payment_details(
                group_id=self.group.id,
                actor=self.other_user,
                **self.valid_details,
            )

        self.assertFalse(
            GroupPaymentDetails.objects.filter(
                group=self.group
            ).exists()
        )

    def test_payment_details_update_creates_new_history_version(self):
        details = update_group_payment_details(
            group_id=self.group.id,
            actor=self.owner,
            **self.valid_details,
        )

        updated_details = {
            "bank_name": "GTBank",
            "account_name": "Group Owner",
            "account_number": "9876543210",
            "reason": "The group changed its contribution account",
        }

        details = update_group_payment_details(
            group_id=self.group.id,
            actor=self.owner,
            **updated_details,
        )

        self.assertEqual(details.version, 2)
        self.assertEqual(details.bank_name, "GTBank")

        history = GroupPaymentDetailsHistory.objects.filter(
            group=self.group
        ).order_by("version")

        self.assertEqual(history.count(), 2)
        self.assertEqual(history.first().version, 1)
        self.assertEqual(history.last().version, 2)
        self.assertEqual(
            history.last().old_account_number,
            "0123456789",
        )

    def test_invalid_account_number_is_rejected(self):
        invalid_details = {
            **self.valid_details,
            "account_number": "12345",
        }

        with self.assertRaises(ValidationError):
            update_group_payment_details(
                group_id=self.group.id,
                actor=self.owner,
                **invalid_details,
            )

        self.assertFalse(
            GroupPaymentDetails.objects.filter(
                group=self.group
            ).exists()
        )

    def test_change_reason_is_required(self):
        invalid_details = {
            **self.valid_details,
            "reason": "   ",
        }

        with self.assertRaises(ValidationError):
            update_group_payment_details(
                group_id=self.group.id,
                actor=self.owner,
                **invalid_details,
            )

    def test_identical_details_do_not_create_another_version(self):
        update_group_payment_details(
            group_id=self.group.id,
            actor=self.owner,
            **self.valid_details,
        )

        with self.assertRaises(ValidationError):
            update_group_payment_details(
                group_id=self.group.id,
                actor=self.owner,
                **self.valid_details,
            )

        self.assertEqual(
            GroupPaymentDetailsHistory.objects.filter(
                group=self.group
            ).count(),
            1,
        )


class NotificationCentreTests(GroupTestBase):

    def create_notification(self, recipient, is_read=False):
        return GroupNotification.objects.create(
            group=self.group,
            recipient=recipient,
            actor=self.owner,
            notification_type=(
                GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED
            ),
            title="Group payment details updated",
            message="The group contribution bank details have been updated.",
            is_read=is_read,
            read_at=timezone.now() if is_read else None,
        )

    def test_notification_list_shows_only_current_users_notifications(self):
        owner_notification = self.create_notification(self.owner)
        self.create_notification(self.member)

        response = self.client.get(
            reverse("groups:notification_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, owner_notification.title)
        self.assertEqual(
            list(response.context["notifications"]),
            [owner_notification],
        )

    def test_mark_all_as_read_updates_only_current_users_notifications(self):
        owner_unread = self.create_notification(self.owner)
        member_unread = self.create_notification(self.member)

        response = self.client.post(
            reverse("groups:mark_all_notifications_read")
        )

        self.assertRedirects(
            response,
            reverse("groups:notification_list"),
        )

        owner_unread.refresh_from_db()
        member_unread.refresh_from_db()

        self.assertTrue(owner_unread.is_read)
        self.assertIsNotNone(owner_unread.read_at)

        self.assertFalse(member_unread.is_read)
        self.assertIsNone(member_unread.read_at)

    def test_mark_all_as_read_does_not_change_already_read_notifications(self):
        notification = self.create_notification(
            self.owner,
            is_read=True,
        )
        original_read_at = notification.read_at

        self.client.post(
            reverse("groups:mark_all_notifications_read")
        )

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)
        self.assertEqual(notification.read_at, original_read_at)

    def test_mark_all_as_read_rejects_get_requests(self):
        response = self.client.get(
            reverse("groups:mark_all_notifications_read")
        )

        self.assertEqual(response.status_code, 405)

    def test_user_cannot_mark_another_users_notification_as_read(self):
        notification = self.create_notification(self.member)

        response = self.client.post(
            reverse(
                "groups:mark_notification_read",
                args=[notification.id],
            )
        )

        self.assertEqual(response.status_code, 404)

        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_notification_list_unread_count_is_correct(self):
        self.create_notification(self.owner)
        self.create_notification(self.owner)
        self.create_notification(self.owner, is_read=True)

        response = self.client.get(
            reverse("groups:notification_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unread_count"], 2)

    def test_notification_status_returns_only_current_users_unread_count(self):
        self.create_notification(self.owner)
        self.create_notification(self.owner)
        self.create_notification(self.member)

        response = self.client.get(
            reverse("groups:notification_status")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"unread_count": 2})

class NotificationServiceTests(GroupTestBase):

    def test_notify_group_members_notifies_approved_members_only(self):
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.save(update_fields=["status"])

        notifications = notify_group_members(
            group=self.group,
            actor=self.owner,
            notification_type=(
                GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED
            ),
            title="Test notification",
            message="This is a test notification.",
        )

        self.assertEqual(len(notifications), 2)

        recipients = {
            notification.recipient_id
            for notification in notifications
        }

        self.assertEqual(
            recipients,
            {self.owner.id, self.member.id},
        )

    def test_notify_group_members_does_not_notify_pending_members(self):
        notifications = notify_group_members(
            group=self.group,
            actor=self.owner,
            notification_type=(
                GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED
            ),
            title="Test notification",
            message="This is a test notification.",
        )

        self.assertEqual(len(notifications), 1)
        self.assertEqual(
            notifications[0].recipient_id,
            self.owner.id,
        )

    def test_notify_group_members_returns_empty_list_without_members(self):
        GroupMembership.objects.filter(
            group=self.group,
        ).update(status=GroupMembership.Status.PENDING)

        notifications = notify_group_members(
            group=self.group,
            actor=self.owner,
            notification_type=(
                GroupNotification.NotificationType.PAYMENT_DETAILS_UPDATED
            ),
            title="Test notification",
            message="This is a test notification.",
        )

        self.assertEqual(notifications, [])

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="AjoCircle <no-reply@example.com>",
    )
    def test_unverified_recipient_does_not_receive_financial_notification_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            create_group_notification(
                group=self.group,
                recipient=self.member,
                actor=self.owner,
                notification_type=GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED,
                title="Contribution submitted",
                message="A contribution is waiting for your review.",
            )

        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="AjoCircle <no-reply@example.com>",
        SITE_URL="https://ajocircle.example",
    )
    def test_single_notification_sends_custom_branded_email_to_recipient(self):
        self.member.email_verified = True
        self.member.save(update_fields=["email_verified"])
        with self.captureOnCommitCallbacks(execute=True):
            notification = create_group_notification(
                group=self.group,
                recipient=self.member,
                actor=self.owner,
                notification_type=GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED,
                title="Contribution submitted",
                message="A contribution is waiting for your review.",
            )

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.member.email])
        self.assertEqual(
            mail.outbox[0].from_email,
            "AjoCircle <no-reply@example.com>",
        )
        self.assertIn("AjoCircle", mail.outbox[0].subject)
        self.assertIn("A contribution is waiting", mail.outbox[0].body)
        self.assertIn("https://ajocircle.example/groups/notifications/", mail.outbox[0].body)
        self.assertIsNotNone(notification.pk)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="AjoCircle <no-reply@example.com>",
    )
    def test_group_notifications_email_only_approved_members(self):
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.save(update_fields=["status"])
        User.objects.filter(pk__in=[self.owner.pk, self.member.pk]).update(email_verified=True)

        with self.captureOnCommitCallbacks(execute=True):
            notifications = notify_group_members(
                group=self.group,
                actor=self.owner,
                notification_type=GroupNotification.NotificationType.CYCLE_ACTIVATED,
                title="Cycle activated",
                message="Your Ajo cycle is now active.",
            )

        self.assertEqual(len(notifications), 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(
            {message.to[0] for message in mail.outbox},
            {self.owner.email, self.member.email},
        )


class WorkflowMembershipNotificationTests(GroupTestBase):

    def test_new_join_request_notifies_group_owner(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            reverse(
                "groups:request_to_join",
                args=[self.group.invitation_token],
            )
        )

        self.assertEqual(response.status_code, 302)

        notification = GroupNotification.objects.get(
            recipient=self.owner,
            notification_type=(
                GroupNotification.NotificationType.MEMBERSHIP_REQUESTED
            ),
        )

        self.assertEqual(notification.actor, self.other_user)

    def test_approval_notifies_applicant(self):
        self.client.force_login(self.owner)
        self.client.post(
            reverse(
                "groups:approve_member",
                args=[self.group.id, self.member_membership.id],
            )
        )

        self.assertTrue(
            GroupNotification.objects.filter(
                recipient=self.member,
                notification_type=(
                    GroupNotification.NotificationType.MEMBERSHIP_APPROVED
                ),
            ).exists()
        )

    def test_rejection_notifies_applicant(self):
        self.client.force_login(self.owner)

        self.client.post(
            reverse(
                "groups:reject_member",
                args=[self.group.id, self.member_membership.id],
            )
        )

        self.assertTrue(
            GroupNotification.objects.filter(
                recipient=self.member,
                notification_type=(
                    GroupNotification.NotificationType.MEMBERSHIP_REJECTED
                ),
            ).exists()
        )

    def test_removal_notifies_affected_member(self):
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.save(update_fields=["status"])

        self.client.force_login(self.owner)

        self.client.post(
            reverse(
                "groups:remove_member",
                args=[self.group.id, self.member_membership.id],
            ),
            {"removal_reason": "Test removal"},
        )

        self.assertTrue(
            GroupNotification.objects.filter(
                recipient=self.member,
                notification_type=(
                    GroupNotification.NotificationType.MEMBER_REMOVED
                ),
            ).exists()
        )


class CycleNotificationServiceTests(GroupTestBase):

    def test_cycle_notifications_reach_active_approved_participants(self):
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.save(update_fields=["status"])

        CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        notifications = notify_cycle_participants(
            cycle=self.cycle,
            actor=self.owner,
            notification_type=(
                GroupNotification.NotificationType.CYCLE_CREATED
            ),
            title="Cycle created",
            message="A new cycle has been created.",
        )

        recipients = {
            notification.recipient_id
            for notification in notifications
        }

        self.assertEqual(
            recipients,
            {self.owner.id, self.member.id},
        )


class ContributionModelTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Make the member an approved group member.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        # Create the member's cycle participation.
        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )

        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )

        # The owner is the recipient of round 1.
        self.ajo_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.owner_participant,
        )

        # Create the bank details history record.
        self.payment_history = GroupPaymentDetailsHistory.objects.create(
            group=self.group,
            version=1,
            new_bank_name="Access Bank",
            new_account_name="Group Owner",
            new_account_number="0123456789",
            changed_by=self.owner,
            reason="Initial contribution account setup",
        )

    def build_submission(self, **overrides):
        data = {
            "ajo_round": self.ajo_round,
            "participant": self.member_participant,
            "payment_details_history": self.payment_history,
            "amount": Decimal("5000.00"),
            "payment_reference": "TXN-123456",
        }

        data.update(overrides)

        return ContributionSubmission(**data)

    def test_submission_starts_as_pending(self):
        submission = self.build_submission()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

        submission.full_clean()
        submission.save()

        self.assertEqual(
            ContributionSubmission.objects.count(),
            1,
        )

    def test_submission_requires_participant_from_same_cycle(self):
        another_cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=2,
            contribution_amount=self.group.contribution_amount,
            frequency=self.group.frequency,
            payout_method=self.group.payout_method,
            status=AjoCycle.Status.SETUP,
        )

        another_participant = CycleParticipant.objects.create(
            cycle=another_cycle,
            membership=self.owner_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        submission = self.build_submission(
            participant=another_participant,
        )

        with self.assertRaises(ValidationError):
            submission.full_clean()

    def test_submission_requires_payment_history_from_same_group(self):
        another_group = AjoGroup.objects.create(
            owner=self.owner,
            name="Another Ajo Group",
            contribution_amount=Decimal("10000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=3,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )

        another_history = GroupPaymentDetailsHistory.objects.create(
            group=another_group,
            version=1,
            new_bank_name="GTBank",
            new_account_name="Group Owner",
            new_account_number="9876543210",
            changed_by=self.owner,
            reason="Initial account setup",
        )

        submission = self.build_submission(
            payment_details_history=another_history,
        )

        with self.assertRaises(ValidationError):
            submission.full_clean()

    def test_verified_submission_requires_reviewer_and_review_date(self):
        submission = self.build_submission(
            status=ContributionSubmission.Status.VERIFIED,
        )

        with self.assertRaises(ValidationError):
            submission.full_clean()

    def test_rejected_submission_requires_rejection_reason(self):
        submission = self.build_submission(
            status=ContributionSubmission.Status.REJECTED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
            rejection_reason="",
        )

        with self.assertRaises(ValidationError):
            submission.full_clean()

    def test_valid_verified_submission_passes_validation(self):
        submission = self.build_submission(
            status=ContributionSubmission.Status.VERIFIED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        submission.full_clean()
        submission.save()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.VERIFIED,
        )

    def test_valid_rejected_submission_passes_validation(self):
        submission = self.build_submission(
            status=ContributionSubmission.Status.REJECTED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
            rejection_reason="Payment reference could not be confirmed.",
        )

        submission.full_clean()
        submission.save()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.REJECTED,
        )

    def test_review_event_is_linked_to_submission(self):
        submission = self.build_submission()
        submission.full_clean()
        submission.save()

        event = ContributionReviewEvent.objects.create(
            submission=submission,
            action=ContributionReviewEvent.Action.VERIFIED,
            performed_by=self.owner,
        )

        self.assertEqual(event.submission, submission)

        self.assertEqual(
            submission.review_events.count(),
            1,
        )


class ContributionServiceTests(GroupTestBase):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        # Shared workflow fixtures are created once per test class. Django
        # deep-copies these model instances for each test method, preserving
        # isolation while avoiding repeated fixture writes and service setup.
        cls.member_membership.status = GroupMembership.Status.APPROVED
        cls.member_membership.reviewed_by = cls.owner
        cls.member_membership.reviewed_at = timezone.now()
        cls.member_membership.save(
            update_fields=["status", "reviewed_by", "reviewed_at"]
        )

        cls.member_participant = CycleParticipant.objects.create(
            cycle=cls.cycle,
            membership=cls.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        cls.owner_participant = CycleParticipant.objects.get(
            cycle=cls.cycle,
            membership=cls.owner_membership,
        )

        cls.cycle.status = AjoCycle.Status.ACTIVE
        cls.cycle.save(update_fields=["status"])

        cls.ajo_round = AjoRound.objects.create(
            cycle=cls.cycle,
            round_number=1,
            participant=cls.owner_participant,
            status=AjoRound.Status.ACTIVE,
        )

        cls.payment_details = update_group_payment_details(
            group_id=cls.group.id,
            actor=cls.owner,
            bank_name="Test Bank",
            account_name=cls.owner.full_name,
            account_number="1234567890",
            reason="Initial payment account setup",
        )

    def submit(self, amount="10000.00", reference="TXN-001"):
        return submit_contribution(
            round_id=self.ajo_round.id,
            participant_id=self.member_participant.id,
            actor=self.member,
            amount=Decimal(amount),
            payment_reference=reference,
        )
    def submit(
        self,
        amount="10000.00",
        reference="TXN-001",
        evidence=None,
    ):
        return submit_contribution(
            round_id=self.ajo_round.id,
            participant_id=self.member_participant.id,
            actor=self.member,
            amount=Decimal(amount),
            payment_reference=reference,
            evidence=evidence,
        )

    def test_member_report_shows_verified_pending_and_outstanding_amounts(self):
        verified_submission = self.submit(
            amount="3000.00",
            reference="REPORT-VERIFIED-001",
        )
        verify_contribution_submission(
            submission_id=verified_submission.id,
            actor=self.owner,
        )
        self.submit(
            amount="2000.00",
            reference="REPORT-PENDING-001",
        )
        self.client.force_login(self.member)

        response = self.client.get(
            reverse("groups:group_report", args=[self.group.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["report_role"], "member")
        self.assertEqual(response.context["verified_contribution_total"], Decimal("3000.00"))
        self.assertEqual(response.context["pending_contribution_total"], Decimal("2000.00"))
        self.assertEqual(response.context["outstanding_contribution_total"], Decimal("5000.00"))

    def test_owner_report_shows_group_wide_expected_and_received_totals(self):
        verified_submission = self.submit(
            amount="3000.00",
            reference="OWNER-REPORT-VERIFIED-001",
        )
        verify_contribution_submission(
            submission_id=verified_submission.id,
            actor=self.owner,
        )
        self.submit(
            amount="2000.00",
            reference="OWNER-REPORT-PENDING-001",
        )
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("groups:group_report", args=[self.group.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["report_role"], "owner")
        self.assertEqual(response.context["expected_open_contribution_total"], Decimal("20000.00"))
        self.assertEqual(response.context["verified_contribution_total"], Decimal("3000.00"))
        self.assertEqual(response.context["pending_contribution_total"], Decimal("2000.00"))
        self.assertEqual(response.context["outstanding_contribution_total"], Decimal("15000.00"))

    def test_member_report_includes_completed_rounds_still_open_for_contributions(self):
        AjoRound.objects.create(
            cycle=self.cycle,
            round_number=2,
            participant=self.owner_participant,
            status=AjoRound.Status.COMPLETED,
            contributions_open=True,
        )
        self.client.force_login(self.member)

        response = self.client.get(
            reverse("groups:group_report", args=[self.group.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["expected_open_contribution_total"],
            Decimal("20000.00"),
        )
        self.assertEqual(
            response.context["outstanding_contribution_total"],
            Decimal("20000.00"),
        )
        self.assertEqual(len(response.context["open_round_rows"]), 2)

    def test_owner_report_query_count_does_not_grow_with_approved_members(self):
        report_url = reverse("groups:group_report", args=[self.group.id])

        with CaptureQueriesContext(connection) as baseline_queries:
            baseline_response = self.client.get(report_url)
        self.assertEqual(baseline_response.status_code, 200)

        for index in range(3):
            user = User.objects.create_user(
                email=f"report-member-{index}@example.com",
                full_name=f"Report Member {index}",
                password="StrongPassword123!",
            )
            membership = GroupMembership.objects.create(
                group=self.group,
                user=user,
                role=GroupMembership.Role.MEMBER,
                status=GroupMembership.Status.APPROVED,
                reviewed_by=self.owner,
                reviewed_at=timezone.now(),
            )
            CycleParticipant.objects.create(
                cycle=self.cycle,
                membership=membership,
                status=CycleParticipant.Status.ACTIVE,
            )

        with CaptureQueriesContext(connection) as expanded_queries:
            expanded_response = self.client.get(report_url)
        self.assertEqual(expanded_response.status_code, 200)

        self.assertLessEqual(
            len(expanded_queries),
            len(baseline_queries) + 2,
            msg=(
                "Owner report query count should remain effectively constant "
                "as approved members are added; "
                f"baseline={len(baseline_queries)}, "
                f"expanded={len(expanded_queries)}."
            ),
        )

    def test_unrelated_user_cannot_open_group_report(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse("groups:group_report", args=[self.group.id])
        )

        self.assertEqual(response.status_code, 404)
    def test_valid_pdf_evidence_passes_form_validation(self):
        evidence = SimpleUploadedFile(
            "receipt.pdf",
            b"%PDF-1.4\nTest receipt content\n%%EOF",
            content_type="application/pdf",
        )

        form = ContributionSubmissionForm(
            data={
                "amount": "5000.00",
                "payment_reference": "PDF-TXN-001",
            },
            files={"evidence": evidence},
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_fake_pdf_is_rejected(self):
        evidence = SimpleUploadedFile(
            "receipt.pdf",
            b"<html>This is not a PDF</html>",
            content_type="application/pdf",        )

        form = ContributionSubmissionForm(
            data={
                "amount": "5000.00",
                "payment_reference": "FAKE-PDF-001",
            },
            files={"evidence": evidence},
        )

        self.assertFalse(form.is_valid())
        self.assertIn("evidence", form.errors)

    def test_oversized_evidence_is_rejected(self):
        evidence = SimpleUploadedFile(
            "receipt.pdf",
            b"%PDF-" + (b"x" * (5 * 1024 * 1024)),
            content_type="application/pdf",
        )

        form = ContributionSubmissionForm(
            data={
                "amount": "5000.00",
                "payment_reference": "LARGE-PDF-001",
            },
            files={"evidence": evidence},
        )

        self.assertFalse(form.is_valid())
        self.assertIn("evidence", form.errors)

    def test_service_rejects_invalid_evidence_without_form(self):
        evidence = SimpleUploadedFile(
            "fake.pdf",
            b"This is not a PDF",
            content_type="application/pdf",
        )

        with self.assertRaises(ValidationError):
            self.submit(
                amount="5000.00",
                reference="SERVICE-INVALID-001",
                evidence=evidence,
            )

    def test_submitter_can_download_own_evidence(self):
        submission = self.submit(
            amount="5000.00",
            reference="DOWNLOAD-MEMBER-001",
            evidence=SimpleUploadedFile(
                "receipt.pdf",
                b"%PDF-1.4\nPrivate receipt\n%%EOF",
                content_type="application/pdf",
            ),
        )

        self.client.force_login(self.member)

        response = self.client.get(
            reverse(
                "groups:download_contribution_evidence",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            b"".join(response.streaming_content),
            b"%PDF-1.4\nPrivate receipt\n%%EOF",
        )
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )

    def test_group_owner_can_download_member_evidence(self):
        submission = self.submit(
            amount="5000.00",
            reference="DOWNLOAD-OWNER-001",
            evidence=SimpleUploadedFile(
                "receipt.pdf",
                b"%PDF-1.4\nPrivate receipt\n%%EOF",
                content_type="application/pdf",
            ),
        )

        response = self.client.get(
            reverse(
                "groups:download_contribution_evidence",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_unrelated_user_cannot_download_evidence(self):
        submission = self.submit(
            amount="5000.00",
            reference="DOWNLOAD-OTHER-001",
            evidence=SimpleUploadedFile(
                "receipt.pdf",
                b"%PDF-1.4\nPrivate receipt\n%%EOF",
                content_type="application/pdf",
            ),
        )

        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse(
                "groups:download_contribution_evidence",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_evidence_does_not_expose_a_public_url(self):
        submission = self.submit(
            amount="5000.00",
            reference="PRIVATE-URL-001",
            evidence=SimpleUploadedFile(
                "receipt.pdf",
                b"%PDF-1.4\nPrivate receipt\n%%EOF",
                content_type="application/pdf",
            ),
        )

        with self.assertRaises(ValueError):
            submission.evidence.url

    def test_member_can_submit_contribution(self):
        submission = self.submit()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )
        self.assertEqual(submission.amount, Decimal("10000.00"))
        self.assertEqual(
            submission.payment_details_history.version,
            self.payment_details.version,
        )

    def test_partial_contributions_are_allowed(self):
        first = self.submit("4000.00", "TXN-001")
        second = self.submit("6000.00", "TXN-002")

        self.assertEqual(first.amount, Decimal("4000.00"))
        self.assertEqual(second.amount, Decimal("6000.00"))

    def test_pending_and_verified_submissions_cannot_exceed_obligation(self):
        self.submit("7000.00", "TXN-001")

        with self.assertRaises(ValidationError):
            self.submit("4000.00", "TXN-002")

    def test_duplicate_transaction_reference_is_rejected(self):
        self.submit("5000.00", "TXN-001")

        with self.assertRaises(ValidationError):
            self.submit("5000.00", "txn-001")

    def test_member_cannot_submit_for_another_participant(self):
        with self.assertRaises(ValidationError):
            submit_contribution(
                round_id=self.ajo_round.id,
                participant_id=self.owner_participant.id,
                actor=self.member,
                amount=Decimal("5000.00"),
                payment_reference="TXN-OTHER",
            )

    def test_owner_can_verify_pending_contribution(self):
        submission = self.submit()

        reviewed = verify_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
        )

        submission.refresh_from_db()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.VERIFIED,
        )
        self.assertEqual(submission.reviewed_by, self.owner)
        self.assertIsNotNone(submission.reviewed_at)

        self.assertTrue(
            ContributionReviewEvent.objects.filter(
                submission=submission,
                action=ContributionReviewEvent.Action.VERIFIED,
                performed_by=self.owner,
            ).exists()
        )

        self.assertTrue(
            GroupNotification.objects.filter(
                recipient=self.member,
                notification_type=(
                    GroupNotification.NotificationType.CONTRIBUTION_VERIFIED
                ),
            ).exists()
        )

    def test_non_owner_cannot_verify_contribution(self):
        submission = self.submit()

        with self.assertRaises(ValidationError):
            verify_contribution_submission(
                submission_id=submission.id,
                actor=self.member,
            )

        submission.refresh_from_db()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_owner_can_reject_pending_contribution(self):
        submission = self.submit()

        reject_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
            reason="The payment reference could not be confirmed.",
        )

        submission.refresh_from_db()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.REJECTED,
        )
        self.assertEqual(
            submission.rejection_reason,
            "The payment reference could not be confirmed.",
        )

        self.assertTrue(
            ContributionReviewEvent.objects.filter(
                submission=submission,
                action=ContributionReviewEvent.Action.REJECTED,
                performed_by=self.owner,
            ).exists()
        )

        self.assertTrue(
            GroupNotification.objects.filter(
                recipient=self.member,
                notification_type=(
                    GroupNotification.NotificationType.CONTRIBUTION_REJECTED
                ),
            ).exists()
        )

    def test_rejected_submission_does_not_count_against_obligation(self):
        submission = self.submit("10000.00")

        reject_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
            reason="Payment could not be confirmed.",
        )

        replacement = self.submit(
            "10000.00",
            "TXN-REPLACEMENT",
        )

        self.assertEqual(
            replacement.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_already_reviewed_submission_cannot_be_verified_again(self):
        submission = self.submit()

        verify_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
        )

        with self.assertRaises(ValidationError):
            verify_contribution_submission(
                submission_id=submission.id,
                actor=self.owner,
            )

    def test_member_can_open_contribution_submission_page(self):
        self.client.force_login(self.member)

        response = self.client.get(
            reverse(
                "groups:contribution_submit",
                args=[self.group.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["participant"],
            self.member_participant,
        )

    def test_member_can_submit_contribution_through_view(self):
        self.client.force_login(self.member)

        response = self.client.post(
            reverse(
                "groups:contribution_submit",
                args=[self.group.id],
            ),
            {
                "amount": "5000.00",
                "payment_reference": "HTTP-TXN-001",
            },
        )

        self.assertEqual(response.status_code, 302)

        submission = ContributionSubmission.objects.get(
            payment_reference="HTTP-TXN-001"
        )

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )
        self.assertEqual(submission.amount, Decimal("5000.00"))

        self.assertTrue(
            GroupNotification.objects.filter(
                recipient=self.owner,
                notification_type=(
                    GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED
                ),
            ).exists()
        )

    def test_owner_can_access_contribution_management(self):
        self.submit()

        response = self.client.get(
            reverse(
                "groups:contribution_management",
                args=[self.group.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["pending_count"], 1)
        self.assertEqual(
            response.context["pending_total"],
            Decimal("10000.00"),
        )

    def test_non_owner_cannot_access_contribution_management(self):
        self.client.force_login(self.member)

        response = self.client.get(
            reverse(
                "groups:contribution_management",
                args=[self.group.id],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_owner_can_verify_contribution_through_view(self):
        submission = self.submit()

        response = self.client.post(
            reverse(
                "groups:verify_contribution",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 302)

        submission.refresh_from_db()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.VERIFIED,
        )

    def test_owner_can_reject_contribution_through_view(self):
        submission = self.submit()

        response = self.client.post(
            reverse(
                "groups:reject_contribution",
                args=[self.group.id, submission.id],
            ),
            {
                "reason": "The payment reference could not be confirmed.",
            },
        )

        self.assertEqual(response.status_code, 302)

        submission.refresh_from_db()

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.REJECTED,
        )
        self.assertEqual(
            submission.rejection_reason,
            "The payment reference could not be confirmed.",
        )
    def test_non_owner_cannot_verify_contribution_through_view(self):
        submission = self.submit()
        self.client.force_login(self.member)

        response = self.client.post(
            reverse(
                "groups:verify_contribution",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 404)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_non_owner_cannot_reject_contribution_through_view(self):
        submission = self.submit()
        self.client.force_login(self.member)

        response = self.client.post(
            reverse(
                "groups:reject_contribution",
                args=[self.group.id, submission.id],
            ),
            {"reason": "Test rejection"},
        )

        self.assertEqual(response.status_code, 404)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_verify_endpoint_rejects_get_request(self):
        submission = self.submit()

        response = self.client.get(
            reverse(
                "groups:verify_contribution",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 405)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_reject_endpoint_rejects_get_request(self):
        submission = self.submit()

        response = self.client.get(
            reverse(
                "groups:reject_contribution",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 405)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_invalid_rejection_does_not_change_submission_status(self):
        submission = self.submit()

        response = self.client.post(
            reverse(
                "groups:reject_contribution",
                args=[self.group.id, submission.id],            ),
            {"reason": ""},
        )

        self.assertEqual(response.status_code, 302)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_already_verified_contribution_cannot_be_verified_again(self):
        submission = self.submit()

        first_response = self.client.post(
            reverse(
                "groups:verify_contribution",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(first_response.status_code, 302)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.VERIFIED,
        )

        second_response = self.client.post(
            reverse(
                "groups:verify_contribution",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(second_response.status_code, 302)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.VERIFIED,
        )

    def create_foreign_group_submission(self):
        foreign_group = AjoGroup.objects.create(
            owner=self.other_user,
            name="Other Ajo Group",
            contribution_amount=Decimal("10000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=3,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )

        foreign_owner_membership = GroupMembership.objects.create(
            group=foreign_group,
            user=self.other_user,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.other_user,
            reviewed_at=timezone.now(),
        )

        foreign_member_membership = GroupMembership.objects.create(
            group=foreign_group,
            user=self.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.other_user,
            reviewed_at=timezone.now(),
        )

        foreign_cycle = AjoCycle.objects.create(
            group=foreign_group,
            cycle_number=1,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=foreign_group.contribution_amount,
            frequency=foreign_group.frequency,
            payout_method=foreign_group.payout_method,
            start_date=foreign_group.start_date,
            status=AjoCycle.Status.ACTIVE,
        )

        foreign_owner_participant = CycleParticipant.objects.create(
            cycle=foreign_cycle,
            membership=foreign_owner_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        foreign_member_participant = CycleParticipant.objects.create(
            cycle=foreign_cycle,
            membership=foreign_member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        foreign_round = AjoRound.objects.create(
            cycle=foreign_cycle,
            round_number=1,
            participant=foreign_owner_participant,
            status=AjoRound.Status.ACTIVE,
        )

        update_group_payment_details(
            group_id=foreign_group.id,
            actor=self.other_user,
            bank_name="Foreign Test Bank",
            account_name=self.other_user.full_name,
            account_number="9876543210",
            reason="Initial payment account setup",
        )

        submission = submit_contribution(
            round_id=foreign_round.id,
            participant_id=foreign_member_participant.id,
            actor=self.member,
            amount=Decimal("5000.00"),
            payment_reference="FOREIGN-TXN-001",
        )

        return foreign_group, submission

    def test_owner_cannot_verify_another_groups_contribution(self):
        foreign_group, submission = self.create_foreign_group_submission()

        response = self.client.post(
            reverse(
                "groups:verify_contribution",
                args=[self.group.id, submission.id],
            )
        )

        self.assertEqual(response.status_code, 404)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_owner_cannot_reject_another_groups_contribution(self):
        foreign_group, submission = self.create_foreign_group_submission()

        response = self.client.post(
            reverse(
                "groups:reject_contribution",
                args=[self.group.id, submission.id],
            ),
            {"reason": "Test rejection"},
        )

        self.assertEqual(response.status_code, 404)

        submission.refresh_from_db()
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_contribution_management_does_not_show_another_groups_submissions(self):
        own_submission = self.submit()
        foreign_group, foreign_submission = (
            self.create_foreign_group_submission()
        )

        response = self.client.get(
            reverse(
                "groups:contribution_management",
                args=[self.group.id],
            )
        )

        self.assertEqual(response.status_code, 200)

        displayed_ids = {
            submission.id
            for submission in response.context["submissions"]
        }

        self.assertIn(own_submission.id, displayed_ids)
        self.assertNotIn(foreign_submission.id, displayed_ids)

class PayoutFundingServiceTests(ContributionServiceTests):

    def test_funding_summary_counts_only_verified_contributions(self):
        submission = self.submit("5000.00")

        verify_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
        )

        summary = get_round_funding_summary(
            round_id=self.ajo_round.id,
        )

        self.assertEqual(
            summary["expected_amount"],
            Decimal("20000.00"),
        )
        self.assertEqual(
            summary["verified_amount"],
            Decimal("5000.00"),
        )
        self.assertEqual(
            summary["outstanding_amount"],
            Decimal("15000.00"),
        )
        self.assertFalse(summary["is_fully_funded"])

    def test_pending_contributions_do_not_make_round_fully_funded(self):
        self.submit("10000.00")

        summary = get_round_funding_summary(
            round_id=self.ajo_round.id,
        )

        self.assertEqual(
            summary["pending_amount"],
            Decimal("10000.00"),
        )
        self.assertEqual(
            summary["verified_amount"],
            Decimal("0.00"),
        )
        self.assertFalse(summary["is_fully_funded"])

    def test_owner_cannot_record_payout_before_full_funding(self):
        with self.assertRaises(ValidationError):
            record_payout(
                round_id=self.ajo_round.id,
                actor=self.owner,
                amount=Decimal("20000.00"),
                transfer_reference="PAYOUT-001",
                payout_date=timezone.localdate(),
            )

        self.assertFalse(
            Payout.objects.filter(
                ajo_round=self.ajo_round,
            ).exists()
        )

    def test_member_cycle_overview_does_not_expose_unjoined_latest_cycle(self):
        other_membership = GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        other_cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=2,
            contribution_amount=Decimal("10000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoCycle.Status.ACTIVE,
        )
        CycleParticipant.objects.create(
            cycle=other_cycle,
            membership=other_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=1,
        )
        self.client.force_login(self.member)

        response = self.client.get(
            reverse("groups:cycle_overview", args=[self.group.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["latest_cycle"].id, self.cycle.id)
        visible_cycle_ids = {cycle.id for cycle in response.context["cycles"]}
        self.assertNotIn(other_cycle.id, visible_cycle_ids)

    def test_member_cycle_overview_hides_cycles_after_withdrawal(self):
        participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.member_membership,
        )
        participant.status = CycleParticipant.Status.WITHDRAWN
        participant.save(update_fields=["status"])

        self.client.force_login(self.member)
        response = self.client.get(
            reverse("groups:cycle_overview", args=[self.group.id])
        )

        self.assertEqual(response.status_code, 200)
        visible_cycle_ids = {cycle.id for cycle in response.context["cycles"]}
        self.assertNotIn(self.cycle.id, visible_cycle_ids)

    def test_member_payout_tab_does_not_expose_unrelated_cycles(self):
        other_membership = GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        other_cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=2,
            contribution_amount=Decimal("10000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoCycle.Status.ACTIVE,
        )
        other_participant = CycleParticipant.objects.create(
            cycle=other_cycle,
            membership=other_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=1,
        )
        other_round = AjoRound.objects.create(
            cycle=other_cycle,
            round_number=1,
            participant=other_participant,
            status=AjoRound.Status.ACTIVE,
        )
        self.client.force_login(self.member)

        response = self.client.get(
            reverse("groups:group_workspace", args=[self.group.id]),
            {"tab": "payouts"},
        )

        self.assertEqual(response.status_code, 200)
        visible_round_ids = {
            item["round"].id
            for item in response.context["payout_summaries"]
        }
        self.assertIn(self.ajo_round.id, visible_round_ids)
        self.assertNotIn(other_round.id, visible_round_ids)

    def test_payout_workspace_query_count_does_not_grow_with_rounds(self):
        self.client.force_login(self.owner)

        with CaptureQueriesContext(connection) as baseline_context:
            baseline_response = self.client.get(
                reverse("groups:group_workspace", args=[self.group.id]),
                {"tab": "payouts"},
            )

        self.assertEqual(baseline_response.status_code, 200)
        baseline_count = len(baseline_context)

        for round_number in range(2, 6):
            AjoRound.objects.create(
                cycle=self.cycle,
                round_number=round_number,
                participant=(
                    self.member_participant
                    if round_number % 2 == 0
                    else self.owner_participant
                ),
                status=AjoRound.Status.UPCOMING,
            )

        with CaptureQueriesContext(connection) as expanded_context:
            expanded_response = self.client.get(
                reverse("groups:group_workspace", args=[self.group.id]),
                {"tab": "payouts"},
            )

        self.assertEqual(expanded_response.status_code, 200)
        expanded_count = len(expanded_context)
        self.assertEqual(
            expanded_count,
            baseline_count,
            (
                "Payout workspace queries should remain constant as rounds "
                f"increase from one to five (baseline={baseline_count}, "
                f"expanded={expanded_count})."
            ),
        )

        summaries = expanded_response.context["payout_summaries"]
        self.assertEqual(len(summaries), 5)
        for item in summaries:
            self.assertEqual(item["funding"]["participant_count"], 2)
            self.assertEqual(
                item["funding"]["expected_amount"],
                Decimal("20000.00"),
            )
            self.assertEqual(
                item["funding"]["verified_amount"],
                Decimal("0.00"),
            )
            self.assertEqual(
                item["funding"]["pending_amount"],
                Decimal("0.00"),
            )
            self.assertEqual(
                item["funding"]["outstanding_amount"],
                Decimal("20000.00"),
            )
            self.assertFalse(item["funding"]["is_fully_funded"])

    def test_owner_can_record_full_payout_after_all_contributions_are_verified(self):
        owner_submission = submit_contribution(
            round_id=self.ajo_round.id,
            participant_id=self.owner_participant.id,
            actor=self.owner,
            amount=Decimal("10000.00"),
            payment_reference="OWNER-CONTRIB-001",
        )

        member_submission = self.submit(
            "10000.00",
            "MEMBER-CONTRIB-001",
        )

        verify_contribution_submission(
            submission_id=owner_submission.id,
            actor=self.owner,
        )

        verify_contribution_submission(
            submission_id=member_submission.id,
            actor=self.owner,
        )

        payout = record_payout(
            round_id=self.ajo_round.id,
            actor=self.owner,
            amount=Decimal("20000.00"),
            transfer_reference="PAYOUT-001",
            payout_date=timezone.localdate(),
        )

        self.assertEqual(
            payout.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )
        self.assertEqual(
            payout.amount,
            Decimal("20000.00"),
        )

    def test_non_owner_cannot_record_payout(self):
        with self.assertRaises(ValidationError):
            record_payout(
                round_id=self.ajo_round.id,
                actor=self.member,
                amount=Decimal("20000.00"),
                transfer_reference="PAYOUT-002",
                payout_date=timezone.localdate(),
            )

    def test_payout_amount_must_equal_full_expected_pool(self):
        owner_submission = submit_contribution(
            round_id=self.ajo_round.id,
            participant_id=self.owner_participant.id,
            actor=self.owner,
            amount=Decimal("10000.00"),
            payment_reference="OWNER-CONTRIB-002",
        )

        member_submission = self.submit(
            "10000.00",
            "MEMBER-CONTRIB-002",
        )

        verify_contribution_submission(
            submission_id=owner_submission.id,
            actor=self.owner,
        )

        verify_contribution_submission(
            submission_id=member_submission.id,
            actor=self.owner,
        )

        with self.assertRaises(ValidationError):
            record_payout(
                round_id=self.ajo_round.id,
                actor=self.owner,
                amount=Decimal("15000.00"),
                transfer_reference="PAYOUT-003",
                payout_date=timezone.localdate(),
            )
    def create_fully_funded_payout(self, reference="PAYOUT-ATTEMPT-001"):
        """Create a fully funded payout with the member as recipient."""

        self.ajo_round.participant = self.member_participant
        self.ajo_round.save(update_fields=["participant"])

        owner_submission = submit_contribution(
            round_id=self.ajo_round.id,
            participant_id=self.owner_participant.id,
            actor=self.owner,
            amount=Decimal("10000.00"),
            payment_reference=f"{reference}-OWNER",
        )

        member_submission = self.submit(
            "10000.00",
            f"{reference}-MEMBER",
        )
        verify_contribution_submission(
            submission_id=owner_submission.id,
            actor=self.owner,
        )

        verify_contribution_submission(
            submission_id=member_submission.id,
            actor=self.owner,
        )

        return record_payout(
            round_id=self.ajo_round.id,
            actor=self.owner,
            amount=Decimal("20000.00"),
            transfer_reference=reference,
            payout_date=timezone.localdate(),
        )

    def test_payout_transfer_reference_cannot_be_reused_after_dispute(self):
        first_payout = self.create_fully_funded_payout()

        dispute_payout(
            payout_id=first_payout.id,
            actor=self.member,
            reason="The transfer has not reflected in my account.",
        )
        resolve_payout_dispute(
            payout_id=first_payout.id,
            actor=self.owner,
            outcome=Payout.Status.FAILED,
            resolution_note="The bank confirmed that the transfer failed.",
        )

        with self.assertRaises(ValidationError):
            record_payout(
                round_id=self.ajo_round.id,
                actor=self.owner,
                amount=Decimal("20000.00"),
                transfer_reference=first_payout.transfer_reference,
                payout_date=timezone.localdate(),
            )

    def test_disputed_payout_must_be_resolved_before_replacement(self):
        first_payout = self.create_fully_funded_payout()
        dispute_payout(
            payout_id=first_payout.id,
            actor=self.member,
            reason="The transfer has not reflected in my account.",
        )

        with self.assertRaises(ValidationError):
            record_payout(
                round_id=self.ajo_round.id,
                actor=self.owner,
                amount=Decimal("20000.00"),
                transfer_reference="PAYOUT-REPLACEMENT-BEFORE-RESOLUTION",
                payout_date=timezone.localdate(),
            )

    def test_only_owner_can_resolve_payout_dispute(self):
        payout = self.create_fully_funded_payout()
        dispute_payout(
            payout_id=payout.id,
            actor=self.member,
            reason="The transfer has not reflected in my account.",
        )

        with self.assertRaises(ValidationError):
            resolve_payout_dispute(
                payout_id=payout.id,
                actor=self.member,
                outcome=Payout.Status.FAILED,
                resolution_note="This should not be permitted.",
            )

    def test_owner_can_mark_disputed_transfer_as_failed(self):
        payout = self.create_fully_funded_payout()
        dispute_payout(
            payout_id=payout.id,
            actor=self.member,
            reason="The transfer has not reflected in my account.",
        )

        resolved = resolve_payout_dispute(
            payout_id=payout.id,
            actor=self.owner,
            outcome=Payout.Status.FAILED,
            resolution_note="The bank confirmed that the transfer failed.",
        )

        self.assertEqual(resolved.status, Payout.Status.FAILED)
        self.assertIsNotNone(resolved.resolved_at)
        self.assertTrue(
            PayoutReviewEvent.objects.filter(
                payout=payout,
                action=PayoutReviewEvent.Action.FAILED,
            ).exists()
        )

    def test_owner_can_record_replacement_after_payout_is_disputed(self):
        first_payout = self.create_fully_funded_payout()

        dispute_payout(
            payout_id=first_payout.id,
            actor=self.member,
            reason="The transfer has not reflected in my account.",
        )
        resolve_payout_dispute(
            payout_id=first_payout.id,
            actor=self.owner,
            outcome=Payout.Status.FAILED,
            resolution_note="The bank confirmed that the transfer failed.",
        )

        replacement = record_payout(
            round_id=self.ajo_round.id,
            actor=self.owner,
            amount=Decimal("20000.00"),
            transfer_reference="PAYOUT-ATTEMPT-002",
            payout_date=timezone.localdate(),
        )

        self.assertNotEqual(first_payout.id, replacement.id)
        self.assertEqual(
            replacement.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

        first_payout.refresh_from_db()

        self.assertEqual(
            first_payout.status,
            Payout.Status.FAILED,
        )
        self.assertEqual(
            first_payout.resolution_note,
            "The bank confirmed that the transfer failed.",
        )

        self.assertEqual(
            Payout.objects.filter(
                ajo_round=self.ajo_round,
            ).count(),
            2,
        )

    def test_replacement_preserves_previous_payout_and_dispute_history(self):
        first_payout = self.create_fully_funded_payout()

        dispute_reason = (
            "The transfer has not reflected in my account."
        )

        dispute_payout(
            payout_id=first_payout.id,
            actor=self.member,
            reason=dispute_reason,
        )
        resolve_payout_dispute(
            payout_id=first_payout.id,
            actor=self.owner,
            outcome=Payout.Status.REVERSED,
            resolution_note="The bank reversed the original transfer.",
        )

        original_reference = first_payout.transfer_reference

        replacement = record_payout(
            round_id=self.ajo_round.id,
            actor=self.owner,
            amount=Decimal("20000.00"),
            transfer_reference="PAYOUT-ATTEMPT-002",
            payout_date=timezone.localdate(),
        )

        first_payout.refresh_from_db()

        self.assertTrue(
            Payout.objects.filter(pk=first_payout.id).exists()
        )

        self.assertEqual(
            first_payout.transfer_reference,
            original_reference,
        )

        self.assertEqual(
            first_payout.status,
            Payout.Status.REVERSED,
        )

        self.assertTrue(
            PayoutReviewEvent.objects.filter(
                payout=first_payout,
                action=PayoutReviewEvent.Action.DISPUTED,
                performed_by=self.member,
                reason=dispute_reason,
            ).exists()
        )
        self.assertTrue(
            PayoutReviewEvent.objects.filter(
                payout=first_payout,
                action=PayoutReviewEvent.Action.REVERSED,
                performed_by=self.owner,
            ).exists()
        )

        self.assertTrue(
            Payout.objects.filter(pk=replacement.id).exists()
        )

        self.assertEqual(
            Payout.objects.filter(
                ajo_round=self.ajo_round,
            ).count(),
            2,
        )

    def test_owner_cannot_record_replacement_while_previous_payout_awaits_confirmation(self):
        self.create_fully_funded_payout()

        with self.assertRaises(ValidationError):
            record_payout(
                round_id=self.ajo_round.id,
                actor=self.owner,
                amount=Decimal("20000.00"),
                transfer_reference="PAYOUT-ATTEMPT-002",
                payout_date=timezone.localdate(),
            )

        self.assertEqual(
            Payout.objects.filter(
                ajo_round=self.ajo_round,
            ).count(),
            1,
        )

    def test_owner_cannot_record_replacement_after_payout_is_confirmed(self):
        first_payout = self.create_fully_funded_payout()

        confirm_payout(
            payout_id=first_payout.id,
            actor=self.member,
        )

        with self.assertRaises(ValidationError):
            record_payout(
                round_id=self.ajo_round.id,
                actor=self.owner,
                amount=Decimal("20000.00"),
                transfer_reference="PAYOUT-ATTEMPT-002",
                payout_date=timezone.localdate(),
            )

        first_payout.refresh_from_db()

        self.assertEqual(
            first_payout.status,
            Payout.Status.CONFIRMED,
        )

        self.assertEqual(
            Payout.objects.filter(
                ajo_round=self.ajo_round,
            ).count(),
            1,
        )

class PayoutReviewServiceTests(ContributionServiceTests):

    def create_payout(self):
        # Make the member the designated recipient for these tests.
        self.ajo_round.participant = self.member_participant
        self.ajo_round.save(update_fields=["participant"])

        return Payout.objects.create(
            ajo_round=self.ajo_round,
            amount=Decimal("20000.00"),
            transfer_reference="TRANSFER-TEST-001",
            payout_date=timezone.localdate(),
            recorded_by=self.owner,
        )

    def create_owner_recipient_payout(self):
        """Create a payout where the group owner is the recipient."""
        self.ajo_round.participant = self.owner_participant
        self.ajo_round.save(update_fields=["participant"])

        return Payout.objects.create(
            ajo_round=self.ajo_round,
            amount=Decimal("20000.00"),
            transfer_reference="OWNER-TRANSFER-001",
            payout_date=timezone.localdate(),
            recorded_by=self.owner,
        )

    def test_owner_can_confirm_payout_when_owner_is_recipient(self):
        payout = self.create_owner_recipient_payout()

        confirm_payout(
            payout_id=payout.id,
            actor=self.owner,
        )

        payout.refresh_from_db()

        self.assertEqual(payout.status, Payout.Status.CONFIRMED)
        self.assertIsNotNone(payout.confirmed_at)

        self.assertTrue(
            PayoutReviewEvent.objects.filter(
                payout=payout,
                action=PayoutReviewEvent.Action.CONFIRMED,
                performed_by=self.owner,
            ).exists()
        )

    def test_owner_can_dispute_payout_when_owner_is_recipient(self):
        payout = self.create_owner_recipient_payout()
        reason = "The transfer has not reflected in my account."

        dispute_payout(
            payout_id=payout.id,
            actor=self.owner,
            reason=reason,
        )

        payout.refresh_from_db()

        self.assertEqual(payout.status, Payout.Status.DISPUTED)
        self.assertEqual(payout.dispute_reason, reason)
        self.assertIsNotNone(payout.disputed_at)

        self.assertTrue(
            PayoutReviewEvent.objects.filter(
                payout=payout,
                action=PayoutReviewEvent.Action.DISPUTED,
                performed_by=self.owner,
                reason=reason,
            ).exists()
        )

    def test_recipient_can_confirm_payout(self):
        payout = self.create_payout()

        result = confirm_payout(
            payout_id=payout.id,
            actor=self.member,
        )

        payout.refresh_from_db()

        self.assertEqual(result, payout)
        self.assertEqual(payout.status, Payout.Status.CONFIRMED)
        self.assertIsNotNone(payout.confirmed_at)

        self.assertTrue(
            PayoutReviewEvent.objects.filter(
                payout=payout,
                action=PayoutReviewEvent.Action.CONFIRMED,
                performed_by=self.member,
            ).exists()
        )

        self.assertTrue(
            GroupNotification.objects.filter(
                group=self.group,
                recipient=self.owner,
                notification_type="payout_confirmed",
            ).exists()
        )

    def test_non_recipient_cannot_confirm_payout(self):
        payout = self.create_payout()

        with self.assertRaises(ValidationError):
            confirm_payout(
                payout_id=payout.id,
                actor=self.other_user,
            )

        payout.refresh_from_db()

        self.assertEqual(
            payout.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

        self.assertFalse(
            PayoutReviewEvent.objects.filter(payout=payout).exists()
        )

    def test_recipient_cannot_confirm_payout_twice(self):
        payout = self.create_payout()

        confirm_payout(
            payout_id=payout.id,
            actor=self.member,
        )

        with self.assertRaises(ValidationError):
            confirm_payout(
                payout_id=payout.id,
                actor=self.member,
            )

        self.assertEqual(
            PayoutReviewEvent.objects.filter(payout=payout).count(),
            1,
        )

    def test_recipient_can_dispute_payout(self):
        payout = self.create_payout()
        reason = "The amount received is incorrect."

        result = dispute_payout(
            payout_id=payout.id,
            actor=self.member,
            reason=reason,
        )

        payout.refresh_from_db()

        self.assertEqual(result, payout)
        self.assertEqual(payout.status, Payout.Status.DISPUTED)
        self.assertEqual(payout.dispute_reason, reason)
        self.assertIsNotNone(payout.disputed_at)

        self.assertTrue(
            PayoutReviewEvent.objects.filter(
                payout=payout,
                action=PayoutReviewEvent.Action.DISPUTED,
                performed_by=self.member,
                reason=reason,
            ).exists()
        )

        self.assertTrue(
            GroupNotification.objects.filter(
                group=self.group,
                recipient=self.owner,
                notification_type="payout_disputed",
            ).exists()
        )

    def test_non_recipient_cannot_dispute_payout(self):
        payout = self.create_payout()

        with self.assertRaises(ValidationError):
            dispute_payout(
                payout_id=payout.id,
                actor=self.other_user,
                reason="I did not receive it.",
            )

        payout.refresh_from_db()

        self.assertEqual(
            payout.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

    def test_dispute_requires_a_reason(self):
        payout = self.create_payout()

        with self.assertRaises(ValidationError):
            dispute_payout(
                payout_id=payout.id,
                actor=self.member,
                reason="No",
            )

        payout.refresh_from_db()

        self.assertEqual(
            payout.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

    def test_confirmed_payout_cannot_be_disputed(self):
        payout = self.create_payout()

        confirm_payout(
            payout_id=payout.id,
            actor=self.member,
        )

        with self.assertRaises(ValidationError):
            dispute_payout(
                payout_id=payout.id,
                actor=self.member,
                reason="I want to dispute this.",
            )

        self.assertEqual(
            PayoutReviewEvent.objects.filter(payout=payout).count(),
            1,
        )
    def test_disputed_payout_cannot_be_confirmed(self):
        payout = self.create_payout()

        dispute_payout(
            payout_id=payout.id,
            actor=self.member,
            reason="The amount received is incorrect.",
        )

        with self.assertRaises(ValidationError):
            confirm_payout(
                payout_id=payout.id,
                actor=self.member,
            )

        self.assertEqual(
            PayoutReviewEvent.objects.filter(payout=payout).count(),
            1,
        )

class GroupCreationParticipationTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            email="creator@example.com",
            full_name="Group Creator",
            password="StrongPassword123!",
        )
        AjoOwnerAccessRequest.objects.create(
            user=self.owner,
            full_name=self.owner.full_name,
            email=self.owner.email,
            phone_number="08012345678",
            reason="Approved owner access for group creation tests.",
            status=AjoOwnerAccessRequest.Status.APPROVED,
        )
        self.client.force_login(self.owner)

        self.payload = {
            "name": "Family Ajo",
            "description": "Monthly family savings",
            "contribution_amount": "50000.00",
            "frequency": AjoGroup.Frequency.MONTHLY,
            "max_members": 10,
            "start_date": "",
            "payout_method": AjoGroup.PayoutMethod.MANUAL,
            "onboarding_type": AjoCycle.OnboardingType.NEW,
        }

    def test_owner_is_not_participant_by_default(self):
        response = self.client.post(
            reverse("groups:create_group"),
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        group = AjoGroup.objects.get(owner=self.owner)
        cycle = group.cycles.get(cycle_number=1)

        owner_membership = group.memberships.get(user=self.owner)

        self.assertEqual(
            owner_membership.status,
            GroupMembership.Status.APPROVED,
        )

        self.assertFalse(
            CycleParticipant.objects.filter(
                cycle=cycle,
                membership=owner_membership,
            ).exists()
        )

    def test_owner_can_opt_into_initial_cycle(self):
        payload = {
            **self.payload,
            "owner_participates": "on",
        }

        response = self.client.post(
            reverse("groups:create_group"),
            payload,
        )

        self.assertEqual(response.status_code, 302)

        group = AjoGroup.objects.get(owner=self.owner)
        cycle = group.cycles.get(cycle_number=1)
        owner_membership = group.memberships.get(user=self.owner)

        self.assertTrue(
            CycleParticipant.objects.filter(
                cycle=cycle,
                membership=owner_membership,
                status=CycleParticipant.Status.ACTIVE,
            ).exists()
        )
        self.assertTrue(group.owner_participates_by_default)
class OwnerParticipationSettingsTests(GroupTestBase):

    def test_owner_can_opt_out_before_cycle_starts(self):
        response = self.client.post(
            reverse("groups:group_workspace", args=[self.group.id]),
            {
                "workspace_action": "update_owner_participation",
            },
        )

        self.assertEqual(response.status_code, 302)

        self.group.refresh_from_db()
        participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )

        self.assertFalse(self.group.owner_participates_by_default)
        self.assertEqual(
            participant.status,
            CycleParticipant.Status.WITHDRAWN,
        )

    def test_owner_can_opt_back_in_before_cycle_starts(self):
        CycleParticipant.objects.filter(
            cycle=self.cycle,
            membership=self.owner_membership,
        ).update(status=CycleParticipant.Status.WITHDRAWN)

        response = self.client.post(
            reverse("groups:group_workspace", args=[self.group.id]),
            {
                "workspace_action": "update_owner_participation",
                "owner_participates": "on",
            },
        )

        self.assertEqual(response.status_code, 302)

        self.group.refresh_from_db()
        participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )

        self.assertTrue(self.group.owner_participates_by_default)
        self.assertEqual(
            participant.status,
            CycleParticipant.Status.ACTIVE,
        )

    def test_active_cycle_participation_is_not_changed(self):
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save(update_fields=["status"])

        response = self.client.post(
            reverse("groups:group_workspace", args=[self.group.id]),
            {
                "workspace_action": "update_owner_participation",
            },
        )

        self.assertEqual(response.status_code, 302)

        self.group.refresh_from_db()

        participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )

        self.assertFalse(self.group.owner_participates_by_default)
        self.assertEqual(
            participant.status,
            CycleParticipant.Status.ACTIVE,
        )

def test_owner_participation_checkbox_is_checked_by_default(self):
    response = self.client.get(reverse("groups:create_group"))

    self.assertEqual(response.status_code, 200)

    form = response.context["form"]

    self.assertTrue(
        form.fields["owner_participates"].initial
    )

class RoundAdvancementServiceTests(ContributionServiceTests):

    def create_next_round(self, scheduled_date=None):
        return AjoRound.objects.create(
            cycle=self.cycle,
            round_number=2,
            participant=self.member_participant,
            scheduled_date=scheduled_date or timezone.localdate(),
            status=AjoRound.Status.UPCOMING,
        )

    def test_round_advances_even_when_previous_round_is_underfunded(self):
        next_round = self.create_next_round()

        result = advance_round(
            cycle_id=self.cycle.id,
            actor=self.owner,
        )

        self.ajo_round.refresh_from_db()

        self.assertEqual(result, next_round)
        self.assertEqual(
            self.ajo_round.status,
            AjoRound.Status.COMPLETED,
        )
        self.assertTrue(self.ajo_round.contributions_open)

        next_round.refresh_from_db()
        self.assertEqual(
            next_round.status,
            AjoRound.Status.ACTIVE,
        )

    def test_round_cannot_advance_before_next_scheduled_date(self):
        next_round = self.create_next_round(
            scheduled_date=timezone.localdate() + timedelta(days=5),
        )

        with self.assertRaises(ValidationError):
            advance_round(
                cycle_id=self.cycle.id,
                actor=self.owner,
            )

        self.ajo_round.refresh_from_db()
        next_round.refresh_from_db()

        self.assertEqual(
            self.ajo_round.status,
            AjoRound.Status.ACTIVE,
        )
        self.assertEqual(
            next_round.status,
            AjoRound.Status.UPCOMING,
        )

    def test_member_can_submit_late_contribution_to_completed_open_round(self):
        next_round = self.create_next_round()

        advance_round(
            cycle_id=self.cycle.id,
            actor=self.owner,
        )

        self.client.force_login(self.member)

        submission = submit_contribution(
            round_id=self.ajo_round.id,
            participant_id=self.member_participant.id,
            actor=self.member,
            amount=Decimal("5000.00"),
            payment_reference="LATE-CONTRIBUTION-001",
        )

        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_member_cannot_submit_to_completed_closed_round(self):
        self.create_next_round()

        advance_round(
            cycle_id=self.cycle.id,
            actor=self.owner,
        )

        # Explicitly close collection after advancement.
        self.ajo_round.contributions_open = False
        self.ajo_round.save(update_fields=["contributions_open"])

        with self.assertRaises(ValidationError):
            submit_contribution(
                round_id=self.ajo_round.id,
                participant_id=self.member_participant.id,
                actor=self.member,
                amount=Decimal("5000.00"),
                payment_reference="CLOSED-ROUND-001",
            )

    def test_non_owner_cannot_advance_round(self):
        self.create_next_round()

        with self.assertRaises(ValidationError):
            advance_round(
                cycle_id=self.cycle.id,
                actor=self.member,
            )

        self.ajo_round.refresh_from_db()

        self.assertEqual(
            self.ajo_round.status,
            AjoRound.Status.ACTIVE,
        )

    def test_final_round_completes_cycle_without_payout_settlement(self):
        result = advance_round(
            cycle_id=self.cycle.id,
            actor=self.owner,
        )

        self.cycle.refresh_from_db()
        self.ajo_round.refresh_from_db()

        self.assertIsNone(result)
        self.assertEqual(
            self.cycle.status,
            AjoCycle.Status.COMPLETED,
        )
        self.assertEqual(
            self.ajo_round.status,
            AjoRound.Status.COMPLETED,
        )
        self.assertTrue(self.ajo_round.contributions_open)

class PayoutRecordFormTests(TestCase):

    def test_valid_payout_form(self):
        form = PayoutRecordForm(data={
            "amount": "20000.00",
            "transfer_reference": "BANK-TRANSFER-001",
            "payout_date": timezone.localdate().isoformat(),
        })

        self.assertTrue(form.is_valid(), form.errors)

    def test_future_payout_date_is_rejected(self):
        future_date = (
            timezone.localdate() + timedelta(days=2)
        )

        form = PayoutRecordForm(data={
            "amount": "20000.00",
            "transfer_reference": "BANK-TRANSFER-002",
            "payout_date": future_date.isoformat(),
        })

        self.assertFalse(form.is_valid())
        self.assertIn("payout_date", form.errors)

    def test_empty_transfer_reference_is_rejected(self):
        form = PayoutRecordForm(data={
            "amount": "20000.00",
            "transfer_reference": "   ",
            "payout_date": timezone.localdate().isoformat(),
        })

        self.assertFalse(form.is_valid())
        self.assertIn("transfer_reference", form.errors)

    def test_non_positive_amount_is_rejected(self):
        form = PayoutRecordForm(data={
            "amount": "0",
            "transfer_reference": "BANK-TRANSFER-003",
            "payout_date": timezone.localdate().isoformat(),
        })

        self.assertFalse(form.is_valid())
        self.assertIn("amount", form.errors)


class PayoutEndpointTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        # Approve the recipient and add them to the cycle.
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save(
            update_fields=["status", "reviewed_by", "reviewed_at"]
        )

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

        self.ajo_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.member_participant,
            status=AjoRound.Status.ACTIVE,
        )

        self.payout = Payout.objects.create(
            ajo_round=self.ajo_round,
            amount=Decimal("20000.00"),
            transfer_reference="ENDPOINT-TEST-001",
            payout_date=timezone.localdate(),
            recorded_by=self.owner,
        )

    def payout_url(self, action):
        return reverse(
            f"groups:{action}",
            args=[self.group.id, self.payout.id],
        )

    def test_recipient_can_confirm_payout_through_endpoint(self):
        self.client.force_login(self.member)

        response = self.client.post(
            self.payout_url("confirm_round_payout")
        )

        self.assertEqual(response.status_code, 302)

        self.payout.refresh_from_db()
        self.assertEqual(
            self.payout.status,
            Payout.Status.CONFIRMED,
        )

    def test_non_recipient_cannot_confirm_through_endpoint(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.payout_url("confirm_round_payout")
        )

        self.assertEqual(response.status_code, 302)

        self.payout.refresh_from_db()
        self.assertEqual(
            self.payout.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

    def test_recipient_can_dispute_through_endpoint(self):
        self.client.force_login(self.member)

        response = self.client.post(
            self.payout_url("dispute_round_payout"),
            {
                "reason": "The transfer has not reflected in my account."
            },
        )

        self.assertEqual(response.status_code, 302)

        self.payout.refresh_from_db()
        self.assertEqual(
            self.payout.status,
            Payout.Status.DISPUTED,
        )

    def test_non_recipient_cannot_dispute_through_endpoint(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.payout_url("dispute_round_payout"),
            {
                "reason": "I did not receive this payout."
            },
        )

        self.assertEqual(response.status_code, 302)

        self.payout.refresh_from_db()
        self.assertEqual(
            self.payout.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

    def test_owner_can_resolve_disputed_payout_through_endpoint(self):
        self.client.force_login(self.member)
        self.client.post(
            self.payout_url("dispute_round_payout"),
            {"reason": "The transfer has not reflected in my account."},
        )
        self.client.force_login(self.owner)

        response = self.client.post(
            self.payout_url("resolve_round_payout_dispute"),
            {
                "outcome": Payout.Status.FAILED,
                "resolution_note": "The bank confirmed that the transfer failed.",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.payout.refresh_from_db()
        self.assertEqual(self.payout.status, Payout.Status.FAILED)
        self.assertIsNotNone(self.payout.resolved_at)

    def test_non_owner_cannot_resolve_disputed_payout_through_endpoint(self):
        self.client.force_login(self.member)
        self.client.post(
            self.payout_url("dispute_round_payout"),
            {"reason": "The transfer has not reflected in my account."},
        )
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.payout_url("resolve_round_payout_dispute"),
            {
                "outcome": Payout.Status.REVERSED,
                "resolution_note": "This user must not resolve it.",
            },
        )

        self.assertEqual(response.status_code, 404)
        self.payout.refresh_from_db()
        self.assertEqual(self.payout.status, Payout.Status.DISPUTED)

    def test_confirm_endpoint_requires_post(self):
        self.client.force_login(self.member)

        response = self.client.get(
            self.payout_url("confirm_round_payout")
        )

        self.assertEqual(response.status_code, 405)

    def test_dispute_endpoint_requires_post(self):
        self.client.force_login(self.member)

        response = self.client.get(
            self.payout_url("dispute_round_payout")
        )

        self.assertEqual(response.status_code, 405)

    def test_resolution_endpoint_requires_post(self):
        self.client.force_login(self.member)
        self.client.post(
            self.payout_url("dispute_round_payout"),
            {"reason": "The transfer has not reflected in my account."},
        )
        self.client.force_login(self.owner)

        response = self.client.get(
            self.payout_url("resolve_round_payout_dispute")
        )

        self.assertEqual(response.status_code, 405)
        self.payout.refresh_from_db()
        self.assertEqual(self.payout.status, Payout.Status.DISPUTED)

    def attach_test_evidence(self):
        self.payout.evidence.save(
            "payout-proof.pdf",
            SimpleUploadedFile(
                "payout-proof.pdf",
                b"%PDF-1.4\nTest payout evidence\n%%EOF",
                content_type="application/pdf",
            ),
            save=True,
        )

    def tearDown(self):
        print(
            "\n[DEBUG] Transaction needs rollback before evidence cleanup:",
            connection.needs_rollback,
        )

        # if getattr(self, "payout", None) and self.payout.evidence:
        #     self.payout.evidence.delete(save=False)

        # print(
        #     "[DEBUG] Transaction needs rollback after evidence cleanup:",
        #     connection.needs_rollback,
        # )

        super().tearDown()

    def evidence_url(self):
        return reverse(
            "groups:download_payout_evidence",
            args=[self.group.id, self.payout.id],
        )
    def close_file_response(self, response):
        """Close streaming response resources without triggering request_finished."""
        for closer in list(response._resource_closers):
            closer()

        response._resource_closers.clear()
        response.closed = True
    def test_group_owner_can_view_payout_evidence(self):
        self.attach_test_evidence()
        self.client.force_login(self.owner)

        response = self.client.get(self.evidence_url() + "?view=1")

        self.assertEqual(response.status_code, 200)

        closers = list(response._resource_closers)

        for index, closer in enumerate(closers):
            print(f"\n[DEBUG] Closing resource {index}: {closer}")

            try:
                closer()
            except Exception as exc:
                print("[DEBUG] Cleanup exception:", repr(exc))

            print(
                "[DEBUG] Transaction needs rollback:",
                connection.needs_rollback,
            )

            if connection.needs_rollback:
                print("[DEBUG] Rollback triggered by resource:", index)
                break
    def test_payout_recipient_can_view_payout_evidence(self):
        self.attach_test_evidence()
        self.client.force_login(self.member)

        response = self.client.get(
            self.evidence_url() + "?view=1"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("inline", response["Content-Disposition"])
        self.close_file_response(response)
    def test_unrelated_user_cannot_view_payout_evidence(self):
        self.attach_test_evidence()
        self.client.force_login(self.other_user)

        response = self.client.get(self.evidence_url())

        self.assertEqual(response.status_code, 404)
    def test_anonymous_user_is_redirected_from_payout_evidence(self):
        self.attach_test_evidence()
        self.client.logout()

        response = self.client.get(self.evidence_url())

        self.assertEqual(response.status_code, 302)


    def test_payout_evidence_download_has_security_headers(self):
        self.attach_test_evidence()
        self.client.force_login(self.member)

        response = self.client.get(self.evidence_url())

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )
        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )
        self.assertEqual(
            response["X-Frame-Options"],
            "SAMEORIGIN",
        )
        self.close_file_response(response)

class BasicExistingAjoMigrationTests(GroupTestBase):

    def setUp(self):
        super().setUp()
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "onboarding_type",
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
        ])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        self.owner_participant = self.cycle.participants.get(
            membership=self.owner_membership
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])
        self.first_payout_date = timezone.localdate() + timedelta(days=1)

    def test_basic_migration_preserves_paid_members_without_fake_financial_records(self):
        batch = create_historical_import_batch(
            cycle_id=self.cycle.id,
            actor=self.owner,
            total_completed_rounds=1,
            migration_mode=HistoricalImportBatch.MigrationMode.BASIC,
        )
        create_historical_rounds(
            batch_id=batch.id,
            actor=self.owner,
            paid_participant_ids=[self.owner_participant.id],
        )
        live_rounds = finalize_historical_import(
            batch_id=batch.id,
            actor=self.owner,
            first_payout_date=self.first_payout_date,
        )

        self.cycle.refresh_from_db()
        batch.refresh_from_db()
        historical_round = self.cycle.rounds.get(
            record_source=AjoRound.RecordSource.HISTORICAL
        )

        self.assertEqual(self.cycle.status, AjoCycle.Status.ACTIVE)
        self.assertEqual(batch.status, HistoricalImportBatch.Status.COMPLETED)
        self.assertEqual(historical_round.round_number, 1)
        self.assertEqual(historical_round.status, AjoRound.Status.COMPLETED)
        self.assertEqual(len(live_rounds), 1)
        self.assertEqual(live_rounds[0].round_number, 2)
        self.assertEqual(live_rounds[0].participant, self.member_participant)
        self.assertEqual(
            HistoricalPayout.objects.filter(batch=batch).count(),
            0,
        )
        self.assertEqual(
            HistoricalContribution.objects.filter(batch=batch).count(),
            0,
        )
        self.assertEqual(
            HistoricalRecordReview.objects.filter(batch=batch).count(),
            0,
        )

    def test_basic_migration_can_start_with_no_completed_rounds(self):
        batch = create_historical_import_batch(
            cycle_id=self.cycle.id,
            actor=self.owner,
            total_completed_rounds=0,
            migration_mode=HistoricalImportBatch.MigrationMode.BASIC,
        )
        create_historical_rounds(
            batch_id=batch.id,
            actor=self.owner,
            paid_participant_ids=[],
        )
        live_rounds = finalize_historical_import(
            batch_id=batch.id,
            actor=self.owner,
            first_payout_date=self.first_payout_date,
        )

        self.assertEqual(len(live_rounds), 2)
        self.assertFalse(
            self.cycle.rounds.filter(
                record_source=AjoRound.RecordSource.HISTORICAL
            ).exists()
        )


class RoundProgressionNotificationTests(ContributionServiceTests):

    def test_advancing_round_notifies_participants_about_next_recipient(self):
        next_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=2,
            participant=self.member_participant,
            scheduled_date=timezone.localdate(),
            status=AjoRound.Status.UPCOMING,
        )

        advance_round(cycle_id=self.cycle.id, actor=self.owner)

        notifications = GroupNotification.objects.filter(
            group=self.group,
            notification_type=GroupNotification.NotificationType.ROUND_ACTIVATED,
        )
        self.assertEqual(notifications.count(), 2)
        self.assertTrue(
            notifications.filter(
                message__icontains=self.member.full_name
            ).exists()
        )

    def test_finishing_last_round_notifies_cycle_completion(self):
        advance_round(cycle_id=self.cycle.id, actor=self.owner)

        notifications = GroupNotification.objects.filter(
            group=self.group,
            notification_type=GroupNotification.NotificationType.CYCLE_COMPLETED,
        )
        self.assertEqual(notifications.count(), 2)


class ExistingAjoStartTrackingTests(GroupTestBase):

    def setUp(self):
        super().setUp()
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        self.owner_participant = self.cycle.participants.get(
            membership=self.owner_membership
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
        ])
        self.first_payout_date = timezone.localdate() + timedelta(days=1)

    def test_existing_ajo_can_start_tracking_without_historical_import(self):
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.save(update_fields=["onboarding_type"])

        rounds = activate_new_cycle(
            cycle_id=self.cycle.id,
            actor=self.owner,
            first_payout_date=self.first_payout_date,
            allow_existing=True,
        )

        self.cycle.refresh_from_db()
        self.assertEqual(self.cycle.status, AjoCycle.Status.ACTIVE)
        self.assertEqual(len(rounds), 2)
        self.assertFalse(
            hasattr(self.cycle, "historical_import")
        )
        self.assertTrue(
            all(
                item.record_source == AjoRound.RecordSource.PLATFORM
                for item in rounds
            )
        )


class ExistingAjoParticipantRemovalTests(GroupTestBase):

    def setUp(self):
        super().setUp()
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.SETUP
        self.cycle.save(update_fields=["onboarding_type", "status"])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save(update_fields=[
            "status", "reviewed_by", "reviewed_at",
        ])

        self.participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        self.owner_participant = self.cycle.participants.get(
            membership=self.owner_membership
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.url = reverse(
            "groups:remove_existing_ajo_participant",
            args=[self.group.id, self.cycle.id, self.participant.id],
        )

    def test_owner_can_remove_participant_without_removing_group_membership(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 302)
        self.participant.refresh_from_db()
        self.member_membership.refresh_from_db()
        self.cycle.refresh_from_db()

        self.assertEqual(
            self.participant.status,
            CycleParticipant.Status.WITHDRAWN,
        )
        self.assertIsNone(self.participant.payout_position)
        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.APPROVED,
        )
        self.assertEqual(self.cycle.status, AjoCycle.Status.SETUP)
        self.assertIsNone(self.owner_participant.__class__.objects.get(
            pk=self.owner_participant.pk
        ).payout_position)

    def test_participant_cannot_be_removed_after_rotation_is_confirmed(self):
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "status", "rotation_confirmed_at", "rotation_confirmed_by",
        ])

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 302)
        self.participant.refresh_from_db()
        self.assertEqual(self.participant.status, CycleParticipant.Status.ACTIVE)
        self.assertEqual(self.participant.payout_position, 2)

    def test_non_owner_cannot_remove_cycle_participant(self):
        self.client.force_login(self.member)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 404)
        self.participant.refresh_from_db()
        self.assertEqual(self.participant.status, CycleParticipant.Status.ACTIVE)


    def test_owner_can_add_back_a_withdrawn_participant(self):
        self.client.post(self.url)
        self.participant.refresh_from_db()
        self.assertEqual(
            self.participant.status,
            CycleParticipant.Status.WITHDRAWN,
        )

        add_url = reverse(
            "groups:manage_existing_ajo_participants",
            args=[self.group.id, self.cycle.id],
        )
        response = self.client.post(
            add_url,
            {"participants": [self.member_membership.id]},
        )

        self.assertEqual(response.status_code, 302)
        self.participant.refresh_from_db()
        self.assertEqual(
            self.participant.status,
            CycleParticipant.Status.ACTIVE,
        )
        self.assertIsNone(self.participant.payout_position)
        self.assertEqual(
            CycleParticipant.objects.filter(
                cycle=self.cycle,
                membership=self.member_membership,
            ).count(),
            1,
        )


class LeaveGroupTests(GroupTestBase):

    def setUp(self):
        super().setUp()
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save(update_fields=[
            "status", "reviewed_by", "reviewed_at",
        ])
        self.participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        self.client.force_login(self.member)
        self.url = reverse("groups:leave_group", args=[self.group.id])

    def test_member_can_leave_when_no_cycle_is_ready_or_active(self):
        response = self.client.post(self.url)

        self.assertRedirects(response, reverse("groups:my_groups"))
        self.member_membership.refresh_from_db()
        self.participant.refresh_from_db()
        self.assertEqual(
            self.member_membership.status,
            GroupMembership.Status.REMOVED,
        )
        self.assertEqual(
            self.member_membership.removal_reason,
            "Left group voluntarily",
        )
        self.assertEqual(
            self.participant.status,
            CycleParticipant.Status.WITHDRAWN,
        )
        self.assertIsNone(self.participant.payout_position)
        self.assertTrue(
            GroupMembershipHistory.objects.filter(
                membership=self.member_membership,
                event_type=GroupMembershipHistory.EventType.REMOVED,
                performed_by=self.member,
                reason="Left group voluntarily",
            ).exists()        )

    def test_member_can_leave_before_cycle_activation_and_rotation_is_reset(self):
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "status", "rotation_confirmed_at", "rotation_confirmed_by",
        ])
        self.participant.payout_position = 2
        self.participant.save(update_fields=["payout_position"])

        response = self.client.post(self.url)

        self.assertRedirects(response, reverse("groups:my_groups"))
        self.member_membership.refresh_from_db()
        self.participant.refresh_from_db()
        self.cycle.refresh_from_db()
        self.assertEqual(self.member_membership.status, GroupMembership.Status.REMOVED)
        self.assertEqual(self.participant.status, CycleParticipant.Status.WITHDRAWN)
        self.assertEqual(self.cycle.status, AjoCycle.Status.SETUP)
        self.assertIsNone(self.cycle.rotation_confirmed_at)

    def test_group_owner_cannot_use_leave_member_action(self):
        self.client.force_login(self.owner)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 404)
        self.owner_membership.refresh_from_db()
        self.assertEqual(
            self.owner_membership.status,
            GroupMembership.Status.APPROVED,
        )


class MyGroupsAttentionAndNotificationTests(GroupTestBase):

    def setUp(self):
        super().setUp()
        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save(update_fields=[
            "status", "reviewed_by", "reviewed_at",
        ])

    def test_groups_with_unread_notifications_are_prioritized(self):
        second_group = AjoGroup.objects.create(
            owner=self.owner,
            name="Second Ajo Group",
            contribution_amount=Decimal("5000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=5,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )
        GroupMembership.objects.create(
            group=second_group,
            user=self.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )
        GroupNotification.objects.create(
            group=second_group,
            recipient=self.member,
            notification_type=GroupNotification.NotificationType.CYCLE_ACTIVATED,
            title="Cycle activated",
            message="Your cycle is now active.",
        )
        self.client.force_login(self.member)

        response = self.client.get(reverse("groups:my_groups"))

        self.assertEqual(response.status_code, 200)
        ordered_memberships = list(response.context["memberships"])
        self.assertEqual(ordered_memberships[0].group, second_group)
        self.assertEqual(ordered_memberships[0].unread_notification_count, 1)

    def test_member_can_leave_from_my_groups_when_no_cycle_is_ready_or_active(self):
        self.client.force_login(self.member)

        response = self.client.get(reverse("groups:my_groups"))

        self.assertContains(response, "Leave group")
        self.assertContains(
            response,
            reverse("groups:leave_group", args=[self.group.id]),
        )

    def test_owner_sees_delete_action_for_unstarted_group_without_rounds(self):
        self.client.force_login(self.owner)

        response = self.client.get(reverse("groups:my_groups"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delete group")
        self.assertContains(
            response,
            reverse("groups:delete_group", args=[self.group.id]),
        )

    def test_owner_does_not_see_delete_action_when_cycle_is_active(self):
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save(update_fields=["status"])
        self.client.force_login(self.owner)

        response = self.client.get(reverse("groups:my_groups"))

        self.assertNotContains(response, "Delete group")

    def test_owner_does_not_see_delete_action_when_rounds_exist(self):
        participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=participant,
            status=AjoRound.Status.UPCOMING,
        )
        self.client.force_login(self.owner)

        response = self.client.get(reverse("groups:my_groups"))

        self.assertNotContains(response, "Delete group")

    def test_workspace_hides_delete_action_when_cycle_is_active(self):
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save(update_fields=["status"])
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("groups:group_workspace", args=[self.group.id]),
            {"tab": "overview"},
        )

        self.assertFalse(response.context["can_delete_group"])
        self.assertNotContains(response, "Delete group")

    def test_workspace_shows_delete_action_for_unstarted_group(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("groups:group_workspace", args=[self.group.id]),
            {"tab": "overview"},
        )

        self.assertTrue(response.context["can_delete_group"])
        self.assertContains(response, "Delete group")

    def test_leave_action_is_available_before_cycle_activation(self):
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.save(update_fields=["status"])
        self.client.force_login(self.member)

        response = self.client.get(reverse("groups:my_groups"))

        self.assertContains(response, "Leave group")

    def test_workspace_leave_eligibility_matches_my_groups_before_activation(self):
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.save(update_fields=["status"])
        self.client.force_login(self.member)

        response = self.client.get(
            reverse("groups:group_workspace", args=[self.group.id]),
            {"tab": "overview"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_leave_group"])

    def test_leave_action_is_not_offered_when_cycle_is_active(self):
        self.cycle.status = AjoCycle.Status.ACTIVE
        self.cycle.save(update_fields=["status"])
        self.client.force_login(self.member)

        response = self.client.get(reverse("groups:my_groups"))

        self.assertNotContains(response, "Leave group")
        self.assertContains(
            response,
            "Leaving is unavailable while a cycle is active or paused.",
        )

    def test_opening_contributions_tab_marks_only_group_contribution_alerts_read(self):
        contribution_alert = GroupNotification.objects.create(
            group=self.group,
            recipient=self.owner,
            notification_type=GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED,
            title="New contribution",
            message="A member submitted a contribution.",
        )
        unrelated_alert = GroupNotification.objects.create(
            group=self.group,
            recipient=self.owner,
            notification_type=GroupNotification.NotificationType.CYCLE_ACTIVATED,
            title="Cycle activated",
            message="The cycle is now active.",
        )
        other_group = AjoGroup.objects.create(
            owner=self.owner,
            name="Another Group",
            contribution_amount=Decimal("5000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=5,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )
        other_group_alert = GroupNotification.objects.create(
            group=other_group,
            recipient=self.owner,
            notification_type=GroupNotification.NotificationType.CONTRIBUTION_SUBMITTED,
            title="Another contribution",
            message="A contribution was submitted elsewhere.",
        )
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("groups:group_workspace", args=[self.group.id]),
            {"tab": "contributions"},
        )

        self.assertEqual(response.status_code, 200)
        contribution_alert.refresh_from_db()
        unrelated_alert.refresh_from_db()
        other_group_alert.refresh_from_db()
        self.assertTrue(contribution_alert.is_read)
        self.assertIsNotNone(contribution_alert.read_at)
        self.assertFalse(unrelated_alert.is_read)
        self.assertFalse(other_group_alert.is_read)


    def test_notification_redirects_to_relevant_workspace_tab(self):
        notification = GroupNotification.objects.create(
            group=self.group,
            recipient=self.member,
            notification_type=GroupNotification.NotificationType.CONTRIBUTION_VERIFIED,
            title="Contribution verified",
            message="Your contribution was verified.",
        )
        self.client.force_login(self.member)

        response = self.client.post(
            reverse("groups:mark_notification_read", args=[notification.id])
        )

        expected = (
            f"{reverse('groups:group_workspace', args=[self.group.id])}"
            "?tab=contributions"
        )
        self.assertRedirects(response, expected)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_payout_notifications_open_the_payout_tab(self):
        notification = GroupNotification.objects.create(
            group=self.group,
            recipient=self.member,
            notification_type=GroupNotification.NotificationType.PAYOUT_RECORDED,
            title="Payout recorded",
            message="The owner recorded your payout.",
        )
        self.client.force_login(self.member)

        response = self.client.post(
            reverse("groups:mark_notification_read", args=[notification.id])
        )

        self.assertRedirects(
            response,
            f"{reverse('groups:group_workspace', args=[self.group.id])}?tab=payouts",
        )
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_failed_and_reversed_payout_notifications_open_payout_tab(self):
        for notification_type in [
            GroupNotification.NotificationType.PAYOUT_FAILED,
            GroupNotification.NotificationType.PAYOUT_REVERSED,
        ]:
            notification = GroupNotification.objects.create(
                group=self.group,
                recipient=self.member,
                notification_type=notification_type,
                title="Payout status updated",
                message="The payout status has been updated.",
            )
            self.client.force_login(self.member)

            response = self.client.post(
                reverse("groups:mark_notification_read", args=[notification.id])
            )

            self.assertRedirects(
                response,
                f"{reverse('groups:group_workspace', args=[self.group.id])}?tab=payouts",
            )
            notification.refresh_from_db()
            self.assertTrue(notification.is_read)

    def test_rejected_membership_notification_returns_to_my_groups(self):
        notification = GroupNotification.objects.create(
            group=self.group,
            recipient=self.member,
            notification_type=GroupNotification.NotificationType.MEMBERSHIP_REJECTED,
            title="Membership request declined",
            message="Your request was declined.",
        )
        self.client.force_login(self.member)

        response = self.client.post(
            reverse("groups:mark_notification_read", args=[notification.id])
        )

        self.assertRedirects(response, reverse("groups:my_groups"))
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_membership_notification_redirects_owner_to_members_tab(self):
        notification = GroupNotification.objects.create(
            group=self.group,
            recipient=self.owner,
            notification_type=GroupNotification.NotificationType.MEMBERSHIP_REQUESTED,
            title="New membership request",
            message="A member requested to join.",
        )
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("groups:mark_notification_read", args=[notification.id])
        )

        expected = (
            f"{reverse('groups:group_workspace', args=[self.group.id])}"
            "?tab=members"
        )
        self.assertRedirects(response, expected)


class RoundProgressionEndpointTests(ContributionServiceTests):

    def test_owner_can_end_active_round_from_cycle_page(self):
        next_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=2,
            participant=self.member_participant,
            scheduled_date=timezone.localdate(),
            status=AjoRound.Status.UPCOMING,
        )
        url = reverse(
            "groups:end_cycle_round",
            args=[self.group.id, self.cycle.id],
        )

        response = self.client.post(url)

        self.assertEqual(response.status_code, 302)
        self.ajo_round.refresh_from_db()
        next_round.refresh_from_db()
        self.assertEqual(self.ajo_round.status, AjoRound.Status.COMPLETED)
        self.assertEqual(next_round.status, AjoRound.Status.ACTIVE)

    def test_non_owner_cannot_end_active_round(self):
        url = reverse(
            "groups:end_cycle_round",
            args=[self.group.id, self.cycle.id],
        )
        self.client.force_login(self.member)

        response = self.client.post(url)

        self.assertEqual(response.status_code, 404)
        self.ajo_round.refresh_from_db()
        self.assertEqual(self.ajo_round.status, AjoRound.Status.ACTIVE)


class HistoricalRecordCorrectionTests(GroupTestBase):

    def setUp(self):
        super().setUp()
        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "onboarding_type",
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
        ])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        self.owner_participant = self.cycle.participants.get(
            membership=self.owner_membership
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
            migration_mode=HistoricalImportBatch.MigrationMode.DETAILED,
            status=HistoricalImportBatch.Status.DISPUTED,
        )
        self.historical_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=1,
            participant=self.owner_participant,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )
        self.payout = HistoricalPayout.objects.create(
            batch=self.batch,
            ajo_round=self.historical_round,
            amount=Decimal("20000.00"),
            payout_date=date(2026, 11, 1),
        )
        self.contribution = HistoricalContribution.objects.create(
            batch=self.batch,
            ajo_round=self.historical_round,
            participant=self.member_participant,
            amount=Decimal("10000.00"),
            contribution_date=date(2026, 11, 1),
        )

    def test_owner_can_correct_disputed_historical_payout(self):
        updated = update_historical_payout(
            payout_id=self.payout.id,
            actor=self.owner,
            amount=Decimal("21000.00"),
            payout_date=date(2026, 11, 2),
            reference="CORRECTED-PAYOUT",
            notes="Corrected after participant dispute.",
        )
        self.payout.refresh_from_db()
        self.assertEqual(updated, self.payout)
        self.assertEqual(self.payout.amount, Decimal("21000.00"))
        self.assertEqual(self.payout.payout_date, date(2026, 11, 2))

    def test_owner_can_correct_disputed_historical_contribution(self):
        updated = update_historical_contribution(
            contribution_id=self.contribution.id,
            actor=self.owner,
            amount=Decimal("10500.00"),
            contribution_date=date(2026, 11, 2),
            reference="CORRECTED-CONTRIBUTION",
            notes="Corrected after participant dispute.",
        )
        self.contribution.refresh_from_db()
        self.assertEqual(updated, self.contribution)
        self.assertEqual(self.contribution.amount, Decimal("10500.00"))
        self.assertEqual(self.contribution.contribution_date, date(2026, 11, 2))

    def test_non_owner_cannot_correct_historical_payout(self):
        with self.assertRaises(ValidationError):
            update_historical_payout(
                payout_id=self.payout.id,
                actor=self.member,
                amount=Decimal("21000.00"),
                payout_date=date(2026, 11, 2),
            )



class HistoricalImportViewQueryGrowthTests(GroupTestBase):

    def setUp(self):
        super().setUp()

        self.cycle.onboarding_type = AjoCycle.OnboardingType.EXISTING
        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "onboarding_type",
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
        ])

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save()

        self.member_participant = CycleParticipant.objects.create(            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=2,
        )
        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        self.owner_participant.payout_position = 1
        self.owner_participant.save(update_fields=["payout_position"])

        self.batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
        )

    def add_historical_round(self, round_number):
        recipient = (
            self.owner_participant
            if round_number % 2
            else self.member_participant
        )
        ajo_round = AjoRound.objects.create(
            cycle=self.cycle,
            round_number=round_number,
            participant=recipient,
            record_source=AjoRound.RecordSource.HISTORICAL,
            status=AjoRound.Status.COMPLETED,
        )
        record_date = date(2026, 1, 1) + timedelta(days=round_number)
        HistoricalPayout.objects.create(
            batch=self.batch,
            ajo_round=ajo_round,
            amount=Decimal("20000.00"),
            payout_date=record_date,
        )
        HistoricalContribution.objects.create(
            batch=self.batch,
            ajo_round=ajo_round,
            participant=self.member_participant,
            amount=Decimal("10000.00"),
            contribution_date=record_date,
        )

    def capture_workspace_query_count(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(
                reverse(
                    "groups:manage_historical_import",
                    args=[self.group.id, self.cycle.id],
                )
            )
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_workspace_query_count_does_not_grow_with_historical_rounds(self):
        self.add_historical_round(1)
        one_round_queries = self.capture_workspace_query_count()

        for round_number in range(2, 6):
            self.add_historical_round(round_number)

        five_round_queries = self.capture_workspace_query_count()

        self.assertLessEqual(
            five_round_queries,
            one_round_queries + 1,
            msg=(
                "Historical import workspace queries should remain batched "
                f"as rounds grow: one={one_round_queries}, "
                f"five={five_round_queries}."
            ),
        )

    def capture_review_post_query_count(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.post(
                reverse(
                    "groups:manage_historical_import",
                    args=[self.group.id, self.cycle.id],
                ),
                {"action": "request_review"},
            )
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_review_readiness_query_count_does_not_grow_with_rounds(self):
        self.add_historical_round(1)
        one_round_queries = self.capture_review_post_query_count()

        for round_number in range(2, 6):
            self.add_historical_round(round_number)

        five_round_queries = self.capture_review_post_query_count()

        self.assertLessEqual(
            five_round_queries,
            one_round_queries + 1,
            msg=(
                "Historical review-readiness queries should remain batched "
                f"as rounds grow: one={one_round_queries}, "
                f"five={five_round_queries}."
            ),
        )


class PriorRoundContributionEligibilityTests(GroupTestBase):
    """A member must settle earlier rounds before paying into a later round."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.member_membership.status = GroupMembership.Status.APPROVED
        cls.member_membership.reviewed_by = cls.owner
        cls.member_membership.reviewed_at = timezone.now()
        cls.member_membership.save(
            update_fields=["status", "reviewed_by", "reviewed_at"]
        )
        cls.member_participant = CycleParticipant.objects.create(
            cycle=cls.cycle,
            membership=cls.member_membership,
            status=CycleParticipant.Status.ACTIVE,
        )
        cls.owner_participant = CycleParticipant.objects.get(
            cycle=cls.cycle,
            membership=cls.owner_membership,
        )
        cls.cycle.status = AjoCycle.Status.ACTIVE
        cls.cycle.save(update_fields=["status"])
        cls.ajo_round = AjoRound.objects.create(
            cycle=cls.cycle,
            round_number=1,
            participant=cls.owner_participant,
            status=AjoRound.Status.ACTIVE,
        )
        update_group_payment_details(
            group_id=cls.group.id,
            actor=cls.owner,
            bank_name="Test Bank",
            account_name=cls.owner.full_name,
            account_number="1234567890",
            reason="Initial payment account setup",
        )

    def submit(self, amount="10000.00", reference="TXN-001"):
        return submit_contribution(
            round_id=self.ajo_round.id,
            participant_id=self.member_participant.id,
            actor=self.member,
            amount=Decimal(amount),
            payment_reference=reference,
        )

    def create_current_round(self, round_number=2):
        self.ajo_round.status = AjoRound.Status.COMPLETED
        self.ajo_round.contributions_open = True
        self.ajo_round.save(update_fields=["status", "contributions_open"])
        return AjoRound.objects.create(
            cycle=self.cycle,
            round_number=round_number,
            participant=self.owner_participant,
            status=AjoRound.Status.ACTIVE,
            contributions_open=True,
        )

    def submit_to_round(self, ajo_round, reference, amount="10000.00",
                        participant=None, actor=None):
        participant = participant or self.member_participant
        actor = actor or self.member
        return submit_contribution(
            round_id=ajo_round.id,
            participant_id=participant.id,
            actor=actor,
            amount=Decimal(amount),
            payment_reference=reference,
        )

    def test_pending_prior_payment_does_not_clear_obligation(self):
        current_round = self.create_current_round()
        self.submit(
            amount="10000.00",
            reference="PRIOR-PENDING-001",
        )

        with self.assertRaisesMessage(
            ValidationError,
            "Only owner-verified payments count as settled.",
        ):
            self.submit_to_round(
                current_round,
                "CURRENT-BLOCKED-PENDING-001",
            )

    def test_rejected_prior_payment_does_not_clear_obligation(self):
        current_round = self.create_current_round()
        submission = self.submit(
            amount="10000.00",
            reference="PRIOR-REJECTED-001",
        )
        reject_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
            reason="Evidence does not match the transfer.",
        )

        with self.assertRaisesMessage(
            ValidationError,
            "Only owner-verified payments count as settled.",
        ):
            self.submit_to_round(
                current_round,
                "CURRENT-BLOCKED-REJECTED-001",
            )

    def test_verified_prior_payment_clears_obligation_for_next_round(self):
        current_round = self.create_current_round()
        submission = self.submit(
            amount="10000.00",
            reference="PRIOR-VERIFIED-001",
        )
        verify_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
        )

        current_submission = self.submit_to_round(
            current_round,
            "CURRENT-AFTER-VERIFICATION-001",
        )
        self.assertEqual(
            current_submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_multiple_verified_partial_payments_clear_prior_obligation(self):
        current_round = self.create_current_round()
        first = self.submit(
            amount="4000.00",
            reference="PRIOR-PARTIAL-001",
        )
        verify_contribution_submission(
            submission_id=first.id,
            actor=self.owner,
        )
        second = self.submit(
            amount="6000.00",
            reference="PRIOR-PARTIAL-002",
        )
        verify_contribution_submission(
            submission_id=second.id,
            actor=self.owner,
        )

        current_submission = self.submit_to_round(
            current_round,
            "CURRENT-AFTER-PARTIALS-001",
        )
        self.assertEqual(
            current_submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_one_members_prior_debt_does_not_block_another_member(self):
        current_round = self.create_current_round()
        self.submit(
            amount="10000.00",
            reference="MEMBER-PRIOR-DEBT-001",
        )
        # The owner also owes Round 1 unless their own payment is verified.
        # Settle only the owner's obligation to prove another participant's
        # arrears do not block an otherwise eligible member.
        owner_prior_submission = self.submit_to_round(
            self.ajo_round,
            "OWNER-PRIOR-SETTLED-001",
            participant=self.owner_participant,
            actor=self.owner,
        )
        verify_contribution_submission(
            submission_id=owner_prior_submission.id,
            actor=self.owner,
        )

        owner_submission = self.submit_to_round(
            current_round,
            "OWNER-CURRENT-NO-DEBT-001",
            participant=self.owner_participant,
            actor=self.owner,
        )
        self.assertEqual(
            owner_submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def create_reviewed_historical_import(self, mode, status):
        batch = HistoricalImportBatch.objects.create(
            cycle=self.cycle,
            created_by=self.owner,
            total_completed_rounds=1,
            migration_mode=mode,
            status=status,
        )
        self.ajo_round.record_source = AjoRound.RecordSource.HISTORICAL
        self.ajo_round.save(update_fields=["record_source"])
        return batch

    def test_reviewed_detailed_historical_contribution_counts_as_settled(self):
        batch = self.create_reviewed_historical_import(
            HistoricalImportBatch.MigrationMode.DETAILED,
            HistoricalImportBatch.Status.READY,
        )
        HistoricalContribution.objects.create(
            batch=batch,
            ajo_round=self.ajo_round,
            participant=self.member_participant,
            amount=Decimal("10000.00"),
            contribution_date=timezone.localdate(),
        )
        current_round = self.create_current_round()

        submission = self.submit_to_round(
            current_round,
            "CURRENT-AFTER-HISTORICAL-SETTLEMENT-001",
        )
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_unpaid_reviewed_detailed_historical_round_blocks_next_round(self):
        self.create_reviewed_historical_import(
            HistoricalImportBatch.MigrationMode.DETAILED,
            HistoricalImportBatch.Status.READY,
        )
        current_round = self.create_current_round()

        with self.assertRaisesMessage(
            ValidationError,
            "Round 1",
        ):
            self.submit_to_round(
                current_round,
                "CURRENT-BLOCKED-HISTORICAL-001",
            )

    def test_basic_historical_migration_does_not_invent_contribution_debt(self):
        self.create_reviewed_historical_import(
            HistoricalImportBatch.MigrationMode.BASIC,
            HistoricalImportBatch.Status.READY,
        )
        current_round = self.create_current_round()

        submission = self.submit_to_round(
            current_round,
            "CURRENT-AFTER-BASIC-MIGRATION-001",
        )
        self.assertEqual(
            submission.status,
            ContributionSubmission.Status.PENDING,
        )

    def test_debt_in_any_earlier_round_blocks_later_round_submission(self):
        current_round = self.create_current_round()
        first_round_payment = self.submit(
            amount="10000.00",
            reference="EARLIER-ROUND-PAID-001",
        )
        verify_contribution_submission(
            submission_id=first_round_payment.id,
            actor=self.owner,
        )
        current_round.round_number = 3
        current_round.save(update_fields=["round_number"])
        AjoRound.objects.create(
            cycle=self.cycle,
            round_number=2,
            participant=self.owner_participant,
            status=AjoRound.Status.COMPLETED,
            contributions_open=True,
        )

        with self.assertRaisesMessage(
            ValidationError,
            "Round 2",
        ):
            self.submit_to_round(
                current_round,
                "CURRENT-BLOCKED-SECOND-PRIOR-001",
            )