from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import Message


class PenPalWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.writer = get_user_model().objects.create_user("rowan")
        cls.reader = get_user_model().objects.create_user("riley")

    def setUp(self):
        self.client.force_login(self.writer)
        self.recipient = Client()
        self.recipient.force_login(self.reader)

    def post_letter(self, content):
        return self.client.post(
            reverse("send-new-message"), {"content": content}, content_type="application/json"
        )

    def test_introduction_becomes_a_mutual_conversation(self):
        first = self.post_letter("What are you reading?")
        self.assertEqual(first.status_code, 200)
        letter_id = first.json()["id"]
        incoming = self.recipient.get(reverse("message-list")).json()
        self.assertEqual([item["id"] for item in incoming], [letter_id])
        self.assertEqual(self.client.get(reverse("get-users")).json(), [])
        self.assertEqual(self.recipient.get(reverse("notifications")).context["pending_letter_count"], 1)
        premature_chat = self.client.post(
            reverse("send-chat-message"), {"receiver_id": self.reader.pk, "content": "Hello again"},
            content_type="application/json",
        )
        self.assertEqual(premature_chat.status_code, 403)

        accept_url = reverse("accept-message", args=[letter_id])
        self.assertEqual(self.recipient.post(accept_url).status_code, 200)
        self.assertEqual(self.recipient.post(accept_url).status_code, 200)
        self.assertEqual(self.recipient.get(reverse("message-list")).json(), [])
        self.assertEqual(self.recipient.get(reverse("notifications")).context["pending_letter_count"], 0)
        for browser, partner in [(self.client, self.reader), (self.recipient, self.writer)]:
            self.assertEqual([u["username"] for u in browser.get(reverse("get-users")).json()], [partner.username])

        reply = self.recipient.post(
            reverse("send-chat-message"), {"receiver_id": self.writer.pk, "content": "A book of short stories."},
            content_type="application/json",
        )
        self.assertEqual(reply.status_code, 200)
        history = self.client.get(reverse("chatlog-with-user", args=[self.reader.username]), {"include_letter": "1"})
        self.assertEqual([row["content"] for row in history.json()], ["What are you reading?", "A book of short stories."])
        self.assertEqual(self.client.get(reverse("unread-chat-senders")).json()["unread_senders"], [self.reader.username])
        self.client.post(reverse("mark-chat-with-user-read", args=[self.reader.username]),
                         {"through_id": reply.json()["id"]}, content_type="application/json")
        self.assertEqual(self.client.get(reverse("unread-chat-senders")).json()["unread_senders"], [])
        self.assertEqual(self.post_letter("Another introduction").status_code, 400)

    def test_pending_letter_and_decline_do_not_create_contacts(self):
        letter_id = self.post_letter("Hello there").json()["id"]
        self.assertEqual(self.post_letter("Hello again").status_code, 400)
        self.assertEqual(self.recipient.post(reverse("decline-message", args=[letter_id])).status_code, 200)
        self.assertEqual(self.recipient.get(reverse("get-users")).json(), [])
        self.assertEqual(self.recipient.get(reverse("message-list")).json(), [])
        self.assertEqual(Message.objects.get(pk=letter_id).status, Message.DECLINED)

    def test_letter_validation_keeps_outbox_clean(self):
        for invalid in ("  ", "x" * 4001):
            with self.subTest(size=len(invalid)):
                self.assertEqual(self.post_letter(invalid).status_code, 400)
        self.assertFalse(Message.objects.exists())


class AccountPageTests(TestCase):
    def test_guest_registers_and_returns_to_inbox(self):
        inbox = reverse("inbox")
        signed_out = self.client.get(inbox)
        self.assertRedirects(signed_out, reverse("login") + "?next=" + inbox)
        self.assertContains(self.client.get(reverse("letter")), "New letter")
        password = "Morning pen pals 457!"
        register = self.client.post(reverse("register"), {
            "username": "maple", "password1": password, "password2": password, "next": inbox,
        })
        self.assertRedirects(register, inbox)
        self.assertTrue(self.client.get(reverse("notifications")).wsgi_request.user.is_authenticated)
        self.client.post(reverse("logout"))
        self.assertRedirects(self.client.get(inbox), reverse("login") + "?next=" + inbox)
        login = self.client.post(reverse("login"), {"username": "maple", "password": password, "next": inbox})
        self.assertRedirects(login, inbox)

    def test_invalid_registration_displays_help_in_the_form(self):
        page = self.client.post(reverse("register"), {
            "username": "maple", "password1": "first entry", "password2": "different entry",
        })
        self.assertEqual(page.status_code, 200)
        self.assertIn("password2", page.context["form"].errors)
        self.assertContains(page, 'id="id_password2_error"')
