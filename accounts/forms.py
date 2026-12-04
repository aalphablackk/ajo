
from django import forms
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.contrib.auth.password_validation import validate_password

from .models import AjoOwnerAccessRequest, User, normalize_phone_number


def clean_legal_full_name(value):
    """Require a real-looking first and last name; preserve culturally valid punctuation."""
    value = " ".join((value or "").split())
    parts = value.split(" ")
    if len(parts) < 2 or any(
        not any(character.isalpha() for character in part)
        or any(not (character.isalpha() or character in {"'", "’", "-", "."}) for character in part)
        for part in parts
    ):
        raise forms.ValidationError(
            "Enter your correct full name as it appears on your bank account, including at least your first and last name."
        )
    return value


# Admin user creation form
class UserCreationForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput,
    )

    class Meta:
        model = User
        fields = ("email", "full_name", "phone_number")

    def clean_full_name(self):
        return clean_legal_full_name(self.cleaned_data.get("full_name"))

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get("phone_number")
        try:
            phone_number = normalize_phone_number(phone_number)
        except ValueError as exc:
            raise forms.ValidationError(str(exc))

        existing_numbers = User.objects.filter(phone_number=phone_number)
        if self.instance.pk:
            existing_numbers = existing_numbers.exclude(pk=self.instance.pk)

        if phone_number and existing_numbers.exists():
            raise forms.ValidationError(
                "This phone number is already linked to another account."
            )
        return phone_number

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Passwords do not match.")

        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

        return user


# Admin user editing form
class UserChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField()

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get("phone_number")
        try:
            phone_number = normalize_phone_number(phone_number)
        except ValueError as exc:
            raise forms.ValidationError(str(exc))

        if phone_number and User.objects.filter(phone_number=phone_number).exclude(
            pk=getattr(self.instance, "pk", None)
        ).exists():
            raise forms.ValidationError(
                "This phone number is already linked to another account."
            )
        return phone_number


    class Meta:
        model = User
        fields = "__all__"


# Public registration form
class RegistrationForm(forms.ModelForm):
    full_name = forms.CharField(
        label="Full legal name",
        max_length=150,
        help_text="Enter your correct first and last name as shown on your bank account.",
    )

    phone_number = forms.CharField(
        label="Phone number",
        required=True,
        max_length=20,
        help_text="Enter your number, for example 08012345678 or +2348012345678.",
        widget=forms.TextInput(attrs={
            "placeholder": "08012345678",
            "autocomplete": "tel",
        }),
    )

    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
    )

    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput,
    )

    class Meta:
        model = User
        fields = ("email", "full_name", "phone_number")

    def clean_full_name(self):
        return clean_legal_full_name(self.cleaned_data.get("full_name"))

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get("phone_number")
        try:
            phone_number = normalize_phone_number(phone_number)
        except ValueError as exc:
            raise forms.ValidationError(str(exc))

        if phone_number and User.objects.filter(phone_number=phone_number).exists():
            raise forms.ValidationError(
                "This phone number is already linked to another account."
            )
        return phone_number

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists."
            )

        return email

    def clean_password1(self):
        password = self.cleaned_data.get("password1")

        if password:
            user = User(
                email=self.cleaned_data.get("email"),
                full_name=self.cleaned_data.get("full_name"),
            )
            validate_password(password, user)

        return password

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Passwords do not match.")

        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = user.email.strip().lower()
        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

        return user


class ProfileEditForm(forms.ModelForm):
    phone_number = forms.CharField(
        label="Phone number",
        required=True,
        max_length=20,
        help_text="Use a number you can be reached on, for example 08012345678.",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "08012345678",
            "autocomplete": "tel",
        }),
    )

    class Meta:
        model = User
        fields = ("full_name", "phone_number", "profile_picture")
        widgets = {
            "full_name": forms.TextInput(attrs={
                "class": "form-control",
                "autocomplete": "name",
            }),
            "profile_picture": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/jpeg,image/png,image/webp",
            }),
        }

    def clean_full_name(self):
        return clean_legal_full_name(self.cleaned_data.get("full_name"))

    def clean_phone_number(self):
        value = self.cleaned_data.get("phone_number")
        try:
            value = normalize_phone_number(value)
        except ValueError as exc:
            raise forms.ValidationError(str(exc))

        if User.objects.filter(phone_number=value).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(
                "This phone number is already linked to another account."
            )
        return value

    def clean_profile_picture(self):
        picture = self.cleaned_data.get("profile_picture")
        if picture and picture.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Choose an image smaller than 5 MB.")
        return picture


class AjoOwnerAccessRequestForm(forms.ModelForm):
    class Meta:
        model = AjoOwnerAccessRequest
        fields = ("full_name", "email", "phone_number", "reason", "experience")
        widgets = {
            "reason": forms.Textarea(attrs={"rows": 4}),
            "experience": forms.Textarea(attrs={"rows": 3}),
        }
        help_texts = {
            "reason": "Tell us why you want to create and manage an Ajo group.",
            "experience": "Optional. Tell us about any group or savings experience.",
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")
        if user and not self.is_bound:
            self.fields["full_name"].initial = user.full_name
            self.fields["email"].initial = user.email
            self.fields["phone_number"].initial = user.phone_number or ""

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean_phone_number(self):
        phone_number = self.cleaned_data["phone_number"]
        try:
            return normalize_phone_number(phone_number)
        except ValueError as exc:
            raise forms.ValidationError(str(exc))

