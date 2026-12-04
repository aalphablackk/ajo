
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
import uuid
from django.core.exceptions import ValidationError
from .validators import validate_contribution_evidence
from .storage import private_evidence_storage

class AjoGroup(models.Model):

    class Frequency(models.TextChoices):
        DAILY = "daily", "Daily"
        WEEKLY = "weekly", "Weekly"
        BIWEEKLY = "biweekly", "Every two weeks"
        MONTHLY = "monthly", "Monthly"

    class PayoutMethod(models.TextChoices):
        MANUAL = "manual", "Manual"
        RANDOM = "random", "Random"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        OPEN = "open", "Open for members"
        CLOSED = "closed", "Closed to new members"
        READY = "ready", "Ready to start"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_ajo_groups"
    )

    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    contribution_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    frequency = models.CharField(
        max_length=10,
        choices=Frequency.choices,
        default=Frequency.MONTHLY
    )

    max_members = models.PositiveIntegerField(
        validators=[MinValueValidator(2)]
    )

    start_date = models.DateField(
        blank=True,
        null=True
    )

    payout_method = models.CharField(
        max_length=10,
        choices=PayoutMethod.choices,
        default=PayoutMethod.MANUAL
    )

    owner_participates_by_default = models.BooleanField(
        default=True,
        help_text="Whether the owner wants to participate in future Ajo cycles."
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT
    )
    invitation_token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    invitation_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class GroupMembership(models.Model):

    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MEMBER = "member", "Member"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        REMOVED = "removed", "Removed"

    group = models.ForeignKey(
        AjoGroup,
        on_delete=models.CASCADE,
        related_name="memberships"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ajo_memberships"
    )

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.MEMBER
    )

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING
    )

    joined_at = models.DateTimeField(auto_now_add=True)

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="reviewed_memberships"
    )

    reviewed_at = models.DateTimeField(
        blank=True,
        null=True
    )
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="removed_ajo_memberships"
    )

    removed_at = models.DateTimeField(
        blank=True,
        null=True
    )

    removal_reason = models.CharField(
        max_length=255,
        blank=True
    )

    class Meta:
        ordering = ["joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "user"],
                name="unique_user_per_ajo_group"
            )
        ]

    def __str__(self):
        return f"{self.user} - {self.group}"

class GroupMembershipHistory(models.Model):

    class EventType(models.TextChoices):
        REMOVED = "removed", "Removed"
        REJOINED = "rejoined", "Rejoined"

    membership = models.ForeignKey(
        GroupMembership,
        on_delete=models.CASCADE,
        related_name="history"
    )

    event_type = models.CharField(
        max_length=10,
        choices=EventType.choices
    )

    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="ajo_membership_events"
    )

    reason = models.CharField(
        max_length=255,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.membership.user} - {self.get_event_type_display()}"


class AjoCycle(models.Model):

    class OnboardingType(models.TextChoices):
        NEW = "new", "New Ajo"
        EXISTING = "existing", "Existing Ajo"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SETUP = "setup", "Setting up"
        READY = "ready", "Ready to start"
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    group = models.ForeignKey(
        AjoGroup,
        on_delete=models.CASCADE,
        related_name="cycles"
    )

    cycle_number = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    onboarding_type = models.CharField(
        max_length=10,
        choices=OnboardingType.choices,
        default=OnboardingType.NEW
    )

    contribution_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    frequency = models.CharField(
        max_length=10,
        choices=AjoGroup.Frequency.choices,
        default=AjoGroup.Frequency.MONTHLY
    )

    payout_method = models.CharField(
        max_length=10,
        choices=AjoGroup.PayoutMethod.choices,
        default=AjoGroup.PayoutMethod.MANUAL
    )

    start_date = models.DateField(
        blank=True,
        null=True
    )

    rotation_confirmed_at = models.DateTimeField(
        blank=True,
        null=True
    )

    rotation_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="confirmed_ajo_rotations"
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["group", "cycle_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "cycle_number"],
                name="unique_cycle_number_per_group"
            )
        ]

    def __str__(self):
        return f"{self.group.name} - Cycle {self.cycle_number}"


