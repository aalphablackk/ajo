from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.db import IntegrityError, transaction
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
)
from datetime import date, timedelta
from .services import activate_new_cycle
from .scheduling import calculate_payout_dates
from django.core.exceptions import ValidationError
from .services import create_historical_import_batch
from .services import create_historical_rounds
from .services import create_historical_contribution
from django.http import HttpResponse

User = get_user_model()


class GroupTestBase(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.com",
            full_name="Group Owner",
            password="StrongPassword123!"
        )

        self.member = User.objects.create_user(
            email="member@example.com",
            full_name="Group Member",
            password="StrongPassword123!"
        )

        self.other_user = User.objects.create_user(
            email="other@example.com",
            full_name="Other User",
            password="StrongPassword123!"
        )

        self.group = AjoGroup.objects.create(
            owner=self.owner,
            name="Test Ajo Group",
            contribution_amount=Decimal("10000.00"),
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=3,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )

        self.owner_membership = GroupMembership.objects.create(
            group=self.group,
            user=self.owner,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        self.member_membership = GroupMembership.objects.create(
            group=self.group,
            user=self.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        self.cycle = AjoCycle.objects.create(
            group=self.group,
            cycle_number=1,
            onboarding_type=AjoCycle.OnboardingType.NEW,
            contribution_amount=self.group.contribution_amount,
            frequency=self.group.frequency,
            payout_method=self.group.payout_method,
            start_date=self.group.start_date,
            status=AjoCycle.Status.SETUP,
        )

        CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.owner_membership,
            status=CycleParticipant.Status.ACTIVE,
        )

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
            )

    def test_incomplete_payout_order_is_rejected(self):

        self.member_participant.payout_position = None
        self.member_participant.save(update_fields=["payout_position"])

        with self.assertRaises(ValidationError):
            create_historical_rounds(
                batch_id=self.batch.id,
                actor=self.owner,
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
            )

    def test_non_draft_batch_cannot_create_rounds(self):

        self.batch.status = HistoricalImportBatch.Status.REVIEW
        self.batch.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_historical_rounds(
                batch_id=self.batch.id,
                actor=self.owner,
            )

    def test_zero_completed_rounds_creates_no_historical_rounds(self):

        self.batch.total_completed_rounds = 0
        self.batch.save(update_fields=["total_completed_rounds"])

        rounds = create_historical_rounds(
            batch_id=self.batch.id,
            actor=self.owner,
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
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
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
