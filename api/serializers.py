from decimal import Decimal

from rest_framework import serializers

from groups.models import (
    AjoGroup,
    GroupMembership,
    AjoCycle,
    CycleParticipant,
    AjoRound,
    ContributionSubmission,
    Payout,
)


class CurrentUserSerializer(serializers.Serializer):
    """Expose only the account fields intended for the authenticated user."""
    id = serializers.IntegerField(read_only=True)
    email = serializers.EmailField(read_only=True)
    full_name = serializers.CharField(read_only=True)
    email_verified = serializers.BooleanField(read_only=True)


class GroupSerializer(serializers.ModelSerializer):
    owner_id = serializers.IntegerField(read_only=True)
    my_membership_status = serializers.SerializerMethodField()

    class Meta:
        model = AjoGroup
        fields = (
            "id", "name", "description", "owner_id",
            "contribution_amount", "frequency", "max_members",
            "start_date", "payout_method", "status",
            "created_at", "updated_at", "my_membership_status",
        )
        read_only_fields = fields

    def get_my_membership_status(self, obj):
        memberships = getattr(obj, "api_requester_memberships", None)
        if memberships is not None:
            return memberships[0].status if memberships else None

        user = self.context["request"].user
        membership = obj.memberships.filter(user=user).only("status").first()
        return membership.status if membership else None


class MembershipSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = GroupMembership
        fields = ("id", "user_id", "full_name", "email", "role", "status", "joined_at")
        read_only_fields = fields


class CycleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AjoCycle
        fields = (
            "id", "group_id", "cycle_number", "onboarding_type",
            "contribution_amount", "frequency", "payout_method",
            "start_date", "status", "rotation_confirmed_at", "created_at",
        )
        read_only_fields = fields


class ParticipantSerializer(serializers.ModelSerializer):
    membership_id = serializers.IntegerField(read_only=True)
    user_id = serializers.IntegerField(source="membership.user_id", read_only=True)
    full_name = serializers.CharField(source="membership.user.full_name", read_only=True)

    class Meta:
        model = CycleParticipant
        fields = ("id", "membership_id", "user_id", "full_name", "payout_position", "status")
        read_only_fields = fields


class RoundSerializer(serializers.ModelSerializer):
    participant_id = serializers.IntegerField(read_only=True)
    recipient_name = serializers.CharField(
        source="participant.membership.user.full_name", read_only=True
    )

    class Meta:
        model = AjoRound
        fields = (
            "id", "cycle_id", "round_number", "participant_id",
            "recipient_name", "record_source", "scheduled_date",
            "payout_date", "status", "contributions_open",
        )
        read_only_fields = fields


class ContributionSerializer(serializers.ModelSerializer):
    round_number = serializers.IntegerField(source="ajo_round.round_number", read_only=True)
    participant_id = serializers.IntegerField(read_only=True)
    participant_name = serializers.CharField(
        source="participant.membership.user.full_name", read_only=True
    )

    class Meta:
        model = ContributionSubmission
        fields = (
            "id", "ajo_round_id", "round_number", "participant_id",
            "participant_name", "amount", "payment_reference",
            "status", "submitted_at", "reviewed_at", "rejection_reason",
        )
        read_only_fields = fields


class ContributionCreateSerializer(serializers.Serializer):
    round_id = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    payment_reference = serializers.CharField(max_length=150)
    evidence = serializers.FileField(required=False, allow_null=True)


class ContributionRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=5)


class PayoutSerializer(serializers.ModelSerializer):
    round_number = serializers.IntegerField(source="ajo_round.round_number", read_only=True)
    recipient_id = serializers.IntegerField(
        source="ajo_round.participant.membership.user_id", read_only=True
    )
    recipient_name = serializers.CharField(
        source="ajo_round.participant.membership.user.full_name", read_only=True
    )

    class Meta:
        model = Payout
        fields = (
            "id", "ajo_round_id", "round_number", "recipient_id",
            "recipient_name", "amount", "transfer_reference",
            "payout_date", "status", "recorded_at", "confirmed_at",
            "disputed_at", "dispute_reason", "resolved_at", "resolution_note",
        )
        read_only_fields = fields


class PayoutCreateSerializer(serializers.Serializer):
    round_id = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    transfer_reference = serializers.CharField(max_length=150)
    payout_date = serializers.DateField()
    evidence = serializers.FileField(required=False, allow_null=True)


class PayoutDisputeSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=5)


class PayoutResolutionSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=(("failed", "Failed"), ("reversed", "Reversed")))
    resolution_note = serializers.CharField(min_length=5)