class CycleParticipant(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACTIVE = "active", "Active"
        WITHDRAWN = "withdrawn", "Withdrawn"

    cycle = models.ForeignKey(
        AjoCycle,
        on_delete=models.CASCADE,
        related_name="participants"
    )

    membership = models.ForeignKey(
        GroupMembership,
        on_delete=models.PROTECT,
        related_name="cycle_participations"
    )

    payout_position = models.PositiveIntegerField(
        blank=True,
        null=True,
        validators=[MinValueValidator(1)]
    )

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING
    )

    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["payout_position", "joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["cycle", "membership"],
                name="unique_membership_per_cycle"
            ),
            models.UniqueConstraint(
                fields=["cycle", "payout_position"],
                name="unique_payout_position_per_cycle"
            ),
        ]

    def __str__(self):
        return f"{self.membership.user} - {self.cycle}"

class HistoricalImportBatch(models.Model):

    class MigrationMode(models.TextChoices):
        DETAILED = "detailed", "Full historical records"
        BASIC = "basic", "Basic migration"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        REVIEW = "review", "Awaiting member review"
        DISPUTED = "disputed", "Has disputed records"
        READY = "ready", "Ready for activation"
        COMPLETED = "completed", "Completed"

    cycle = models.OneToOneField(
        AjoCycle,
        on_delete=models.CASCADE,
        related_name="historical_import"
    )

    migration_mode = models.CharField(
        max_length=10,
        choices=MigrationMode.choices,
        default=MigrationMode.DETAILED,
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_historical_imports"
    )

    total_completed_rounds = models.PositiveIntegerField(default=0)

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Historical import - {self.cycle}"


