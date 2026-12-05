from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db.models import Q
from .models import AjoGroup, AjoCycle, GroupMembership, CycleParticipant, Payout
from .validators import validate_contribution_evidence
from decimal import Decimal

class AjoGroupForm(forms.ModelForm):

    class Meta:
        model = AjoGroup
        fields = [
            "name",
            "description",
            "contribution_amount",
            "frequency",
            "max_members",
            "start_date",
            "payout_method",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Family Monthly Ajo",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Describe the purpose of this group",
            }),
            "contribution_amount": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0.01",
                "step": "0.01",
                "placeholder": "e.g. 50000",
            }),
            "frequency": forms.Select(attrs={
                "class": "form-select",
            }),
            "max_members": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "2",
            }),
            "start_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "payout_method": forms.Select(attrs={
                "class": "form-select",
            }),
        }

class AjoGroupCreationForm(AjoGroupForm):

    onboarding_type = forms.ChoiceField(
        choices=AjoCycle.OnboardingType.choices,
        initial=AjoCycle.OnboardingType.NEW,
        label="How would you like to start?",
        help_text="Choose whether this is a new Ajo or an arrangement already running elsewhere.",
        widget=forms.Select(attrs={
            "class": "form-select",
        })
    )
    owner_participates = forms.BooleanField(
        required=False,
        initial=True,
        label="I also want to participate in this Ajo",
        help_text=(
            "Uncheck this if you only want to manage the group "
            "without participating in its rotation."
        ),
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input",
        }),
    )

    class Meta(AjoGroupForm.Meta):
        pass

class AjoCycleForm(forms.ModelForm):

    participants = forms.ModelMultipleChoiceField(
        queryset=GroupMembership.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label="Select cycle participants",
        help_text=(
            "Select at least two participants. "
            "You can include yourself if you also want to participate."
        )
    )

    class Meta:
        model = AjoCycle

        fields = [
            "contribution_amount",
            "frequency",
            "payout_method",
            "start_date",
        ]

        widgets = {
            "contribution_amount": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0.01",
                "step": "0.01",
                "placeholder": "e.g. 50000",
            }),

            "frequency": forms.Select(attrs={
                "class": "form-select",
            }),

            "payout_method": forms.Select(attrs={
                "class": "form-select",
            }),

            "start_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
        }

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.group = group

        if group:
            self.fields["participants"].queryset = (
                GroupMembership.objects
                .filter(
                    group=group,
                    status=GroupMembership.Status.APPROVED,
                )
                .select_related("user")
                .order_by("joined_at")
            )

            if group.owner_participates_by_default:
                owner_membership = self.fields["participants"].queryset.filter(
                    user=group.owner,
                    role=GroupMembership.Role.OWNER,
                ).first()

                if owner_membership:
                    self.fields["participants"].initial = [
                        owner_membership.pk
                    ]

    def clean_participants(self):
        participants = self.cleaned_data["participants"]

        if participants.count() < 2:
            raise forms.ValidationError(
                "A cycle must have at least two participants."
            )

        if self.group and participants.count() > self.group.max_members:
            raise forms.ValidationError(
                "The selected participants exceed the group's maximum membership."
            )

        return participants

