from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import AjoOwnerAccessRequest
from accounts.services import submit_ajo_owner_request
from accounts.notifications import notify_owner_request_decision

User = get_user_model()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="AjoCircle <no-reply@example.com>",
    SITE_URL="https://ajocircle.example",
)
class OwnerAccessRequestTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="member@example.com",
            full_name="Ajo Member",
            password="StrongPassword!2026",
            phone_number="08012345678",
            email_verified=True,
        )
        self.admin = User.objects.create_superuser(
            email="admin@example.com",
            full_name="Platform Admin",
            password="StrongPassword!2026",
        )
        self.client.force_login(self.user)
        self.url = reverse("accounts:owner_access_request")
        self.form_data = {
            "full_name": "Ajo Member",
            "email": "member@example.com",
            "phone_number": "08012345678",
            "reason": "I want to manage a trusted savings group.",
            "experience": "I have helped manage a family savings group.",
        }

    def test_member_can_submit_owner_access_request(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, self.form_data)

        self.assertRedirects(response, reverse("accounts:dashboard"))
        owner_request = AjoOwnerAccessRequest.objects.get(user=self.user)
        self.assertEqual(owner_request.status, AjoOwnerAccessRequest.Status.PENDING)
        self.assertEqual(len(mail.outbox), 2)
        admin_email = next(message for message in mail.outbox if self.admin.email in message.to)
        applicant_email = next(message for message in mail.outbox if self.user.email in message.to)
        self.assertIn("review needed", admin_email.subject.lower())
        self.assertIn("secure ajocircle admin area", admin_email.body.lower())
        self.assertIn("received your ajocircle owner request", applicant_email.subject.lower())
        self.assertIn("waiting for review", applicant_email.body.lower())
        self.assertTrue(applicant_email.alternatives)
        self.assertIn("APPLICATION RECEIVED", applicant_email.alternatives[0][0])
        self.assertTrue(admin_email.alternatives)
        self.assertIn("ACTION REQUIRED", admin_email.alternatives[0][0])

    def test_unverified_member_cannot_request_owner_access(self):
        self.user.email_verified = False
        self.user.save(update_fields=["email_verified"])

        response = self.client.get(self.url)

        self.assertRedirects(response, reverse("accounts:dashboard"))
        self.assertFalse(AjoOwnerAccessRequest.objects.filter(user=self.user).exists())

    def test_member_with_pending_request_sees_waiting_message(self):
        owner_request = AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="I want to manage a savings group.",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your request is being reviewed")
        self.assertEqual(response.context["owner_request"], owner_request)
        self.assertIsNone(response.context["form"])

    def test_rejected_member_can_submit_a_new_request(self):
        AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="First request.",
            status=AjoOwnerAccessRequest.Status.REJECTED,
        )

        response = self.client.post(self.url, self.form_data)

        self.assertRedirects(response, reverse("accounts:dashboard"))
        self.assertEqual(
            AjoOwnerAccessRequest.objects.filter(user=self.user).count(),
            2,
        )
        self.assertTrue(
            AjoOwnerAccessRequest.objects.filter(
                user=self.user,
                status=AjoOwnerAccessRequest.Status.PENDING,
            ).exists()
        )

    def test_service_rejects_a_second_pending_request(self):
        submit_ajo_owner_request(user=self.user, cleaned_data=self.form_data)

        with self.assertRaises(ValidationError):
            submit_ajo_owner_request(user=self.user, cleaned_data=self.form_data)

    def test_member_cannot_open_group_creation_page(self):
        response = self.client.get(reverse("groups:create_group"))

        self.assertRedirects(response, self.url)

    def test_member_cannot_bypass_group_creation_with_post(self):
        response = self.client.post(
            reverse("groups:create_group"),
            {"name": "Not allowed"},
        )

        self.assertRedirects(response, self.url)
        from groups.models import AjoGroup
        self.assertFalse(AjoGroup.objects.filter(name="Not allowed").exists())

    def test_my_groups_hides_create_group_action_from_regular_member(self):
        response = self.client.get(reverse("groups:my_groups"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Create a group")
        self.assertContains(response, "Become an Ajo Owner")

    def test_approved_owner_can_open_group_creation_page(self):
        AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="Approved request.",
            status=AjoOwnerAccessRequest.Status.APPROVED,
        )

        response = self.client.get(reverse("groups:create_group"))

        self.assertEqual(response.status_code, 200)

    def test_superuser_can_open_group_creation_page_without_request(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("groups:create_group"))

        self.assertEqual(response.status_code, 200)

    def test_staff_without_superuser_access_cannot_review_requests(self):
        staff_user = User.objects.create_user(
            email="staff@example.com",
            full_name="Support Staff",
            password="StrongPassword!2026",
            is_staff=True,
        )
        self.client.force_login(staff_user)

        response = self.client.get(
            reverse("admin:accounts_ajoowneraccessrequest_changelist")
        )

        self.assertEqual(response.status_code, 403)

    def test_rejected_request_does_not_allow_group_creation(self):
        AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="Request was rejected.",
            status=AjoOwnerAccessRequest.Status.REJECTED,
        )

        response = self.client.get(reverse("groups:create_group"))

        self.assertRedirects(response, self.url)

    def test_admin_can_approve_request_and_member_gets_email(self):
        owner_request = AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="Please approve my request.",
        )
        self.client.force_login(self.admin)
        changelist_url = reverse("admin:accounts_ajoowneraccessrequest_changelist")

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                changelist_url,
                {
                    "action": "approve_requests",
                    "_selected_action": [str(owner_request.pk)],
                },
            )

        self.assertEqual(response.status_code, 302)
        owner_request.refresh_from_db()
        self.assertEqual(owner_request.status, AjoOwnerAccessRequest.Status.APPROVED)
        self.assertEqual(owner_request.reviewed_by, self.admin)
        self.assertIsNotNone(owner_request.reviewed_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn("approved", mail.outbox[0].subject.lower())
        self.assertTrue(mail.outbox[0].alternatives)
        self.assertIn("REQUEST APPROVED", mail.outbox[0].alternatives[0][0])

    def test_approved_decision_email_has_branded_html_and_dashboard_link(self):
        owner_request = AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="Please approve my request.",
            status=AjoOwnerAccessRequest.Status.APPROVED,
        )

        self.assertTrue(notify_owner_request_decision(owner_request.pk))

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn("approved", message.subject.lower())
        self.assertTrue(message.alternatives)
        self.assertIn("REQUEST APPROVED", message.alternatives[0][0])
        self.assertIn("https://ajocircle.example", message.body)

    def test_rejected_decision_email_includes_review_note_in_html_and_text(self):
        owner_request = AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="Please review my request.",
            status=AjoOwnerAccessRequest.Status.REJECTED,
            admin_note="Please provide more details about your group plan.",
        )

        self.assertTrue(notify_owner_request_decision(owner_request.pk))

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn("unable to approve", message.body.lower())
        self.assertIn("Please provide more details", message.body)
        self.assertTrue(message.alternatives)
        self.assertIn("Review note", message.alternatives[0][0])
        self.assertIn("Please provide more details", message.alternatives[0][0])

    def test_admin_can_reject_request(self):
        owner_request = AjoOwnerAccessRequest.objects.create(
            user=self.user,
            full_name=self.user.full_name,
            email=self.user.email,
            phone_number=self.user.phone_number,
            reason="Please review my request.",
        )
        self.client.force_login(self.admin)
        changelist_url = reverse("admin:accounts_ajoowneraccessrequest_changelist")

        response = self.client.post(
            changelist_url,
            {
                "action": "reject_requests",
                "_selected_action": [str(owner_request.pk)],
            },
        )

        self.assertEqual(response.status_code, 302)
        owner_request.refresh_from_db()
        self.assertEqual(owner_request.status, AjoOwnerAccessRequest.Status.REJECTED)
        self.assertEqual(owner_request.reviewed_by, self.admin)

    def test_dashboard_hides_create_group_action_from_regular_member(self):
        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Create a group")
        self.assertContains(response, "Become an Ajo Owner")