class AjoRound(models.Model):

    class Status(models.TextChoices):
        UPCOMING = "upcoming", "Upcoming"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class RecordSource(models.TextChoices):
        HISTORICAL = "historical", "Imported historical record"
        PLATFORM = "platform", "Managed by AjoCircle"

    cycle = models.ForeignKey(
        AjoCycle,
        on_delete=models.CASCADE,
        related_name="rounds"
    )

    round_number = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    participant = models.ForeignKey(
        CycleParticipant,
        on_delete=models.PROTECT,
        related_name="payout_rounds"
    )

    record_source = models.CharField(
        max_length=12,
        choices=RecordSource.choices,
        default=RecordSource.PLATFORM
    )

    scheduled_date = models.DateField(
        blank=True,
        null=True
    )

    payout_date = models.DateField(
        blank=True,
        null=True
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.UPCOMING
    )
    contributions_open = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["round_number"]

        constraints = [
            models.UniqueConstraint(
                fields=["cycle", "round_number"],
                name="unique_round_number_per_cycle"
            )
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.participant_id and self.cycle_id:
            if self.participant.cycle_id != self.cycle_id:
                raise ValidationError({
                    "participant": "The selected participant must belong to this cycle."
                })

    def __str__(self):
        return f"{self.cycle} - Round {self.round_number}"

class HistoricalContribution(models.Model):

    batch = models.ForeignKey(
        HistoricalImportBatch,
        on_delete=models.CASCADE,
        related_name="contributions"
    )

    ajo_round = models.ForeignKey(
        AjoRound,
        on_delete=models.PROTECT,
        related_name="historical_contributions"
    )

    participant = models.ForeignKey(
        CycleParticipant,
        on_delete=models.PROTECT,
        related_name="historical_contributions"
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    contribution_date = models.DateField()

    reference = models.CharField(
        max_length=150,
        blank=True
    )

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["contribution_date"]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.batch_id and self.ajo_round_id:
            if self.batch.cycle_id != self.ajo_round.cycle_id:
                raise ValidationError(
                    "The round must belong to the import batch's cycle."
                )

        if self.participant_id and self.ajo_round_id:
            if self.participant.cycle_id != self.ajo_round.cycle_id:
                raise ValidationError(
                    "The contributor must belong to the round's cycle."
                )

        if self.ajo_round_id:
            if self.ajo_round.record_source != AjoRound.RecordSource.HISTORICAL:
                raise ValidationError(
                    "Historical contributions must belong to historical rounds."
                )

    def __str__(self):
        return f"{self.participant} - ₦{self.amount}"

class HistoricalPayout(models.Model):

    batch = models.ForeignKey(
        HistoricalImportBatch,
        on_delete=models.CASCADE,
        related_name="payouts"
    )

    ajo_round = models.ForeignKey(
        AjoRound,
        on_delete=models.PROTECT,
        related_name="historical_payouts"
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    payout_date = models.DateField()

    reference = models.CharField(
        max_length=150,
        blank=True
    )

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["payout_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["ajo_round"],
                name="unique_historical_payout_per_round",
            )
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.batch_id and self.ajo_round_id:
            if self.batch.cycle_id != self.ajo_round.cycle_id:
                raise ValidationError(
                    "The round must belong to the import batch's cycle."
                )

        if self.ajo_round_id:
            if self.ajo_round.record_source != AjoRound.RecordSource.HISTORICAL:
                raise ValidationError(
                    "Historical payouts must belong to historical rounds."
                )

    def __str__(self):
        return f"{self.ajo_round} - ₦{self.amount}"

class HistoricalRecordReview(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting review"
        CONFIRMED = "confirmed", "Confirmed"
        DISPUTED = "disputed", "Disputed"

    batch = models.ForeignKey(
        HistoricalImportBatch,
        on_delete=models.CASCADE,
        related_name="member_reviews"
    )

    participant = models.ForeignKey(
        CycleParticipant,
        on_delete=models.PROTECT,
        related_name="historical_reviews"
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING
    )

    dispute_reason = models.TextField(blank=True)

    resolution_note = models.TextField(blank=True)

    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="resolved_historical_reviews"
    )

    resolved_at = models.DateTimeField(
        blank=True,
        null=True
    )

    reviewed_at = models.DateTimeField(
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["batch", "participant"],
                name="unique_historical_review_per_member"
            )
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.batch_id and self.participant_id:
            if self.batch.cycle_id != self.participant.cycle_id:
                raise ValidationError(
                    "The participant must belong to the import batch's cycle."
                )

    def __str__(self):
        return f"{self.participant} - {self.get_status_display()}"
class HistoricalRecordReviewEventQuerySet(models.QuerySet):

    def update(self, **kwargs):
        raise ValidationError(
            "Historical review events cannot be modified."
        )

    def delete(self):
        raise ValidationError(
            "Historical review events cannot be deleted."
        )


class HistoricalRecordReviewEventManager(
    models.Manager.from_queryset(HistoricalRecordReviewEventQuerySet)
):
    pass
class HistoricalRecordReviewEvent(models.Model):

    class EventType(models.TextChoices):
        CONFIRMED = "confirmed", "Records confirmed"
        DISPUTED = "disputed", "Records disputed"
        RESOLVED = "resolved", "Dispute resolved"
        REVIEW_REQUESTED = "review_requested", "Review requested again"

    review = models.ForeignKey(
        HistoricalRecordReview,
        on_delete=models.PROTECT,
        related_name="events"
    )

    event_type = models.CharField(
        max_length=20,
        choices=EventType.choices
    )

    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historical_review_events"
    )

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
    objects = HistoricalRecordReviewEventManager()
    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Historical review events cannot be modified."
            )

        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Historical review events cannot be deleted."
        )

    def __str__(self):
        return f"{self.review} - {self.get_event_type_display()}"

