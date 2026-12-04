from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("groups", "0027_payout_notification_types"),
    ]

    operations = [
        migrations.AddField(
            model_name="payout",
            name="resolved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="payout",
            name="resolution_note",
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name="payout",
            name="status",
            field=models.CharField(
                max_length=24,
                default="awaiting_confirmation",
                choices=[
                    ("awaiting_confirmation", "Awaiting recipient confirmation"),
                    ("confirmed", "Confirmed"),
                    ("disputed", "Disputed"),
                    ("failed", "Failed"),
                    ("reversed", "Reversed"),
                ],
            ),
        ),
        migrations.AlterField(
            model_name="payoutreviewevent",
            name="action",
            field=models.CharField(
                max_length=10,
                choices=[
                    ("confirmed", "Confirmed"),
                    ("disputed", "Disputed"),
                    ("failed", "Marked as failed"),
                    ("reversed", "Marked as reversed"),
                ],
            ),
        ),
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
                    ("historical_review_requested", "Historical records need review"),
                    ("cycle_completed", "Ajo cycle completed"),
                    ("contribution_submitted", "New contribution submitted"),
                    ("contribution_verified", "Contribution verified"),
                    ("contribution_rejected", "Contribution rejected"),
                    ("payout_recorded", "Payout recorded"),
                    ("payout_confirmed", "Payout confirmed"),
                    ("payout_disputed", "Payout disputed"),
                    ("payout_failed", "Payout failed"),
                    ("payout_reversed", "Payout reversed"),
                ],
            ),
        ),
    ]
