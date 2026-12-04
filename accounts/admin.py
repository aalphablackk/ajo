from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .forms import UserCreationForm, UserChangeForm
from django.db import transaction
from django.utils import timezone

from .models import User, AjoOwnerAccessRequest
from .notifications import notify_owner_request_decision


@admin.register(User)
class UserAdmin(BaseUserAdmin):

    form = UserChangeForm
    add_form = UserCreationForm

    list_display = (
        "email",
        "full_name",
        "phone_number",
        "email_verified",
        "phone_verified",
        "is_active",
        "is_staff",
        "date_joined",
    )

    list_per_page = 50

    list_filter = (
        "is_active",
        "is_staff",
        "email_verified",
        "phone_verified",
    )

    search_fields = ("email", "full_name", "phone_number")
    ordering = ("-date_joined",)
    list_display_links = ("email",)
    readonly_fields = (
        "last_login",
        "date_joined",
        "updated_at",
    )

    fieldsets = (
        ("Account Information", {
            "fields": (
                "email",
                "full_name",
                "phone_number",
                "profile_picture",
            )
        }),
        ("Verification", {
            "fields": (
                "email_verified",
                "phone_verified",
            )
        }),
        ("Permissions", {
            "fields": (
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),
        ("Important Dates", {
            "fields": (
                "last_login",
                "date_joined",
                "updated_at",
            )
        }),
    )

    add_fieldsets = (
        ("Create Account", {
            "classes": ("wide",),
            "fields": (
                "email",
                "full_name",
                "phone_number",
                "password1",
                "password2",
                "is_active",
                "is_staff",
            ),
        }),
    )

    filter_horizontal = ("groups", "user_permissions")



@admin.register(AjoOwnerAccessRequest)
class AjoOwnerAccessRequestAdmin(admin.ModelAdmin):
    list_display = (
        "full_name", "email", "phone_number", "status", "created_at",
        "reviewed_by", "reviewed_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("full_name", "email", "phone_number", "user__email")
    list_select_related = ("user", "reviewed_by")
    list_per_page = 30
    readonly_fields = (
        "user", "full_name", "email", "phone_number", "reason", "experience",
        "status", "reviewed_by", "reviewed_at", "created_at", "updated_at",
    )
    fields = readonly_fields + ("admin_note",)
    actions = ("approve_requests", "reject_requests")

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Approve selected owner requests")
    def approve_requests(self, request, queryset):
        reviewed = 0
        request_ids = list(
            queryset.filter(status=AjoOwnerAccessRequest.Status.PENDING)
            .values_list("pk", flat=True)
        )
        for request_id in request_ids:
            with transaction.atomic():
                owner_request = (
                    AjoOwnerAccessRequest.objects.select_for_update()
                    .filter(pk=request_id, status=AjoOwnerAccessRequest.Status.PENDING)
                    .first()
                )
                if not owner_request:
                    continue
                owner_request.status = AjoOwnerAccessRequest.Status.APPROVED
                owner_request.reviewed_by = request.user
                owner_request.reviewed_at = timezone.now()
                owner_request.save(update_fields=[
                    "status", "reviewed_by", "reviewed_at", "updated_at",
                ])
                transaction.on_commit(
                    lambda item_id=owner_request.pk: notify_owner_request_decision(item_id)
                )
                reviewed += 1
        self.message_user(request, f"{reviewed} request(s) approved.")

    @admin.action(description="Reject selected owner requests")
    def reject_requests(self, request, queryset):
        reviewed = 0
        request_ids = list(
            queryset.filter(status=AjoOwnerAccessRequest.Status.PENDING)
            .values_list("pk", flat=True)
        )
        for request_id in request_ids:
            with transaction.atomic():
                owner_request = (
                    AjoOwnerAccessRequest.objects.select_for_update()
                    .filter(pk=request_id, status=AjoOwnerAccessRequest.Status.PENDING)
                    .first()
                )
                if not owner_request:
                    continue
                owner_request.status = AjoOwnerAccessRequest.Status.REJECTED
                owner_request.reviewed_by = request.user
                owner_request.reviewed_at = timezone.now()
                owner_request.save(update_fields=[
                    "status", "reviewed_by", "reviewed_at", "updated_at",
                ])
                transaction.on_commit(
                    lambda item_id=owner_request.pk: notify_owner_request_decision(item_id)
                )
                reviewed += 1
        self.message_user(request, f"{reviewed} request(s) rejected.")


from django.forms.models import BaseInlineFormSet
from .models import SupportTicket, SupportMessage


class SupportMessageInlineFormSet(BaseInlineFormSet):
    def save_new(self, form, commit=True):
        obj = super().save_new(form, commit=False)
        obj.author = self.request.user
        obj.is_staff_reply = True
        obj.is_internal = False
        if commit:
            obj.save()
        return obj

    def save_existing(self, form, instance, commit=True):
        instance.author = self.request.user
        instance.is_staff_reply = True
        instance.is_internal = False
        return super().save_existing(form, instance, commit=commit)


class SupportMessageInline(admin.TabularInline):
    model = SupportMessage
    formset = SupportMessageInlineFormSet
    extra = 1
    fields = ("message", "is_internal", "author", "is_staff_reply", "created_at")
    readonly_fields = ("author", "is_staff_reply", "created_at")


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ("reference_short", "subject", "requester", "category", "status", "priority", "assigned_to", "updated_at")
    list_filter = ("status", "priority", "category", "created_at")
    search_fields = ("subject", "requester__email", "requester__full_name", "reference")
    list_select_related = ("requester", "assigned_to")
    readonly_fields = ("reference", "requester", "subject", "category", "description", "created_at", "updated_at")
    fields = ("reference", "requester", "subject", "category", "description", "status", "priority", "assigned_to", "created_at", "updated_at")
    inlines = (SupportMessageInline,)
    ordering = ("status", "-priority", "-updated_at")

    def reference_short(self, obj):
        return str(obj.reference)[:8].upper()
    reference_short.short_description = "Reference"

    def save_formset(self, request, form, formset, change):
        formset.request = request
        super().save_formset(request, form, formset, change)
        if formset.model is SupportMessage:
            ticket = form.instance
            if ticket.status not in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED):
                ticket.status = SupportTicket.Status.WAITING_USER
                ticket.save(update_fields=("status", "updated_at"))