class GroupPaymentDetails(models.Model):
    """
    Current bank account members should use when making
    contributions to this Ajo group.
    """

    group = models.OneToOneField(
        AjoGroup,
        on_delete=models.CASCADE,
        related_name="payment_details",
    )

    bank_name = models.CharField(max_length=100)
    account_name = models.CharField(max_length=150)

    account_number = models.CharField(
        max_length=10,
        validators=[
            RegexValidator(
                regex=r"^\d{10}$",
                message="Enter a valid 10-digit Nigerian bank account number.",
            )
        ],
    )

    version = models.PositiveIntegerField(default=1)

    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="updated_group_payment_details",
    )

    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.group.name} - {self.bank_name}"


class GroupPaymentDetailsHistory(models.Model):
    """
    Immutable record of each bank-account setup or change.
    """

    group = models.ForeignKey(
        AjoGroup,
        on_delete=models.PROTECT,
        related_name="payment_details_history",
    )

    version = models.PositiveIntegerField()

    old_bank_name = models.CharField(max_length=100, blank=True)
    old_account_name = models.CharField(max_length=150, blank=True)
    old_account_number = models.CharField(max_length=10, blank=True)

    new_bank_name = models.CharField(max_length=100)
    new_account_name = models.CharField(max_length=150)
    new_account_number = models.CharField(max_length=10)

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="group_payment_detail_changes",
    )

    reason = models.CharField(max_length=255)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "version"],
                name="unique_group_payment_detail_version",
            )
        ]
    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Payment details history records cannot be modified."
            )

        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Payment details history records cannot be deleted."
        )

    def __str__(self):
        return f"{self.group.name} - Account details v{self.version}"


class GroupNotification(models.Model):
    """
    Persistent in-app notification for an individual group member.
    """

    class NotificationType(models.TextChoices):
        PAYMENT_DETAILS_UPDATED = (
            "payment_details_updated",
            "Payment details updated",
        )

        MEMBERSHIP_REQUESTED = (
            "membership_requested",
            "New membership request",
        )

        MEMBERSHIP_APPROVED = (
            "membership_approved",
            "Membership approved",
        )

        MEMBERSHIP_REJECTED = (
            "membership_rejected",
            "Membership request declined",
        )

        MEMBER_REMOVED = (
            "member_removed",
            "Removed from group",
        )

        CYCLE_CREATED = (
            "cycle_created",
            "New cycle created",
        )

        ROTATION_CONFIRMED = (
            "rotation_confirmed",
            "Payout rotation confirmed",
        )

        CYCLE_ACTIVATED = (
            "cycle_activated",
            "Cycle activated",
        )

        ROUND_ACTIVATED = (
            "round_activated",
            "Payout round activated",
        )

        HISTORICAL_REVIEW_REQUESTED = (
            "historical_review_requested",
            "Historical records need review",
        )

        CYCLE_COMPLETED = (
            "cycle_completed",
            "Ajo cycle completed",
        )
        CONTRIBUTION_SUBMITTED = (
            "contribution_submitted",
            "New contribution submitted",
        )

        CONTRIBUTION_VERIFIED = (
            "contribution_verified",
            "Contribution verified",
        )

        CONTRIBUTION_REJECTED = (
            "contribution_rejected",
            "Contribution rejected",
        )

        CONTRIBUTION_REMINDER = (
            "contribution_reminder",
            "Contribution deadline reminder",
        )

        PAYOUT_RECORDED = (
            "payout_recorded",
            "Payout recorded",
        )

        PAYOUT_CONFIRMED = (
            "payout_confirmed",
            "Payout confirmed",
        )

        PAYOUT_DISPUTED = (
            "payout_disputed",
            "Payout disputed",
        )
        PAYOUT_FAILED = (
            "payout_failed",
            "Payout failed",
        )
        PAYOUT_REVERSED = (
            "payout_reversed",
            "Payout reversed",
        )

    group = models.ForeignKey(
        AjoGroup,
        on_delete=models.CASCADE,
        related_name="notifications",
    )

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ajo_notifications",
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="created_ajo_notifications",
    )

    notification_type = models.CharField(
        max_length=40,
        choices=NotificationType.choices,
    )

    title = models.CharField(max_length=150)
    message = models.CharField(max_length=255)

    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["recipient", "is_read", "-created_at"],
                name="ajo_notif_recipient_read_idx",
            )
        ]

    def __str__(self):
        return f"{self.recipient} - {self.title}"


