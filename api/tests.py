from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

User = get_user_model()


class CurrentUserApiTests(APITestCase):
    def setUp(self):
        self.url = "/api/v1/me/"

    def create_user(self, **overrides):
        values = {
            "email": "member@example.com",
            "full_name": "AjoCircle Member",
            "password": "Safe-test-password-123!",
            "email_verified": True,
            "is_active": True,
        }
        values.update(overrides)
        return User.objects.create_user(**values)

    def test_anonymous_user_is_rejected(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_verified_active_user_can_read_own_profile(self):
        user = self.create_user()
        self.client.force_authenticate(user=user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["id"], user.id)
        self.assertEqual(response.data["data"]["email"], user.email)
        self.assertEqual(response.data["data"]["full_name"], user.full_name)
        self.assertNotIn("password", response.data["data"])

    def test_unverified_user_is_rejected(self):
        user = self.create_user(email_verified=False)
        self.client.force_authenticate(user=user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_inactive_user_is_rejected(self):
        user = self.create_user(is_active=False)
        self.client.force_authenticate(user=user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)
