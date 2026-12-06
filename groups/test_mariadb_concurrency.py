"""Relational database concurrency regression tests for critical Ajo lifecycle services.

These tests use TransactionTestCase and independent worker-thread connections.
They run on databases that support row-level SELECT ... FOR UPDATE (including
MySQL/MariaDB and PostgreSQL) and are skipped on backends such as SQLite that
do not provide the locking semantics under test.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier

from django.core.exceptions import ValidationError
from django.db import close_old_connections, connections
from django.db.models import Sum
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from .models import (
    AjoCycle,
    AjoRound,
    ContributionSubmission,
    CycleParticipant,
    GroupMembership,
    Payout,
)
from .services import (
    activate_new_cycle,
    advance_round,
    get_round_funding_summary,
    record_payout,
    submit_contribution,
    update_group_payment_details,
    verify_contribution_submission,
)
from .tests import GroupTestBase


@skipUnlessDBFeature("has_select_for_update")
class DatabaseLifecycleConcurrencyTests(TransactionTestCase):
    """Exercise service-level locks with real concurrent DB transactions."""

    reset_sequences = True

    def setUp(self):
        super().setUp()

        # Reuse the canonical project fixtures, but create them outside
        # TestCase's wrapping transaction so worker connections can see them.
        GroupTestBase.setUpTestData()
        self.owner = GroupTestBase.owner
        self.member = GroupTestBase.member
        self.other_user = GroupTestBase.other_user
        self.group = GroupTestBase.group
        self.cycle = GroupTestBase.cycle
        self.owner_membership = GroupTestBase.owner_membership
        self.member_membership = GroupTestBase.member_membership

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
            group_id=self.group.pk,
            actor=self.owner,
            bank_name="Concurrency Test Bank",
            account_name=self.owner.full_name,
            account_number="1234567890",
            reason="MariaDB concurrency test payment destination",
        )
        self.rounds = activate_new_cycle(
            cycle_id=self.cycle.pk,
            actor=self.owner,
            first_payout_date=timezone.localdate(),
        )

        today = timezone.localdate()
        for index, ajo_round in enumerate(self.rounds):
            ajo_round.scheduled_date = today + timedelta(days=max(index - 1, 0))
            ajo_round.save(update_fields=["scheduled_date", "updated_at"])
        self.first_round = self.rounds[0]

    def _concurrently(self, operation):
        """Start two operations together, each on its own DB connection."""
        barrier = Barrier(2)

        def worker(index):
            close_old_connections()
            try:
                barrier.wait(timeout=15)
                try:
                    return ("ok", operation(index))
                except ValidationError as exc:
                    return ("rejected", str(exc))
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(worker, index) for index in range(2)]
            return [future.result(timeout=45) for future in futures]

    def _submit(self, participant, actor, reference, amount):
        return submit_contribution(
            round_id=self.first_round.pk,
            participant_id=participant.pk,
            actor=actor,
            amount=Decimal(amount),
            payment_reference=reference,
        )

    def _fully_fund_first_round(self):
        submissions = []
        for participant, actor, reference in (
            (self.owner_participant, self.owner, "CONCURRENCY-OWNER"),
            (self.member_participant, self.member, "CONCURRENCY-MEMBER"),
            (self.other_participant, self.other_user, "CONCURRENCY-OTHER"),
        ):
            submission = self._submit(
                participant, actor, reference, "10000.00"
            )
            verify_contribution_submission(
                submission_id=submission.pk,
                actor=self.owner,
            )
            submissions.append(submission)
        return submissions

    def test_concurrent_submissions_cannot_exceed_member_obligation(self):
        results = self._concurrently(
            lambda index: self._submit(
                self.member_participant,
                self.member,
                f"CONCURRENT-OVERPAY-{index}",
                "6000.00",
            ).pk
        )

        self.assertEqual(
            sorted(result[0] for result in results),
            ["ok", "rejected"],
        )
        accepted = ContributionSubmission.objects.filter(
            ajo_round=self.first_round,
            participant=self.member_participant,
            status=ContributionSubmission.Status.PENDING,
        )
        self.assertEqual(accepted.count(), 1)
        self.assertEqual(
            accepted.aggregate(total=Sum("amount"))["total"],
            Decimal("6000.00"),
        )

    def test_concurrent_duplicate_payment_reference_is_rejected(self):
        results = self._concurrently(
            lambda index: self._submit(
                self.member_participant if index == 0 else self.other_participant,
                self.member if index == 0 else self.other_user,
                "SAME-CONCURRENT-REFERENCE",
                "10000.00",
            ).pk
        )

        self.assertEqual(
            sorted(result[0] for result in results),
            ["ok", "rejected"],
        )
        self.assertEqual(
            ContributionSubmission.objects.filter(
                payment_reference__iexact="SAME-CONCURRENT-REFERENCE"
            ).count(),
            1,
        )

    def test_concurrent_payout_recording_creates_only_one_open_attempt(self):
        self._fully_fund_first_round()

        results = self._concurrently(
            lambda index: record_payout(
                round_id=self.first_round.pk,
                actor=self.owner,
                amount=Decimal("30000.00"),
                transfer_reference=f"CONCURRENT-PAYOUT-{index}",
                payout_date=timezone.localdate(),
            ).pk
        )

        self.assertEqual(
            sorted(result[0] for result in results),
            ["ok", "rejected"],
        )
        self.assertEqual(
            Payout.objects.filter(
                ajo_round=self.first_round,
                status=Payout.Status.AWAITING_CONFIRMATION,
            ).count(),
            1,
        )
        self.assertEqual(
            Payout.objects.filter(ajo_round=self.first_round).count(),
            1,
        )

    def test_contribution_verification_racing_with_payout_recording_is_safe(self):
        # Leave exactly one participant's contribution pending. If payout
        # recording acquires the group/cycle/round locks first, it must reject
        # the underfunded round. If verification commits first, payout may
        # proceed. Neither ordering may create an underfunded payout.
        pending_submission = None
        for participant, actor, reference in (
            (self.owner_participant, self.owner, "VERIFY-RACE-OWNER"),
            (self.member_participant, self.member, "VERIFY-RACE-MEMBER"),
            (self.other_participant, self.other_user, "VERIFY-RACE-OTHER"),
        ):
            submission = self._submit(
                participant, actor, reference, "10000.00"
            )
            if participant == self.other_participant:
                pending_submission = submission
            else:
                verify_contribution_submission(
                    submission_id=submission.pk,
                    actor=self.owner,
                )

        def verify_pending(_index):
            return verify_contribution_submission(
                submission_id=pending_submission.pk,
                actor=self.owner,
            ).pk

        def record_payout_racing(_index):
            return record_payout(
                round_id=self.first_round.pk,
                actor=self.owner,
                amount=Decimal("30000.00"),
                transfer_reference="VERIFY-RACE-PAYOUT",
                payout_date=timezone.localdate(),
            ).pk

        results = self._concurrently(
            lambda index: (
                verify_pending(index)
                if index == 0
                else record_payout_racing(index)
            )
        )

        # Verification is valid in either lock ordering. Payout is valid only
        # if it observes the committed verification and fully funded round.
        self.assertEqual(results[0][0], "ok")
        self.assertIn(results[1][0], {"ok", "rejected"})

        pending_submission.refresh_from_db()
        self.assertEqual(
            pending_submission.status,
            ContributionSubmission.Status.VERIFIED,
        )

        payout_attempts = Payout.objects.filter(
            ajo_round=self.first_round
        )
        if results[1][0] == "ok":
            self.assertEqual(payout_attempts.count(), 1)
            payout = payout_attempts.get()
            self.assertEqual(
                payout.status,
                Payout.Status.AWAITING_CONFIRMATION,
            )
            self.assertEqual(payout.amount, Decimal("30000.00"))
        else:
            self.assertEqual(payout_attempts.count(), 0)

        # Once verification has committed, the round must be fully funded.
        funding = get_round_funding_summary(round_id=self.first_round.pk)
        self.assertTrue(funding["is_fully_funded"])
        self.assertEqual(funding["outstanding_amount"], Decimal("0.00"))

    def test_concurrent_round_advancement_does_not_skip_a_round(self):
        results = self._concurrently(
            lambda _index: advance_round(
                cycle_id=self.cycle.pk,
                actor=self.owner,
            ).pk
        )

        self.assertEqual(
            sorted(result[0] for result in results),
            ["ok", "rejected"],
        )
        self.first_round.refresh_from_db()
        self.rounds[1].refresh_from_db()
        self.rounds[2].refresh_from_db()
        self.cycle.refresh_from_db()

        self.assertEqual(self.first_round.status, AjoRound.Status.COMPLETED)
        self.assertEqual(self.rounds[1].status, AjoRound.Status.ACTIVE)
        self.assertEqual(self.rounds[2].status, AjoRound.Status.UPCOMING)
        self.assertEqual(self.cycle.status, AjoCycle.Status.ACTIVE)
