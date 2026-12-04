from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from groups.models import (
    AjoGroup, GroupMembership, AjoCycle, CycleParticipant, AjoRound,
    ContributionSubmission, Payout,
)
from groups.services import (
    submit_contribution, verify_contribution_submission,
    reject_contribution_submission, record_payout, confirm_payout,
    dispute_payout, resolve_payout_dispute,
)

from .permissions import IsVerifiedActiveUser
from .serializers import (
    CurrentUserSerializer, GroupSerializer, MembershipSerializer,
    CycleSerializer, ParticipantSerializer, RoundSerializer,
    ContributionSerializer, ContributionCreateSerializer,
    ContributionRejectSerializer, PayoutSerializer, PayoutCreateSerializer,
    PayoutDisputeSerializer, PayoutResolutionSerializer,
)


class InternalAPIView(APIView):
    permission_classes = [IsAuthenticated, IsVerifiedActiveUser]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    @staticmethod
    def service_call(function, **kwargs):
        try:
            return function(**kwargs)
        except DjangoValidationError as exc:
            raise ValidationError(getattr(exc, "message_dict", None) or exc.messages)


class CurrentUserView(InternalAPIView):
    def get(self, request):
        return Response({"data": CurrentUserSerializer(request.user).data})


def accessible_groups(user):
    requester_membership = GroupMembership.objects.filter(user=user).only(
        "id", "group_id", "status"
    )
    return (
        AjoGroup.objects.filter(
            Q(owner=user) |
            Q(memberships__user=user, memberships__status=GroupMembership.Status.APPROVED)
        )
        .distinct()
        .prefetch_related(
            Prefetch(
                "memberships",
                queryset=requester_membership,
                to_attr="api_requester_memberships",
            )
        )
    )


def require_group_access(group_id, user):
    return get_object_or_404(accessible_groups(user), pk=group_id)


def require_group_owner(group, user):
    if group.owner_id != user.pk:
        raise PermissionDenied("Only the group owner can perform this action.")


def require_cycle_access(group, cycle_id, user):
    """
    Owners can inspect every cycle in their group. Members can inspect only
    cycles in which they are active participants.
    """
    cycles = group.cycles.all()
    if group.owner_id != user.pk:
        cycles = cycles.filter(
            participants__membership__user=user,
            participants__membership__status=GroupMembership.Status.APPROVED,
            participants__status=CycleParticipant.Status.ACTIVE,
        )
    return get_object_or_404(cycles.distinct(), pk=cycle_id)


class GroupListView(InternalAPIView):
    def get(self, request):
        groups = accessible_groups(request.user).select_related("owner")
        data = GroupSerializer(groups, many=True, context={"request": request}).data
        return Response({"data": data})


class GroupDetailView(InternalAPIView):
    def get(self, request, group_id):
        group = require_group_access(group_id, request.user)
        return Response({"data": GroupSerializer(group, context={"request": request}).data})


class GroupMembershipListView(InternalAPIView):
    def get(self, request, group_id):
        group = require_group_access(group_id, request.user)
        memberships = group.memberships.select_related("user")
        if group.owner_id != request.user.pk:
            memberships = memberships.filter(
                user=request.user, status=GroupMembership.Status.APPROVED
            )
        return Response({"data": MembershipSerializer(memberships, many=True).data})


class CycleListView(InternalAPIView):
    def get(self, request, group_id):
        group = require_group_access(group_id, request.user)
        cycles = group.cycles.all()
        if group.owner_id != request.user.pk:
            cycles = cycles.filter(
                participants__membership__user=request.user,
                participants__membership__status=GroupMembership.Status.APPROVED,
                participants__status=CycleParticipant.Status.ACTIVE,
            )
        cycles = cycles.distinct().prefetch_related("participants__membership__user")
        data = CycleSerializer(cycles, many=True).data
        return Response({"data": data})


class CycleDetailView(InternalAPIView):
    def get(self, request, group_id, cycle_id):
        group = require_group_access(group_id, request.user)
        cycle = require_cycle_access(group, cycle_id, request.user)
        participants = cycle.participants.select_related("membership__user")
        return Response({
            "data": CycleSerializer(cycle).data,
            "participants": ParticipantSerializer(participants, many=True).data,
        })


class RoundListView(InternalAPIView):
    def get(self, request, group_id, cycle_id):
        group = require_group_access(group_id, request.user)
        cycle = require_cycle_access(group, cycle_id, request.user)
        rounds = cycle.rounds.select_related("participant__membership__user")
        return Response({"data": RoundSerializer(rounds, many=True).data})


