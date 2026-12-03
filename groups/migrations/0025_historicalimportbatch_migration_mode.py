from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("groups", "0024_round_progression_notification_types"),
    ]

    operations = [
        migrations.AddField(
            model_name="historicalimportbatch",
            name="migration_mode",
            field=models.CharField(
                choices=[
                    ("detailed", "Full historical records"),
                    ("basic", "Basic migration"),
                ],
                default="detailed",
                max_length=10,
            ),
        ),
    ]