class NotificationType(models.TextChoices):
    PAYMENT_DETAILS_UPDATED = (
        "payment_details_updated",
        "Payment details updated",
    )
    MEMBERSHIP_REQUESTED = (
        "membership_requested",
        "New membership request",
    )
    MEMBERSHIP_APPROVED = (
        "membership_approved",
        "Membership approved",
    )
    MEMBERSHIP_REJECTED = (
        "membership_rejected",
        "Membership request declined",
    )
    MEMBER_REMOVED = (
        "member_removed",
        "Removed from group",
    )
    CYCLE_CREATED = (
        "cycle_created",
        "New cycle created",
    )
    ROTATION_CONFIRMED = (
        "rotation_confirmed",
        "Payout rotation confirmed",
    )
    CYCLE_ACTIVATED = (
        "cycle_activated",
        "Cycle activated",
    )
    CONTRIBUTION_VERIFIED = (
        "contribution_verified",
        "Contribution verified",
    )

    CONTRIBUTION_REJECTED = (
        "contribution_rejected",
        "Contribution rejected",
    )
class ContributionReminder(models.Model):
    """
    Idempotency record for a scheduled contribution reminder.
    One participant can receive each reminder stage only once per round.
    """

    class ReminderType(models.TextChoices):
        UPCOMING = "upcoming", "Two days before deadline"
        DUE = "due", "Deadline day"
        OVERDUE = "overdue", "Three days after deadline"

    ajo_round = models.ForeignKey(
        AjoRound,
        on_delete=models.CASCADE,
        related_name="contribution_reminders",
    )
    participant = models.ForeignKey(
        CycleParticipant,
        on_delete=models.CASCADE,
        related_name="contribution_reminders",
    )
    reminder_type = models.CharField(
        max_length=10,
        choices=ReminderType.choices,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["ajo_round", "participant", "reminder_type"],
                name="unique_round_participant_reminder",
            )
        ]
        indexes = [
            models.Index(
                fields=["ajo_round", "reminder_type"],
                name="reminder_round_stage_idx",
            )
        ]

    def __str__(self):
        return (
            f"{self.ajo_round_id} - {self.participant_id} "
            f"- {self.reminder_type}"
        )


class ContributionSubmission(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting verification"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    ajo_round = models.ForeignKey(
        AjoRound,
        on_delete=models.PROTECT,
        related_name="contribution_submissions",
    )

    participant = models.ForeignKey(
        CycleParticipant,
        on_delete=models.PROTECT,
        related_name="contribution_submissions",
    )

    payment_details_history = models.ForeignKey(
        GroupPaymentDetailsHistory,
        on_delete=models.PROTECT,
        related_name="contribution_submissions",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )

    payment_reference = models.CharField(
        max_length=150,
    )

    evidence = models.FileField(
        storage=private_evidence_storage,
        upload_to="contribution_evidence/%Y/%m/",
        validators=[validate_contribution_evidence],
        blank=True,
        null=True,
    )

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )

    submitted_at = models.DateTimeField(auto_now_add=True)

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="reviewed_contribution_submissions",
    )

    reviewed_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    rejection_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        indexes = [
            models.Index(
                fields=["ajo_round", "status"],
                name="contrib_round_status_idx",
            ),
            models.Index(
                fields=["participant", "status"],
                name="contrib_part_status_idx",
            ),
        ]

    def clean(self):
        errors = {}

        if self.ajo_round_id and self.participant_id:
            if self.ajo_round.cycle_id != self.participant.cycle_id:
                errors["participant"] = (
                    "The participant must belong to the round's cycle."
                )

        if (
            self.payment_details_history_id
            and self.ajo_round_id
        ):
            if (
                self.payment_details_history.group_id
                != self.ajo_round.cycle.group_id
            ):
                errors["payment_details_history"] = (
                    "The payment details must belong to the round's group."
                )

        if self.status == self.Status.VERIFIED:
            if not self.reviewed_by_id or not self.reviewed_at:
                errors["status"] = (
                    "A verified submission must have a reviewer and review date."
                )

        if self.status == self.Status.REJECTED:
            if not self.reviewed_by_id or not self.reviewed_at:
                errors["status"] = (
                    "A rejected submission must have a reviewer and review date."
                )

            if not self.rejection_reason.strip():
                errors["rejection_reason"] = (
                    "A rejection reason is required."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.participant} - "
            f"₦{self.amount} - {self.get_status_display()}"
        )


