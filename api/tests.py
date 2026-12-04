from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APITestCase

from groups.models import AjoGroup, GroupMembership

User = get_user_model()


class ApiTestDataMixin:
    def create_user(self, email, **overrides):
        values = {
            "email": email,
            "full_name": email.split("@")[0],
            "password": "Safe-test-password-123!",
            "email_verified": True,
            "is_active": True,
        }
        values.update(overrides)
        return User.objects.create_user(**values)


class CurrentUserApiTests(ApiTestDataMixin, APITestCase):
    def setUp(self):
        self.url = "/api/v1/me/"

    def test_anonymous_user_is_rejected(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_verified_active_user_can_read_own_profile(self):
        user = self.create_user("member@example.com")
        self.client.force_authenticate(user=user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["id"], user.id)
        self.assertEqual(response.data["data"]["email"], user.email)
        self.assertEqual(response.data["data"]["full_name"], user.full_name)
        self.assertNotIn("password", response.data["data"])

    def test_unverified_user_is_rejected(self):
        user = self.create_user("unverified@example.com", email_verified=False)
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_inactive_user_is_rejected(self):
        user = self.create_user("inactive@example.com", is_active=False)
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.url).status_code, 403)


class GroupApiAccessTests(ApiTestDataMixin, APITestCase):
    def setUp(self):
        self.owner = self.create_user("owner@example.com")
        self.member = self.create_user("member@example.com")
        self.outsider = self.create_user("outsider@example.com")
        self.group = AjoGroup.objects.create(
            owner=self.owner,
            name="Community Ajo",
            description="Test group",
            contribution_amount="5000.00",
            frequency=AjoGroup.Frequency.MONTHLY,
            max_members=10,
        )
        self.membership = GroupMembership.objects.create(
            group=self.group,
            user=self.member,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.APPROVED,
        )

    def test_owner_and_approved_member_can_see_group(self):
        for user in (self.owner, self.member):
            self.client.force_authenticate(user=user)
            response = self.client.get(f"/api/v1/groups/{self.group.pk}/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["data"]["id"], self.group.pk)

    def test_unrelated_user_cannot_retrieve_group(self):
        self.client.force_authenticate(user=self.outsider)
        response = self.client.get(f"/api/v1/groups/{self.group.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_group_list_excludes_unrelated_groups(self):
        self.client.force_authenticate(user=self.member)
        response = self.client.get("/api/v1/groups/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data["data"]], [self.group.pk])

    def test_non_owner_only_sees_own_membership(self):
        GroupMembership.objects.create(
            group=self.group,
            user=self.outsider,
            role=GroupMembership.Role.MEMBER,
            status=GroupMembership.Status.PENDING,
        )
        self.client.force_authenticate(user=self.member)
        response = self.client.get(f"/api/v1/groups/{self.group.pk}/memberships/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]), 1)
        self.assertEqual(response.data["data"][0]["user_id"], self.member.pk)

    def test_anonymous_user_cannot_list_groups(self):
        self.assertEqual(self.client.get("/api/v1/groups/").status_code, 403)