class ContributionListCreateView(InternalAPIView):
    def get(self, request, group_id):
        group = require_group_access(group_id, request.user)
        submissions = ContributionSubmission.objects.filter(
            ajo_round__cycle__group=group
        ).select_related("ajo_round", "participant__membership__user")
        if group.owner_id != request.user.pk:
            submissions = submissions.filter(participant__membership__user=request.user)
        return Response({"data": ContributionSerializer(submissions, many=True).data})

    def post(self, request, group_id):
        group = require_group_access(group_id, request.user)
        serializer = ContributionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        round_id = serializer.validated_data["round_id"]
        ajo_round = get_object_or_404(
            AjoRound.objects.select_related("cycle"),
            pk=round_id, cycle__group=group,
        )
        participant = get_object_or_404(
            CycleParticipant,
            cycle=ajo_round.cycle,
            membership__group=group,
            membership__user=request.user,
            membership__status=GroupMembership.Status.APPROVED,
            status=CycleParticipant.Status.ACTIVE,
        )
        submission = self.service_call(
            submit_contribution,
            round_id=ajo_round.pk,
            participant_id=participant.pk,
            actor=request.user,
            amount=serializer.validated_data["amount"],
            payment_reference=serializer.validated_data["payment_reference"],
            evidence=serializer.validated_data.get("evidence"),
        )
        return Response(
            {"data": ContributionSerializer(submission).data},
            status=status.HTTP_201_CREATED,
        )


class ContributionReviewView(InternalAPIView):
    def post(self, request, group_id, submission_id, action):
        group = require_group_access(group_id, request.user)
        require_group_owner(group, request.user)
        submission = get_object_or_404(
            ContributionSubmission,
            pk=submission_id,
            ajo_round__cycle__group=group,
        )
        if action == "verify":
            result = self.service_call(
                verify_contribution_submission,
                submission_id=submission.pk, actor=request.user,
            )
        elif action == "reject":
            serializer = ContributionRejectSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            result = self.service_call(
                reject_contribution_submission,
                submission_id=submission.pk, actor=request.user,
                reason=serializer.validated_data["reason"],
            )
        else:
            raise ValidationError("Unsupported contribution review action.")
        return Response({"data": ContributionSerializer(result).data})


class PayoutListCreateView(InternalAPIView):
    def get(self, request, group_id):
        group = require_group_access(group_id, request.user)
        payouts = Payout.objects.filter(
            ajo_round__cycle__group=group
        ).select_related("ajo_round__participant__membership__user")
        if group.owner_id != request.user.pk:
            payouts = payouts.filter(
                ajo_round__participant__membership__user=request.user
            )
        return Response({"data": PayoutSerializer(payouts, many=True).data})

    def post(self, request, group_id):
        group = require_group_access(group_id, request.user)
        require_group_owner(group, request.user)
        serializer = PayoutCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ajo_round = get_object_or_404(
            AjoRound,
            pk=serializer.validated_data["round_id"],
            cycle__group=group,
        )
        payout = self.service_call(
            record_payout,
            round_id=ajo_round.pk, actor=request.user,
            amount=serializer.validated_data["amount"],
            transfer_reference=serializer.validated_data["transfer_reference"],
            payout_date=serializer.validated_data["payout_date"],
            evidence=serializer.validated_data.get("evidence"),
        )
        return Response({"data": PayoutSerializer(payout).data}, status=status.HTTP_201_CREATED)


class PayoutRecipientActionView(InternalAPIView):
    def post(self, request, group_id, payout_id, action):
        group = require_group_access(group_id, request.user)
        payout = get_object_or_404(
            Payout.objects.select_related("ajo_round__cycle"),
            pk=payout_id, ajo_round__cycle__group=group,
        )
        if action == "confirm":
            result = self.service_call(confirm_payout, payout_id=payout.pk, actor=request.user)
        elif action == "dispute":
            serializer = PayoutDisputeSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            result = self.service_call(
                dispute_payout, payout_id=payout.pk, actor=request.user,
                reason=serializer.validated_data["reason"],
            )
        elif action == "resolve":
            require_group_owner(group, request.user)
            serializer = PayoutResolutionSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            result = self.service_call(
                resolve_payout_dispute, payout_id=payout.pk, actor=request.user,
                outcome=serializer.validated_data["outcome"],
                resolution_note=serializer.validated_data["resolution_note"],
            )
        else:
            raise ValidationError("Unsupported payout action.")
        return Response({"data": PayoutSerializer(result).data})
