"""Connected multi-round acceptance tests for the live Ajo lifecycle.

These tests deliberately use the real lifecycle services in one database
transaction, with distinct owner, member and recipient identities. They
complement (rather than replace) the narrower service and view test suites.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.utils import timezone

from .models import (
    AjoCycle,
    AjoRound,
    ContributionReviewEvent,
    ContributionSubmission,
    CycleParticipant,
    GroupMembership,
    GroupNotification,
    Payout,
    PayoutReviewEvent,
)
from .services import (
    activate_new_cycle,
    advance_round,
    confirm_payout,
    dispute_payout,
    get_round_funding_summary,
    record_payout,
    reject_contribution_submission,
    resolve_payout_dispute,
    submit_contribution,
    update_group_payment_details,
    verify_contribution_submission,
)
from .tests import GroupTestBase


class MultiRoundLifecycleIntegrationTests(GroupTestBase):
    """Prove a complete three-participant, three-round live cycle."""

    contribution_amount = Decimal("10000.00")
    expected_pool = Decimal("30000.00")

    def setUp(self):
        super().setUp()

        self.member_membership.status = GroupMembership.Status.APPROVED
        self.member_membership.reviewed_by = self.owner
        self.member_membership.reviewed_at = timezone.now()
        self.member_membership.save(
            update_fields=["status", "reviewed_by", "reviewed_at"]
        )

        self.other_membership = GroupMembership.objects.create(
            group=self.group,
            user=self.other_user,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        self.owner_participant = CycleParticipant.objects.get(
            cycle=self.cycle,
            membership=self.owner_membership,
        )
        self.member_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.member_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=1,
        )
        self.other_participant = CycleParticipant.objects.create(
            cycle=self.cycle,
            membership=self.other_membership,
            status=CycleParticipant.Status.ACTIVE,
            payout_position=3,
        )

        # The member receives Round 1, the owner Round 2, and the third
        # participant Round 3. This exercises all three actor roles.
        self.owner_participant.payout_position = 2
        self.owner_participant.save(update_fields=["payout_position"])

        self.cycle.status = AjoCycle.Status.READY
        self.cycle.rotation_confirmed_at = timezone.now()
        self.cycle.rotation_confirmed_by = self.owner
        self.cycle.save(update_fields=[
            "status",
            "rotation_confirmed_at",
            "rotation_confirmed_by",
            "updated_at",
        ])

        update_group_payment_details(
            group_id=self.group.id,
            actor=self.owner,
            bank_name="Lifecycle Test Bank",
            account_name=self.owner.full_name,
            account_number="1234567890",
            reason="Lifecycle integration test payment destination",
        )

        self.rounds = activate_new_cycle(
            cycle_id=self.cycle.id,
            actor=self.owner,
            first_payout_date=timezone.localdate(),
        )

        # Activation creates the real frequency-based schedule. Move only
        # these test records to today's date so the service's date gate can
        # be exercised without sleeping or bypassing advance_round().
        AjoRound.objects.filter(cycle=self.cycle).update(
            scheduled_date=timezone.localdate()
        )
        for ajo_round in self.rounds:
            ajo_round.refresh_from_db()

    def _submit(self, ajo_round, participant, actor, reference, amount=None):
        return submit_contribution(
            round_id=ajo_round.id,
            participant_id=participant.id,
            actor=actor,
            amount=amount or self.contribution_amount,
            payment_reference=reference,
        )

    def _verify(self, submission):
        return verify_contribution_submission(
            submission_id=submission.id,
            actor=self.owner,
        )

    def _fully_fund_round(self, ajo_round, round_label):
        """Submit and owner-verify each participant's full round obligation."""
        submissions = []
        for participant, actor, label in (
            (self.owner_participant, self.owner, "OWNER"),
            (self.member_participant, self.member, "MEMBER"),
            (self.other_participant, self.other_user, "OTHER"),
        ):
            submission = self._submit(
                ajo_round,
                participant,
                actor,
                f"{round_label}-{label}-CONTRIB",
            )
            submissions.append(submission)

        for submission in submissions:
            self._verify(submission)

        return submissions

    def _record_full_payout(self, ajo_round, reference):
        return record_payout(
            round_id=ajo_round.id,
            actor=self.owner,
            amount=self.expected_pool,
            transfer_reference=reference,
            payout_date=timezone.localdate(),
        )

    def test_complete_three_round_cycle_with_reviews_dispute_and_finalization(self):
        self.assertEqual(len(self.rounds), 3)
        self.assertEqual(
            [item.round_number for item in self.rounds],
            [1, 2, 3],
        )
        self.assertEqual(
            [item.participant_id for item in self.rounds],
            [
                self.member_participant.id,
                self.owner_participant.id,
                self.other_participant.id,
            ],
        )
        self.assertEqual(self.rounds[0].status, AjoRound.Status.ACTIVE)
        self.assertTrue(all(
            item.status == AjoRound.Status.UPCOMING
            for item in self.rounds[1:]
        ))
        self.assertEqual(
            [item.scheduled_date for item in self.rounds],
            [timezone.localdate()] * 3,
        )

        first_round = self.rounds[0]

        # A rejected partial payment does not settle an obligation. The
        # member can resubmit in verified partial payments instead.
        rejected = self._submit(
            first_round,
            self.member_participant,
            self.member,
            "R1-MEMBER-REJECTED",
            Decimal("4000.00"),
        )
        reject_contribution_submission(
            submission_id=rejected.id,
            actor=self.owner,
            reason="The transfer evidence does not match the reference.",
        )

        member_partials = [
            self._submit(
                first_round,
                self.member_participant,
                self.member,
                "R1-MEMBER-PARTIAL-1",
                Decimal("4000.00"),
            ),
            self._submit(
                first_round,
                self.member_participant,
                self.member,
                "R1-MEMBER-PARTIAL-2",
                Decimal("6000.00"),
            ),
        ]
        owner_partials = [
            self._submit(
                first_round,
                self.owner_participant,
                self.owner,
                "R1-OWNER-PARTIAL-1",
                Decimal("4000.00"),
            ),
            self._submit(
                first_round,
                self.owner_participant,
                self.owner,
                "R1-OWNER-PARTIAL-2",
                Decimal("6000.00"),
            ),
        ]
        other_full = self._submit(
            first_round,
            self.other_participant,
            self.other_user,
            "R1-OTHER-FULL",
        )

        for submission in member_partials + owner_partials + [other_full]:
            self._verify(submission)

        rejected.refresh_from_db()
        self.assertEqual(
            rejected.status,
            ContributionSubmission.Status.REJECTED,
        )
        self.assertEqual(
            ContributionReviewEvent.objects.filter(
                submission=rejected,
                action=ContributionReviewEvent.Action.REJECTED,
            ).count(),
            1,
        )
        self.assertEqual(
            ContributionReviewEvent.objects.filter(
                submission__in=member_partials + owner_partials + [other_full],
                action=ContributionReviewEvent.Action.VERIFIED,
            ).count(),
            5,
        )

        first_funding = get_round_funding_summary(round_id=first_round.id)
        self.assertEqual(first_funding["expected_amount"], self.expected_pool)
        self.assertEqual(first_funding["verified_amount"], self.expected_pool)
        self.assertEqual(first_funding["outstanding_amount"], Decimal("0.00"))
        self.assertTrue(first_funding["is_fully_funded"])
        first_round.refresh_from_db()
        self.assertFalse(first_round.contributions_open)

        # The designated member recipient disputes the first transfer. The
        # owner resolves it as failed, records a replacement, and the member
        # confirms the replacement. Both attempts and their review history
        # must remain auditable.
        first_attempt = self._record_full_payout(
            first_round,
            "R1-PAYOUT-ATTEMPT-1",
        )
        self.assertEqual(
            first_attempt.status,
            Payout.Status.AWAITING_CONFIRMATION,
        )

        with self.assertRaises(ValidationError):
            confirm_payout(
                payout_id=first_attempt.id,
                actor=self.other_user,
            )

        dispute_reason = "The transfer has not reached my account."
        dispute_payout(
            payout_id=first_attempt.id,
            actor=self.member,
            reason=dispute_reason,
        )
        resolved_attempt = resolve_payout_dispute(
            payout_id=first_attempt.id,
            actor=self.owner,
            outcome=Payout.Status.FAILED,
            resolution_note="The bank confirmed that the transfer failed.",
        )
        self.assertEqual(resolved_attempt.status, Payout.Status.FAILED)

        replacement = self._record_full_payout(
            first_round,
            "R1-PAYOUT-ATTEMPT-2",
        )
        confirm_payout(
            payout_id=replacement.id,
            actor=self.member,
        )
        replacement.refresh_from_db()
        self.assertEqual(replacement.status, Payout.Status.CONFIRMED)

        self.assertEqual(
            PayoutReviewEvent.objects.filter(
                payout=first_attempt,
                action=PayoutReviewEvent.Action.DISPUTED,
                performed_by=self.member,
                reason=dispute_reason,
            ).count(),
            1,
        )
        self.assertEqual(
            PayoutReviewEvent.objects.filter(
                payout=first_attempt,
                action=PayoutReviewEvent.Action.FAILED,
                performed_by=self.owner,
            ).count(),
            1,
        )
        self.assertEqual(
            PayoutReviewEvent.objects.filter(
                payout=replacement,
                action=PayoutReviewEvent.Action.CONFIRMED,
                performed_by=self.member,
            ).count(),
            1,
        )

        # A member cannot advance the cycle, even though they are the
        # current round's payout recipient.
        with self.assertRaises(ValidationError):
            advance_round(cycle_id=self.cycle.id, actor=self.member)

        second_round = advance_round(
            cycle_id=self.cycle.id,
            actor=self.owner,
        )
        self.assertEqual(second_round.id, self.rounds[1].id)
        first_round.refresh_from_db()
        second_round.refresh_from_db()
        self.assertEqual(first_round.status, AjoRound.Status.COMPLETED)
        self.assertEqual(second_round.status, AjoRound.Status.ACTIVE)

        # The member's earlier-round obligation is now cleared by verified
        # payments, so all three participants can contribute to Round 2.
        self._fully_fund_round(second_round, "R2")
        second_funding = get_round_funding_summary(round_id=second_round.id)
        self.assertEqual(second_funding["verified_amount"], self.expected_pool)
        self.assertEqual(second_funding["outstanding_amount"], Decimal("0.00"))

        second_payout = self._record_full_payout(
            second_round,
            "R2-PAYOUT-CONFIRMED",
        )
        confirm_payout(
            payout_id=second_payout.id,
            actor=self.owner,
        )
        second_payout.refresh_from_db()
        self.assertEqual(second_payout.status, Payout.Status.CONFIRMED)

        third_round = advance_round(
            cycle_id=self.cycle.id,
            actor=self.owner,
        )
        self.assertEqual(third_round.id, self.rounds[2].id)
        self._fully_fund_round(third_round, "R3")
        third_funding = get_round_funding_summary(round_id=third_round.id)
        self.assertEqual(third_funding["verified_amount"], self.expected_pool)
        self.assertEqual(third_funding["outstanding_amount"], Decimal("0.00"))

        third_payout = self._record_full_payout(
            third_round,
            "R3-PAYOUT-CONFIRMED",
        )
        confirm_payout(
            payout_id=third_payout.id,
            actor=self.other_user,
        )
        third_payout.refresh_from_db()
        self.assertEqual(third_payout.status, Payout.Status.CONFIRMED)

        # The existing product policy marks rotation complete after the last
        # scheduled round; all three payouts are also confirmed in this path.
        self.assertIsNone(
            advance_round(cycle_id=self.cycle.id, actor=self.owner)
        )

        self.cycle.refresh_from_db()
        self.assertEqual(self.cycle.status, AjoCycle.Status.COMPLETED)
        self.assertEqual(
            AjoRound.objects.filter(cycle=self.cycle).count(),
            3,
        )
        self.assertFalse(
            AjoRound.objects.filter(
                cycle=self.cycle,
                status=AjoRound.Status.ACTIVE,
            ).exists()
        )
        self.assertFalse(
            AjoRound.objects.filter(
                cycle=self.cycle,
                status=AjoRound.Status.UPCOMING,
            ).exists()
        )

        for round_number in (1, 2, 3):
            completed_round = AjoRound.objects.get(
                cycle=self.cycle,
                round_number=round_number,
            )
            self.assertEqual(
                completed_round.status,
                AjoRound.Status.COMPLETED,
            )
            funding = get_round_funding_summary(
                round_id=completed_round.id,
            )
            self.assertEqual(funding["verified_amount"], self.expected_pool)
            self.assertEqual(funding["outstanding_amount"], Decimal("0.00"))
            for participant in (
                self.owner_participant,
                self.member_participant,
                self.other_participant,
            ):
                verified_total = (
                    ContributionSubmission.objects.filter(
                        ajo_round=completed_round,
                        participant=participant,
                        status=ContributionSubmission.Status.VERIFIED,
                    ).aggregate(total=Sum("amount"))["total"]
                    or Decimal("0.00")
                )
                self.assertEqual(verified_total, self.contribution_amount)
            self.assertEqual(
                Payout.objects.filter(
                    ajo_round=completed_round,
                    status=Payout.Status.CONFIRMED,
                ).count(),
                1,
            )

        self.assertEqual(
            Payout.objects.filter(ajo_round=first_round).count(),
            2,
        )
        self.assertEqual(
            PayoutReviewEvent.objects.filter(
                payout__ajo_round__cycle=self.cycle,
            ).count(),
            5,
        )
        self.assertTrue(
            GroupNotification.objects.filter(
                group=self.group,
                notification_type=GroupNotification.NotificationType.CYCLE_COMPLETED,
            ).exists()
        )
        self.assertEqual(
            GroupNotification.objects.filter(
                group=self.group,
                recipient=self.member,
                notification_type=GroupNotification.NotificationType.ROUND_ACTIVATED,
            ).count(),
            2,
        )

    def test_duplicate_contribution_reference_and_wrong_actor_are_rejected(self):
        first_round = self.rounds[0]
        with self.assertRaises(ValidationError):
            self._submit(
                first_round,
                self.member_participant,
                self.other_user,
                "R1-WRONG-ACTOR",
            )

        accepted = self._submit(
            first_round,
            self.member_participant,
            self.member,
            "R1-DUPLICATE-REFERENCE",
            Decimal("5000.00"),
        )
        self.assertEqual(
            accepted.status,
            ContributionSubmission.Status.PENDING,
        )

        with self.assertRaisesMessage(
            ValidationError,
            "This transaction reference has already been submitted.",
        ):
            self._submit(
                first_round,
                self.other_participant,
                self.other_user,
                "R1-DUPLICATE-REFERENCE",
                Decimal("5000.00"),
            )

        self.assertEqual(
            ContributionSubmission.objects.filter(
                ajo_round=first_round,
                payment_reference="R1-DUPLICATE-REFERENCE",
            ).count(),
            1,
        )