class ActivateNewCycleForm(forms.Form):
    already_paid_participants = forms.ModelMultipleChoiceField(
        queryset=CycleParticipant.objects.none(),
        required=False,
        label="Members who have already received their payout",
        help_text="Select only participants who have already received their turn.",
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, cycle=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cycle = cycle
        if cycle:
            self.fields["already_paid_participants"].queryset = (
                CycleParticipant.objects
                .filter(
                    cycle=cycle,
                    status=CycleParticipant.Status.ACTIVE,
                )
                .select_related("membership__user")
                .order_by("payout_position")
            )

    def clean(self):
        cleaned_data = super().clean()
        paid = cleaned_data.get("already_paid_participants")

        # Selecting at least one person means Basic migration.
        # Leaving every box clear means start tracking from AjoCircle.
        if self.cycle and paid is not None and paid.exists():
            participant_count = self.cycle.participants.filter(
                status=CycleParticipant.Status.ACTIVE
            ).count()
            if paid.count() >= participant_count:
                self.add_error(
                    "already_paid_participants",
                    "At least one participant must remain for the live Ajo rotation.",
                )
        return cleaned_data

    first_payout_date = forms.DateField(
        label="First scheduled payout date",
        required=True,
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
        help_text=(
            "Choose today or a future date for the first scheduled payout."
        ),
    )

    def clean_first_payout_date(self):
        first_payout_date = self.cleaned_data["first_payout_date"]

        if first_payout_date < timezone.localdate():
            raise forms.ValidationError(
                "The first payout date cannot be in the past."
            )

        return first_payout_date

class GroupPaymentDetailsForm(forms.Form):
    bank_name = forms.CharField(
        max_length=100,
        label="Bank name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Access Bank",
        }),
    )

    account_name = forms.CharField(
        max_length=150,
        label="Account name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter the account holder's name",
        }),
    )

    account_number = forms.CharField(
        max_length=10,
        min_length=10,
        label="Account number",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "10-digit account number",
            "inputmode": "numeric",
            "autocomplete": "off",
        }),
    )

    reason = forms.CharField(
        max_length=255,
        label="Reason for setting or changing these details",
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Explain why these payment details are being added or changed.",
        }),
    )
    current_password = forms.CharField(
        label="Confirm your current password",
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your current password",
            "autocomplete": "current-password",
        }),
    )

    def clean_account_number(self):
        account_number = self.cleaned_data["account_number"].strip()

        if not account_number.isdigit() or len(account_number) != 10:
            raise forms.ValidationError(
                "Enter a valid 10-digit Nigerian bank account number."
            )

        return account_number

    def clean_bank_name(self):
        return self.cleaned_data["bank_name"].strip()

    def clean_account_name(self):
        account_name = " ".join(self.cleaned_data["account_name"].split())
        if self.user:
            expected_name = " ".join(self.user.full_name.split())
            if account_name.casefold() != expected_name.casefold():
                raise forms.ValidationError(
                    "The bank account name must match your AjoCircle full name. "
                    "Update your profile name first if it is incorrect."
                )
        return account_name

    def clean_reason(self):
        return self.cleaned_data["reason"].strip()

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_current_password(self):
        password = self.cleaned_data["current_password"]

        if not self.user or not self.user.check_password(password):
            raise forms.ValidationError(
                "The password you entered is incorrect."
            )

        return password


import os
from decimal import Decimal

class ContributionSubmissionForm(forms.Form):

    amount = forms.DecimalField(
        label="Amount transferred",
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 25000",
            "min": "0.01",
            "step": "0.01",
        }),
        help_text="You can submit a partial contribution.",
    )

    payment_reference = forms.CharField(
        label="Transaction reference",
        max_length=150,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your bank transaction reference",
            "autocomplete": "off",
        }),
    )

    evidence = forms.FileField(
        label="Payment evidence (optional)",
        required=False,
        validators=[validate_contribution_evidence],
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": ".jpg,.jpeg,.png,.pdf",
        }),
        help_text="Upload a JPG, PNG or PDF. Maximum size: 5 MB.",
    )

    def clean_payment_reference(self):
        reference = self.cleaned_data["payment_reference"].strip()

        if not reference:
            raise forms.ValidationError(
                "Enter your transaction reference."
            )

        return reference

    def clean_evidence(self):
        evidence = self.cleaned_data.get("evidence")

        if not evidence:
            return evidence

        if evidence.size > 5 * 1024 * 1024:
            raise forms.ValidationError(
                "Evidence must not exceed 5 MB."
            )

        extension = os.path.splitext(evidence.name)[1].lower()

        allowed_extensions = {".jpg", ".jpeg", ".png", ".pdf"}

        if extension not in allowed_extensions:
            raise forms.ValidationError(
                "Only JPG, PNG and PDF files are accepted."
            )

        return evidence

class ContributionRejectionForm(forms.Form):
    reason = forms.CharField(
        label="Reason for rejection",
        min_length=5,
        max_length=1000,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Explain why this payment could not be verified.",
        }),
    )

    def clean_reason(self):
        reason = self.cleaned_data["reason"].strip()
        if len(reason) < 5:
            raise forms.ValidationError(
                "Please provide a clear rejection reason."
            )
        return reason

class PayoutDisputeResolutionForm(forms.Form):
    outcome = forms.ChoiceField(
        choices=[
            (Payout.Status.FAILED, "Transfer failed"),
            (Payout.Status.REVERSED, "Transfer was reversed"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    resolution_note = forms.CharField(
        min_length=5,
        max_length=1000,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Explain what happened and what the member should expect next.",
        }),
    )


class PayoutRecordForm(forms.Form):

    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        label="Payout amount",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "min": "0.01",
            "step": "0.01",
            "placeholder": "Enter the full payout amount",
        }),
    )

    transfer_reference = forms.CharField(
        max_length=150,
        label="Bank transfer reference",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter the transaction reference",
        }),
    )

    payout_date = forms.DateField(
        label="Transfer date",
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
    )

    evidence = forms.FileField(
        required=False,
        label="Transfer evidence (optional)",
        help_text="Accepted formats: JPG, JPEG, PNG or PDF. Maximum size: 5MB.",
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": ".jpg,.jpeg,.png,.pdf",
        }),
    )

    def clean_transfer_reference(self):
        reference = self.cleaned_data["transfer_reference"].strip()

        if not reference:
            raise forms.ValidationError(
                "A bank transfer reference is required."
            )

        return reference

    def clean_payout_date(self):
        payout_date = self.cleaned_data["payout_date"]

        if payout_date > timezone.localdate():
            raise forms.ValidationError(
                "The transfer date cannot be in the future."
            )

        return payout_date

    def clean_evidence(self):
        evidence = self.cleaned_data.get("evidence")

        if evidence:
            validate_contribution_evidence(evidence)

        return evidence

