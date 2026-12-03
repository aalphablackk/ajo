from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("groups", "0025_historicalimportbatch_migration_mode"),
    ]

    operations = [
        migrations.AlterField(
            model_name="groupnotification",
            name="notification_type",
            field=models.CharField(
                max_length=40,
                choices=[
                    ("payment_details_updated", "Payment details updated"),
                    ("membership_requested", "New membership request"),
                    ("membership_approved", "Membership approved"),
                    ("membership_rejected", "Membership request declined"),
                    ("member_removed", "Removed from group"),
                    ("cycle_created", "New cycle created"),
                    ("rotation_confirmed", "Payout rotation confirmed"),
                    ("cycle_activated", "Cycle activated"),
                    ("round_activated", "Payout round activated"),
                    ("cycle_completed", "Ajo cycle completed"),
                    ("historical_review_requested", "Historical records need review"),
                    ("contribution_submitted", "New contribution submitted"),
                    ("contribution_verified", "Contribution verified"),
                    ("contribution_rejected", "Contribution rejected"),
                ],
            ),
        ),
    ]
