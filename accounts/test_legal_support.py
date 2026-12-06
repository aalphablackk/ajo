from django.test import TestCase
from django.urls import reverse

from .models import User, SupportTicket, SupportMessage


class LegalPageTests(TestCase):
    def test_support_landing_is_public(self):
        response = self.client.get(reverse("accounts:support_tickets"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign in")

    def test_privacy_and_terms_are_public(self):
        for name in ("accounts:privacy_policy", "accounts:terms_of_service"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)


class SupportTicketWorkflowTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user(
            email="member@example.com",
            full_name="Test Member",
            password="StrongTestPassword!234",
        )
        self.other_member = User.objects.create_user(
            email="other@example.com",
            full_name="Other Member",
            password="StrongTestPassword!234",
        )
        self.client.force_login(self.member)

    def test_member_can_open_ticket_and_see_reference(self):
        response = self.client.post(reverse("accounts:support_ticket_create"), {
            "subject": "Unable to join my Ajo group",
            "category": SupportTicket.Category.GROUP,
            "description": "I received an invitation but the join request does not submit.",
        })
        ticket = SupportTicket.objects.get(requester=self.member)
        self.assertRedirects(
            response,
            reverse("accounts:support_ticket_detail", kwargs={"reference": ticket.reference}),
        )
        self.assertContains(
            self.client.get(reverse(
                "accounts:support_ticket_detail", kwargs={"reference": ticket.reference}
            )),
            str(ticket.reference)[:8].upper(),
        )

    def test_ticket_list_only_contains_requesters_tickets(self):
        own = SupportTicket.objects.create(
            requester=self.member,
            subject="My issue",
            category=SupportTicket.Category.OTHER,
            description="This is a sufficiently detailed support request.",
        )
        SupportTicket.objects.create(
            requester=self.other_member,
            subject="Private issue",
            category=SupportTicket.Category.OTHER,
            description="This is another sufficiently detailed support request.",
        )
        response = self.client.get(reverse("accounts:support_tickets"))
        self.assertContains(response, own.subject)
        self.assertNotContains(response, "Private issue")

    def test_member_cannot_open_another_members_ticket(self):
        ticket = SupportTicket.objects.create(
            requester=self.other_member,
            subject="Private issue",
            category=SupportTicket.Category.OTHER,
            description="This is another sufficiently detailed support request.",
        )
        response = self.client.get(reverse(
            "accounts:support_ticket_detail", kwargs={"reference": ticket.reference}
        ))
        self.assertEqual(response.status_code, 404)

    def test_member_sees_public_staff_reply_but_not_internal_staff_note(self):
        ticket = SupportTicket.objects.create(
            requester=self.member,
            subject="Support privacy check",
            category=SupportTicket.Category.OTHER,
            description="This is a sufficiently detailed support request.",
        )
        SupportMessage.objects.create(
            ticket=ticket,
            author=self.other_member,
            message="This is a public response from support.",
            is_staff_reply=True,
            is_internal=False,
        )
        SupportMessage.objects.create(
            ticket=ticket,
            author=self.other_member,
            message="Internal note: investigate account history privately.",
            is_staff_reply=True,
            is_internal=True,
        )

        response = self.client.get(
            reverse(
                "accounts:support_ticket_detail",
                kwargs={"reference": ticket.reference},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This is a public response from support.")
        self.assertNotContains(response, "Internal note: investigate account history privately.")

    def test_member_can_reply_to_own_open_ticket(self):
        ticket = SupportTicket.objects.create(
            requester=self.member,
            subject="My issue",
            category=SupportTicket.Category.OTHER,
            description="This is a sufficiently detailed support request.",
        )
        response = self.client.post(
            reverse("accounts:support_ticket_reply", kwargs={"reference": ticket.reference}),
            {"message": "I can provide more details if needed."},
        )
        self.assertRedirects(
            response,
            reverse("accounts:support_ticket_detail", kwargs={"reference": ticket.reference}),
        )
        self.assertTrue(
            SupportMessage.objects.filter(
                ticket=ticket, author=self.member, is_staff_reply=False
            ).exists()
        )

    def test_member_cannot_reply_to_closed_ticket(self):
        ticket = SupportTicket.objects.create(
            requester=self.member,
            subject="Resolved issue",
            category=SupportTicket.Category.OTHER,
            description="This is a sufficiently detailed support request.",
            status=SupportTicket.Status.RESOLVED,
        )
        self.client.post(
            reverse("accounts:support_ticket_reply", kwargs={"reference": ticket.reference}),
            {"message": "I have another question."},
        )
        self.assertFalse(ticket.messages.exists())

    def test_invalid_short_ticket_is_rejected(self):
        response = self.client.post(reverse("accounts:support_ticket_create"), {
            "subject": "Help",
            "category": SupportTicket.Category.OTHER,
            "description": "Too short",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SupportTicket.objects.exists())
