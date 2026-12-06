
from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.core.cache import cache
from django.db import IntegrityError
from unittest.mock import patch

from accounts.email_verification import email_verification_token, send_email_verification

from groups.models import AjoGroup, GroupMembership, GroupNotification

from .forms import RegistrationForm

User = get_user_model()


class RegistrationTests(TestCase):

    def setUp(self):
        self.register_url = reverse("accounts:register")

        self.user_data = {
            "email": "james@example.com",
            "full_name": "James Akintoye",
            "phone_number": "08012345678",
            "password1": "StrongPassword!2026",
            "password2": "StrongPassword!2026",
        }

    def test_registration_page_loads(self):
        response = self.client.get(self.register_url)

        self.assertEqual(response.status_code, 200)

    def test_phone_number_is_required(self):
        data = self.user_data.copy()
        data["phone_number"] = ""

        response = self.client.post(self.register_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            User.objects.filter(email="james@example.com").exists()
        )
        self.assertIn("phone_number", response.context["form"].errors)

    def test_registration_rejects_missing_phone_number(self):
        data = self.user_data.copy()
        data.pop("phone_number")

        response = self.client.post(self.register_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            User.objects.filter(email="james@example.com").exists()
        )
        self.assertIn("phone_number", response.context["form"].errors)

    def test_registration_requires_first_and_last_name(self):
        for invalid_name in ("James", "James 123", "12345"):
            data = self.user_data.copy()
            data["full_name"] = invalid_name
            response = self.client.post(self.register_url, data)
            self.assertEqual(response.status_code, 200)
            self.assertIn("full_name", response.context["form"].errors)
            self.assertFalse(User.objects.filter(email="james@example.com").exists())

    def test_registration_normalizes_full_name_spacing(self):
        data = self.user_data.copy()
        data["full_name"] = "  James   Akintoye  "
        response = self.client.post(self.register_url, data)
        self.assertRedirects(response, reverse("accounts:login"))
        self.assertEqual(User.objects.get(email="james@example.com").full_name, "James Akintoye")

    def test_user_can_register(self):
        response = self.client.post(
            self.register_url,
            self.user_data
        )

        self.assertRedirects(
            response,
            reverse("accounts:login")
        )

        self.assertTrue(
            User.objects.filter(email="james@example.com").exists()
        )

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="AjoCircle <no-reply@example.com>",
        SITE_URL="https://ajocircle.example",
    )
    def test_registration_sends_email_verification_link(self):
        response = self.client.post(self.register_url, self.user_data, follow=True)

        self.assertRedirects(response, reverse("accounts:login"))
        self.assertContains(response, "Spam/Junk folder")
        user = User.objects.get(email="james@example.com")
        self.assertFalse(user.email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [user.email])
        self.assertIn("/accounts/verify-email/", mail.outbox[0].body)

    @patch("accounts.views.send_email_verification", return_value=False)
    def test_registration_reports_verification_delivery_failure(self, send_verification):
        response = self.client.post(self.register_url, self.user_data, follow=True)

        self.assertRedirects(response, reverse("accounts:login"))
        self.assertTrue(User.objects.filter(email="james@example.com").exists())
        self.assertContains(response, "we could not send the verification email")
        send_verification.assert_called_once()

    def test_password_is_hashed(self):
        self.client.post(self.register_url, self.user_data)

        user = User.objects.get(email="james@example.com")

        self.assertNotEqual(
            user.password,
            self.user_data["password1"]
        )

        self.assertTrue(
            user.check_password(self.user_data["password1"])
        )

    def test_duplicate_email_is_rejected(self):
        self.client.post(self.register_url, self.user_data)

        response = self.client.post(
            self.register_url,
            self.user_data
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(
            email="james@example.com"
        ).count(), 1)

    def test_registration_handles_duplicate_email_integrity_race(self):
        User.objects.create_user(
            email="james@example.com",
            full_name="Existing Member",
            password="StrongPassword!2026",
            phone_number="08099999999",
        )

        # Simulate the database unique constraint winning a race after
        # form validation has already completed.
        with patch.object(
            RegistrationForm,
            "clean_email",
            return_value="james@example.com",
        ), patch.object(
            RegistrationForm,
            "validate_unique",
            return_value=None,
        ), patch.object(
            RegistrationForm,
            "save",
            side_effect=IntegrityError("duplicate email"),
        ):
            response = self.client.post(self.register_url, self.user_data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)
        self.assertEqual(
            User.objects.filter(email="james@example.com").count(),
            1,
        )

    def test_duplicate_phone_number_is_rejected(self):
        User.objects.create_user(
            email="existing@example.com",
            full_name="Existing Member",
            password="StrongPassword!2026",
            phone_number="08012345678",
        )

        data = self.user_data.copy()
        data["email"] = "another@example.com"
        data["phone_number"] = "08012345678"

        response = self.client.post(self.register_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            User.objects.filter(email="another@example.com").exists()
        )

    def test_same_phone_number_with_different_format_is_rejected(self):
        User.objects.create_user(
            email="existing@example.com",
            full_name="Existing Member",
            password="StrongPassword!2026",
            phone_number="08012345678",
        )

        data = self.user_data.copy()
        data["email"] = "another@example.com"
        data["phone_number"] = "+234 801 234 5678"

        response = self.client.post(self.register_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            User.objects.filter(email="another@example.com").exists()
        )

    def test_mismatched_passwords_are_rejected(self):
        data = self.user_data.copy()
        data["password2"] = "DifferentPassword!2026"

        response = self.client.post(self.register_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            User.objects.filter(email="james@example.com").exists()
        )


class LoginTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="james@example.com",
            full_name="James Akintoye",
            password="StrongPassword!2026"
        )

        self.user.email_verified = True
        self.user.save(update_fields=["email_verified"])

        self.login_url = reverse("accounts:login")
        self.dashboard_url = reverse("accounts:dashboard")
        self.logout_url = reverse("accounts:logout")

    def test_user_can_login(self):
        response = self.client.post(
            self.login_url,
            {
                "username": "james@example.com",
                "password": "StrongPassword!2026",
            }
        )

        self.assertRedirects(response, self.dashboard_url)

    def test_user_returns_to_safe_next_destination_after_login(self):
        invitation_url = "/groups/invite/123e4567-e89b-12d3-a456-426614174000/"
        response = self.client.post(
            f"{self.login_url}?next={invitation_url}",
            {
                "username": self.user.email,
                "password": "StrongPassword!2026",
                "next": invitation_url,
            },
        )
        self.assertRedirects(response, invitation_url, fetch_redirect_response=False)

    def test_unsafe_external_next_destination_is_ignored(self):
        response = self.client.post(
            f"{self.login_url}?next=https://evil.example/steal",
            {
                "username": self.user.email,
                "password": "StrongPassword!2026",
                "next": "https://evil.example/steal",
            },
        )
        self.assertRedirects(response, self.dashboard_url)

    @patch("accounts.views.send_email_verification", return_value=True)
    def test_unverified_login_preserves_next_in_verification_email(self, send_verification):
        self.user.email_verified = False
        self.user.save(update_fields=["email_verified"])
        invitation_url = "/groups/invite/123e4567-e89b-12d3-a456-426614174000/"
        response = self.client.post(
            f"{self.login_url}?next={invitation_url}",
            {
                "username": self.user.email,
                "password": "StrongPassword!2026",
                "next": invitation_url,
            },
        )
        self.assertEqual(response.status_code, 200)
        send_verification.assert_called_once_with(self.user, next_url=invitation_url)

    @patch("accounts.views.send_email_verification", return_value=True)
    def test_unverified_user_cannot_login_and_is_sent_verification(self, send_verification):
        self.user.email_verified = False
        self.user.save(update_fields=["email_verified"])

        response = self.client.post(
            self.login_url,
            {
                "username": self.user.email,
                "password": "StrongPassword!2026",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(response, "Verify your email address before signing in.")
        self.assertContains(response, "Spam/Junk folder")
        send_verification.assert_called_once_with(self.user, next_url="")

    @patch("accounts.views.send_email_verification", return_value=False)
    def test_failed_verification_delivery_does_not_authenticate_user(self, send_verification):
        self.user.email_verified = False
        self.user.save(update_fields=["email_verified"])

        response = self.client.post(
            self.login_url,
            {
                "username": self.user.email,
                "password": "StrongPassword!2026",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(response, "could not send the verification email")

    def test_invalid_login_is_rejected(self):
        response = self.client.post(
            self.login_url,
            {
                "username": "james@example.com",
                "password": "WrongPassword!2026",
            }
        )

        self.assertEqual(response.status_code, 200)

    def test_login_is_rate_limited_after_configured_failed_attempts(self):
        from django.core.cache import cache

        cache.clear()
        with override_settings(
            AUTH_RATE_LIMIT_MAX_ATTEMPTS=2,
            AUTH_RATE_LIMIT_WINDOW_SECONDS=900,
        ):
            for _ in range(2):
                response = self.client.post(
                    self.login_url,
                    {
                        "username": "james@example.com",
                        "password": "WrongPassword!2026",
                    },
                )
                self.assertEqual(response.status_code, 200)

            response = self.client.post(
                self.login_url,
                {
                    "username": "james@example.com",
                    "password": "StrongPassword!2026",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Too many unsuccessful sign-in attempts")
        self.assertNotIn("_auth_user_id", self.client.session)
        cache.clear()

    def test_dashboard_requires_login(self):
        response = self.client.get(self.dashboard_url)

        self.assertRedirects(
            response,
            f"{self.login_url}?next={self.dashboard_url}"
        )

    def test_authenticated_user_can_access_dashboard(self):
        self.client.force_login(self.user)

        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.status_code, 200)

    def test_user_can_logout(self):
        self.client.force_login(self.user)

        response = self.client.post(self.logout_url)

        self.assertRedirects(response, self.login_url)

        response = self.client.get(self.dashboard_url)

        self.assertRedirects(
            response,
            f"{self.login_url}?next={self.dashboard_url}"
        )


class ProfileEditTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="profile@example.com",
            full_name="Profile User",
            password="StrongPassword!2026",
        )
        self.url = reverse("accounts:profile_edit")
        self.client.force_login(self.user)

    def test_profile_edit_page_loads(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_user_can_update_name_and_phone_number(self):
        response = self.client.post(
            self.url,
            {
                "full_name": "Updated Profile",
                "phone_number": "08098765432",
            },
        )

        self.assertRedirects(response, self.url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Updated Profile")
        self.assertEqual(self.user.phone_number, "+2348098765432")

    def test_profile_phone_number_is_required(self):
        response = self.client.post(
            self.url,
            {
                "full_name": "Updated Profile",
                "phone_number": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("phone_number", response.context["form"].errors)

    def test_profile_rejects_phone_number_used_by_another_account(self):
        User.objects.create_user(
            email="another@example.com",
            full_name="Another User",
            password="StrongPassword!2026",
            phone_number="08012345678",
        )

        response = self.client.post(
            self.url,
            {
                "full_name": self.user.full_name,
                "phone_number": "+234 801 234 5678",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("phone_number", response.context["form"].errors)



@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="AjoCircle <no-reply@example.com>",
)
class PasswordRecoveryTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="recover@example.com",
            full_name="Recovery User",
            password="OldStrongPassword!2026",
        )

    def test_password_reset_page_loads(self):
        response = self.client.get(reverse("accounts:password_reset"))
        self.assertEqual(response.status_code, 200)

    def test_password_reset_sends_email_for_registered_account(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": self.user.email},
        )
        self.assertRedirects(
            response,
            reverse("accounts:password_reset_done"),
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn("password-reset", mail.outbox[0].body)

    def test_password_reset_does_not_reveal_unknown_email(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "unknown@example.com"},
        )
        self.assertRedirects(
            response,
            reverse("accounts:password_reset_done"),
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_password_reset_is_rate_limited_per_ip(self):
        from django.core.cache import cache

        cache.clear()
        with override_settings(
            PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS=1,
            PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS=3600,
        ):
            for _ in range(2):
                response = self.client.post(
                    reverse("accounts:password_reset"),
                    {"email": self.user.email},
                )
                self.assertRedirects(
                    response,
                    reverse("accounts:password_reset_done"),
                )

        self.assertEqual(len(mail.outbox), 1)
        cache.clear()

    def test_valid_reset_token_changes_password(self):
        self.client.post(
            reverse("accounts:password_reset"),
            {"email": self.user.email},
        )
        reset_link = next(
            line for line in mail.outbox[0].body.splitlines()
            if "/password-reset/" in line
        )
        response = self.client.get(reset_link)
        self.assertEqual(response.status_code, 302)
        response = self.client.post(
            response.url,
            {
                "new_password1": "NewStrongPassword!2026",
                "new_password2": "NewStrongPassword!2026",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPassword!2026"))

    def test_password_change_requires_login(self):
        response = self.client.get(reverse("accounts:password_change"))
        self.assertEqual(response.status_code, 302)

    def test_authenticated_user_can_change_password(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": "OldStrongPassword!2026",
                "new_password1": "NewStrongPassword!2026",
                "new_password2": "NewStrongPassword!2026",
            },
        )
        self.assertRedirects(
            response,
            reverse("accounts:password_change_done"),
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPassword!2026"))


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="AjoCircle <no-reply@example.com>",
    SITE_URL="https://ajocircle.example",
)
class EmailVerificationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="verify@example.com",
            full_name="Verify User",
            password="StrongPassword!2026",
        )

    def verification_url(self):
        uidb64 = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = email_verification_token.make_token(self.user)
        return reverse(
            "accounts:verify_email",
            kwargs={"uidb64": uidb64, "token": token},
        )

    def test_get_only_displays_confirmation_and_does_not_verify_email(self):
        response = self.client.get(self.verification_url())

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/verify_email_confirm.html")
        self.user.refresh_from_db()
        self.assertFalse(self.user.email_verified)

    def test_valid_verification_token_marks_email_verified_on_post(self):
        response = self.client.get(self.verification_url())
        self.assertEqual(response.status_code, 200)

        response = self.client.post(self.verification_url())
        self.assertRedirects(response, reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)

    def test_verification_preserves_safe_next_destination_for_login(self):
        invitation_url = "/groups/invite/123e4567-e89b-12d3-a456-426614174000/"
        verification_url = f"{self.verification_url()}?next={invitation_url}"

        response = self.client.get(verification_url)
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            verification_url,
            {"next": invitation_url},
        )
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={invitation_url}",
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)

    def test_verification_rejects_external_next_destination(self):
        verification_url = f"{self.verification_url()}?next=https://evil.example/"
        response = self.client.get(verification_url)
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            verification_url,
            {"next": "https://evil.example/"},
        )
        self.assertRedirects(response, reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)

    def test_invalid_verification_token_does_not_verify_email(self):
        uidb64 = urlsafe_base64_encode(force_bytes(self.user.pk))
        response = self.client.get(
            reverse(
                "accounts:verify_email",
                kwargs={"uidb64": uidb64, "token": "invalid-token"},
            )
        )

        self.assertRedirects(response, reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertFalse(self.user.email_verified)

    def test_unverified_user_can_resend_verification_email(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("accounts:resend_email_verification"),
            follow=True,
        )

        self.assertRedirects(response, reverse("accounts:profile_edit"))
        self.assertContains(response, "Spam/Junk folder")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/verify-email/", mail.outbox[0].body)

    def test_resend_reports_failure_and_releases_throttle(self):
        from django.core.cache import cache

        self.client.force_login(self.user)
        key = f"ajo:verification-resend:{self.user.pk}"
        cache.delete(key)

        with patch("accounts.views.send_email_verification", return_value=False):
            response = self.client.post(
                reverse("accounts:resend_email_verification"),
                follow=True,
            )

        self.assertRedirects(response, reverse("accounts:profile_edit"))
        self.assertContains(response, "could not send the verification email")
        self.assertIsNone(cache.get(key))
        self.assertEqual(len(mail.outbox), 0)

    def test_resend_verification_requires_login(self):
        response = self.client.post(
            reverse("accounts:resend_email_verification")
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)

    def test_verification_resend_is_throttled(self):
        from django.core.cache import cache

        cache.clear()
        self.client.force_login(self.user)
        self.client.post(reverse("accounts:resend_email_verification"))
        self.client.post(reverse("accounts:resend_email_verification"))

        self.assertEqual(len(mail.outbox), 1)
        cache.clear()


class ErrorPageTests(TestCase):
    @override_settings(DEBUG=False)
    def test_unknown_url_uses_branded_404_page(self):
        response = self.client.get("/this-page-does-not-exist/")

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "We can't find that page", status_code=404)



class DashboardSimplificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="dashboard-attention@example.com",
            full_name="Dashboard Attention User",
            password="StrongPassword!2026",
        )
        self.other_user = User.objects.create_user(
            email="other-dashboard@example.com",
            full_name="Other Dashboard User",
            password="StrongPassword!2026",
        )
        self.group = AjoGroup.objects.create(
            owner=self.user,
            name="Dashboard Attention Ajo",
            contribution_amount="5000.00",
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=5,
            payout_method=AjoGroup.PayoutMethod.MANUAL,
            status=AjoGroup.Status.OPEN,
        )
        self.membership = GroupMembership.objects.create(
            group=self.group,
            user=self.user,
            role=GroupMembership.Role.OWNER,
            status=GroupMembership.Status.APPROVED,
        )
        self.client.force_login(self.user)

    def test_dashboard_keeps_group_actions_inside_group_workspace(self):
        GroupNotification.objects.create(
            group=self.group,
            recipient=self.user,
            notification_type=GroupNotification.NotificationType.CYCLE_ACTIVATED,
            title="Cycle activated",
            message="Your cycle is now active.",
        )

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["recent_groups"]),
            [self.membership],
        )
        self.assertNotIn("groups_needing_attention", response.context)
        self.assertNotContains(response, "needs attention")
        self.assertNotContains(response, "Cycle activated")

    def test_dashboard_does_not_expose_another_users_notifications(self):
        GroupNotification.objects.create(
            group=self.group,
            recipient=self.other_user,
            notification_type=GroupNotification.NotificationType.CYCLE_ACTIVATED,
            title="Private notification",
            message="This notification belongs to another user.",
        )

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["recent_groups"]),
            [self.membership],
        )
        self.assertNotContains(response, "Private notification")
        self.assertNotContains(response, "needs attention")