class ExistingAjoParticipantsForm(forms.Form):
    participants = forms.ModelMultipleChoiceField(
        queryset=GroupMembership.objects.none(),
        required=False,
        label="Add approved members",
        help_text="Select the approved group members who should join this existing Ajo cycle.",
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, cycle=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cycle = cycle

        if cycle:
            self.fields["participants"].queryset = (
                GroupMembership.objects
                .filter(
                    group=cycle.group,
                    status=GroupMembership.Status.APPROVED,
                )
                .filter(
                    Q(cycle_participations__isnull=True)
                    | Q(
                        cycle_participations__cycle=cycle,
                        cycle_participations__status=CycleParticipant.Status.WITHDRAWN,
                    )
                )
                .select_related("user")
                .order_by("joined_at")
                .distinct()
            )

    def clean_participants(self):
        selected = self.cleaned_data["participants"]

        if not self.cycle:
            raise forms.ValidationError("A valid Ajo cycle is required.")

        existing_count = self.cycle.participants.filter(
            status="active",
        ).count()

        total_count = existing_count + selected.count()

        if total_count < 2:
            raise forms.ValidationError(
                "An Ajo cycle must have at least two active participants."
            )

        if total_count > self.cycle.group.max_members:
            raise forms.ValidationError(
                "The selected participants exceed the group's maximum membership."
            )

        return selected

class HistoricalImportSetupForm(forms.Form):
    paid_participants = forms.ModelMultipleChoiceField(
        queryset=CycleParticipant.objects.none(),
        required=False,
        label="Participants who have already received a payout",
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, cycle=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cycle = cycle
        if cycle:
            self.fields["paid_participants"].queryset = (
                CycleParticipant.objects.filter(
                    cycle=cycle,
                    status=CycleParticipant.Status.ACTIVE,
                )
                .select_related("membership__user")
                .order_by("payout_position")
            )

    def clean_paid_participants(self):
        paid = self.cleaned_data["paid_participants"]
        if not self.cycle:
            raise forms.ValidationError("A valid Ajo cycle is required.")
        participant_count = self.cycle.participants.filter(
            status=CycleParticipant.Status.ACTIVE
        ).count()
        if paid.count() >= participant_count:
            raise forms.ValidationError(
                "At least one participant must remain for the live rotation."
            )
        return paid


class HistoricalPayoutForm(forms.Form):
    amount = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    payout_date = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    reference = forms.CharField(
        required=False,
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def clean_payout_date(self):
        value = self.cleaned_data["payout_date"]
        if value > timezone.localdate():
            raise forms.ValidationError("A historical payout date cannot be in the future.")
        return value


class HistoricalReviewForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[("confirm", "Confirm records"), ("dispute", "Dispute records")],
        widget=forms.RadioSelect,
    )
    dispute_reason = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("decision") == "dispute" and not cleaned.get("dispute_reason", "").strip():
            self.add_error("dispute_reason", "Explain what is incorrect before submitting a dispute.")
        return cleaned


class HistoricalContributionForm(forms.Form):
    participant = forms.ModelChoiceField(
        queryset=CycleParticipant.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    amount = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    contribution_date = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    reference = forms.CharField(
        required=False,
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def __init__(
        self,
        *args,
        cycle=None,
        participant_choices=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        if cycle:
            self.fields["participant"].queryset = (
                CycleParticipant.objects.filter(
                    cycle=cycle,
                    status=CycleParticipant.Status.ACTIVE,
                )
                .select_related("membership__user")
                .order_by("payout_position")
            )
        if participant_choices is not None:
            self.fields["participant"].choices = participant_choices

    def clean_contribution_date(self):
        value = self.cleaned_data["contribution_date"]
        if value > timezone.localdate():
            raise forms.ValidationError("A historical contribution date cannot be in the future.")
        return value


class HistoricalDisputeResolutionForm(forms.Form):
    resolution_note = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        label="How was this dispute addressed?",
    )
