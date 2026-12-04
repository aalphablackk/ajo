from django import forms

from .models import SupportTicket, SupportMessage


class SupportTicketForm(forms.ModelForm):
    class Meta:
        model = SupportTicket
        fields = ("subject", "category", "description")
        widgets = {
            "subject": forms.TextInput(attrs={"class": "form-control", "maxlength": 160}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={
                "class": "form-control", "rows": 6,
                "placeholder": "Describe what happened and what you need help with.",
            }),
        }

    def clean_subject(self):
        subject = " ".join(self.cleaned_data["subject"].split())
        if len(subject) < 5:
            raise forms.ValidationError("Enter a more descriptive subject.")
        return subject

    def clean_description(self):
        description = self.cleaned_data["description"].strip()
        if len(description) < 20:
            raise forms.ValidationError("Please provide at least 20 characters so we can understand the issue.")
        return description


class SupportReplyForm(forms.ModelForm):
    class Meta:
        model = SupportMessage
        fields = ("message",)
        widgets = {
            "message": forms.Textarea(attrs={
                "class": "form-control", "rows": 4,
                "placeholder": "Write your reply...",
            }),
        }

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if len(message) < 2:
            raise forms.ValidationError("Your reply is too short.")
        return message