class ContributionReviewEvent(models.Model):

    class Action(models.TextChoices):
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    submission = models.ForeignKey(
        ContributionSubmission,
        on_delete=models.PROTECT,
        related_name="review_events",
    )

    action = models.CharField(
        max_length=10,
        choices=Action.choices,
    )

    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="contribution_review_events",
    )

    reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return (
            f"{self.get_action_display()} - "
            f"{self.submission_id}"
        )


class Payout(models.Model):

    class Status(models.TextChoices):
        AWAITING_CONFIRMATION = (
            "awaiting_confirmation",
            "Awaiting recipient confirmation",
        )
        CONFIRMED = "confirmed", "Confirmed"
        DISPUTED = "disputed", "Disputed"
        FAILED = "failed", "Failed"
        REVERSED = "reversed", "Reversed"

    ajo_round = models.ForeignKey(
        AjoRound,
        on_delete=models.PROTECT,
        related_name="payout_attempts",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )

    transfer_reference = models.CharField(
        max_length=150,
    )

    payout_date = models.DateField()

    evidence = models.FileField(
        storage=private_evidence_storage,
        upload_to="payout_evidence/%Y/%m/",
        validators=[validate_contribution_evidence],
        blank=True,
        null=True,
    )

    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.AWAITING_CONFIRMATION,
    )

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_ajo_payouts",
    )

    recorded_at = models.DateTimeField(auto_now_add=True)

    confirmed_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    disputed_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    dispute_reason = models.TextField(blank=True)

    resolved_at = models.DateTimeField(blank=True, null=True)
    resolution_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-recorded_at"]

    def clean(self):
        errors = {}

        if self.ajo_round_id:
            if self.ajo_round.record_source != AjoRound.RecordSource.PLATFORM:
                errors["ajo_round"] = (
                    "Live payouts must belong to platform-managed rounds."
                )

        if self.status == self.Status.CONFIRMED:
            if not self.confirmed_at:
                errors["confirmed_at"] = (
                    "A confirmed payout must have a confirmation date."
                )

        if self.status == self.Status.DISPUTED:
            if not self.disputed_at:
                errors["disputed_at"] = (
                    "A disputed payout must have a dispute date."
                )

            if not self.dispute_reason.strip():
                errors["dispute_reason"] = (
                    "A reason is required when disputing a payout."
                )

        if self.status in {self.Status.FAILED, self.Status.REVERSED}:
            if not self.resolved_at:
                errors["resolved_at"] = (
                    "A failed or reversed payout must have a resolution date."
                )
            if len(self.resolution_note.strip()) < 5:
                errors["resolution_note"] = (
                    "A resolution note of at least 5 characters is required."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.ajo_round} - "
            f"₦{self.amount} - {self.get_status_display()}"
        )


class PayoutReviewEvent(models.Model):

    class Action(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        DISPUTED = "disputed", "Disputed"
        FAILED = "failed", "Marked as failed"
        REVERSED = "reversed", "Marked as reversed"

    payout = models.ForeignKey(
        Payout,
        on_delete=models.PROTECT,
        related_name="review_events",
    )

    action = models.CharField(
        max_length=10,
        choices=Action.choices,
    )

    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payout_review_events",
    )

    reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return (
            f"{self.get_action_display()} - "
            f"Payout {self.payout_id}"
        )
