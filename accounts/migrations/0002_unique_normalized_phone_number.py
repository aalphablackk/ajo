from django.db import migrations, models
import re


def normalize_existing_numbers(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    seen = {}
    duplicates = []

    for user in User.objects.exclude(phone_number__isnull=True).exclude(phone_number="").order_by("pk"):
        value = re.sub(r"[\s()\-]", "", user.phone_number or "")
        if value.startswith("00"):
            value = "+" + value[2:]
        if value.startswith("0") and len(value) == 11:
            value = "+234" + value[1:]
        elif value.startswith("234") and len(value) == 13:
            value = "+" + value

        if value and not value.startswith("+"):
            value = "+" + value

        if value in seen:
            duplicates.append((seen[value], user.pk, value))
        else:
            seen[value] = user.pk
            user.phone_number = value or None
            user.save(update_fields=["phone_number"])

    if duplicates:
        details = ", ".join(
            f"user IDs {first_id} and {duplicate_id} ({number})"
            for first_id, duplicate_id, number in duplicates
        )
        raise RuntimeError(
            "Duplicate phone numbers must be corrected before this migration: " + details
        )


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="phone_number",
            field=models.CharField(
                blank=True,
                null=True,
                max_length=20,
                help_text="Use one phone number per account. Nigerian numbers are saved with +234.",
            ),
        ),
        migrations.RunPython(normalize_existing_numbers, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="phone_number",
            field=models.CharField(
                blank=True,
                null=True,
                unique=True,
                max_length=20,
                help_text="Use one phone number per account. Nigerian numbers are saved with +234.",
            ),
        ),
    ]
}
