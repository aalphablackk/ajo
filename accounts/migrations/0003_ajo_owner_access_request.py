from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from django.utils import timezone


def approve_existing_group_owners(apps, schema_editor):
    OwnerRequest = apps.get_model("accounts", "AjoOwnerAccessRequest")
    AjoGroup = apps.get_model("groups", "AjoGroup")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))

    owner_ids = AjoGroup.objects.values_list("owner_id", flat=True).distinct()
    users = User.objects.filter(pk__in=owner_ids)

    for user in users.iterator():
        OwnerRequest.objects.get_or_create(
            user_id=user.pk,
            status="approved",
            defaults={
                "full_name": user.full_name,
                "email": user.email,
                "phone_number": user.phone_number or "",
                "reason": "Existing group owner approved during the owner-access rollout.",
                "status": "approved",
                "reviewed_at": timezone.now(),
                "admin_note": "Existing group owner. Access preserved by data migration.",
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_unique_normalized_phone_number"),
        ("groups", "0030_contribution_reminders"),
    ]

    operations = [
        migrations.CreateModel(
            name="AjoOwnerAccessRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("full_name", models.CharField(max_length=150)),
                ("email", models.EmailField(max_length=254)),
                ("phone_number", models.CharField(max_length=20)),
                ("reason", models.TextField()),
                ("experience", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")], db_index=True, default="pending", max_length=10)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("admin_note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reviewed_ajo_owner_requests", to=settings.AUTH_USER_MODEL)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="ajo_owner_access_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="ajoowneraccessrequest",
            index=models.Index(fields=["user", "status"], name="owner_req_user_status_idx"),
        ),
        migrations.AddIndex(
            model_name="ajoowneraccessrequest",
            index=models.Index(fields=["status", "created_at"], name="owner_req_status_date_idx"),
        ),
        migrations.RunPython(approve_existing_group_owners, migrations.RunPython.noop),
    ]
