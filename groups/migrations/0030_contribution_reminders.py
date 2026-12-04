from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("groups", "0029_alter_ajoround_record_source"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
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
                    ("round_activated", "Round activated"),
                    ("historical_review_requested", "Historical records need review"),
                    ("cycle_completed", "Ajo cycle completed"),
                    ("contribution_submitted", "New contribution submitted"),
                    ("contribution_verified", "Contribution verified"),
                    ("contribution_rejected", "Contribution rejected"),
                    ("contribution_reminder", "Contribution deadline reminder"),
                    ("payout_recorded", "Payout recorded"),
                    ("payout_confirmed", "Payout confirmed"),
                    ("payout_disputed", "Payout disputed"),
                    ("payout_failed", "Payout failed"),
                    ("payout_reversed", "Payout reversed"),
                ],
            ),
        ),
        migrations.CreateModel(
            name="ContributionReminder",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "reminder_type",
                    models.CharField(
                        max_length=10,
                        choices=[
                            ("upcoming", "Two days before deadline"),
                            ("due", "Deadline day"),
                            ("overdue", "Three days after deadline"),
                        ],
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "ajo_round",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="contribution_reminders",
                        to="groups.ajoround",
                    ),
                ),
                (
                    "participant",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="contribution_reminders",
                        to="groups.cycleparticipant",
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="contributionreminder",
            constraint=models.UniqueConstraint(
                fields=("ajo_round", "participant", "reminder_type"),
                name="unique_round_participant_reminder",
            ),
        ),
        migrations.AddIndex(
            model_name="contributionreminder",
            index=models.Index(
                fields=["ajo_round", "reminder_type"],
                name="reminder_round_stage_idx",
            ),
        ),
    ]
