from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import ChatMessage, GiftGroup, Member, Notification, Wish
from .notifications import deliver_pending, queue_reminders


@override_settings(EMAIL_DELIVERY_ENABLED=True, BREVO_API_KEY="", SITE_URL="https://santa.example")
class HandoverTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.owner, cls.older, cls.first_join = [
            Member.objects.create_user(f"{name}@example.test", password="winter-for-test", first_name=name)
            for name in ("Owner", "Older", "FirstJoin")
        ]
        cls.group = GiftGroup.objects.create(name="Снежный обмен", budget=5000, draw_date=cls.today,
                                             gift_date=cls.today + timedelta(days=1), organizer=cls.owner)
        for member in (cls.owner, cls.first_join, cls.older):
            cls.group.members.add(member)

    def setUp(self):
        self.client.force_login(self.owner)

    def url(self, action, *extra):
        return reverse(action, args=(self.group.pk, *extra))

    def test_three_email_events_are_private_and_reminders_deduplicate(self):
        self.client.post(self.url("draw"))
        self.client.post(self.url("draw"))
        self.client.post(self.url("chat", "giving"), {"body": "Секретный текст"})
        for _ in range(2):
            queue_reminders(self.today)
        self.assertEqual(deliver_pending(), 7)
        self.assertEqual(deliver_pending(), 0)
        self.assertEqual(len(mail.outbox), 7)
        messages = [m for m in mail.outbox if m.subject == "Новое сообщение"]
        self.assertEqual(len(messages), 1)
        pair = self.group.assignments.get(giver=self.owner)
        self.assertEqual(messages[0].to, [pair.recipient.email])
        self.assertIn(self.url("chat", "receiving"), messages[0].body)
        self.assertNotIn(self.owner.first_name, messages[0].body)
        self.assertNotIn("Секретный текст", messages[0].body)
        self.assertCountEqual([m.to[0] for m in mail.outbox if m.subject == "Завтра вручение подарков"],
                              list(self.group.members.values_list("email", flat=True)))

    def test_temporary_mail_failure_does_not_undo_or_duplicate_draw(self):
        self.client.post(self.url("draw"))
        with patch("exchange.notifications.send_mail", side_effect=OSError):
            self.assertEqual(deliver_pending(), 0)
        self.assertEqual(self.group.assignments.count(), 3)
        self.assertEqual(Notification.objects.filter(attempts=1, sent_at=None).count(), 3)
        Notification.objects.update(available_at=timezone.now())
        self.assertEqual(deliver_pending(), 3)
        self.assertEqual(deliver_pending(), 0)

    def test_reveal_is_date_gated_voluntary_and_members_only(self):
        self.client.post(self.url("draw"))
        self.assertNotContains(self.client.get(self.url("group")), "Раскрыть мою пару")
        self.assertEqual(self.client.post(self.url("reveal")).status_code, 403)
        self.group.gift_date = self.today
        self.group.save(update_fields=["gift_date"])
        self.client.post(self.url("reveal"), {"giver": self.older.pk})
        self.client.post(self.url("reveal"))
        self.assertEqual(list(self.group.assignments.filter(revealed=True).values_list("giver_id", flat=True)),
                         [self.owner.pk])
        self.client.force_login(self.first_join)
        page = self.client.get(self.url("group"))
        self.assertEqual([p.giver_id for p in page.context["revealed_pairs"]], [self.owner.pk])
        outsider = Member.objects.create_user("outsider@example.test")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(self.url("group")).status_code, 404)
        self.assertEqual(self.client.post(self.url("reveal")).status_code, 404)

    def test_erasing_organizer_keeps_other_exchanges_and_ends_sessions(self):
        self.client.post(self.url("draw"))
        own = self.group.assignments.get(giver=self.owner)
        other = self.group.assignments.exclude(giver=self.owner).exclude(recipient=self.owner).get()
        self.client.post(self.url("chat", "giving"), {"body": "Личное сообщение"})
        Wish.objects.create(member=self.owner, group=self.group, title="Только моё")
        second_session = Client()
        second_session.force_login(self.owner)
        path = reverse("delete-account")
        self.assertContains(self.client.post(path, {"current_password": "wrong"}), "Неверный пароль")
        self.assertTrue(Member.objects.filter(pk=self.owner.pk).exists())
        self.assertRedirects(self.client.post(path, {"current_password": "winter-for-test"}), reverse("home"))
        self.assertFalse(Member.objects.filter(pk=self.owner.pk).exists())
        self.assertFalse(Wish.objects.filter(title="Только моё").exists())
        self.assertFalse(ChatMessage.objects.filter(assignment=own).exists())
        self.assertFalse(Notification.objects.filter(assignment=own).exists())
        self.assertEqual(second_session.get(self.url("group")).status_code, 302)
        self.group.refresh_from_db()
        self.assertEqual(self.group.organizer_id, self.first_join.pk)
        self.assertTrue(self.group.assignments.filter(pk=other.pk, giver=other.giver, recipient=other.recipient).exists())
        self.client.force_login(own.recipient)
        self.assertContains(self.client.get(self.url("group")), "Ваш Санта удалил аккаунт")
        self.assertEqual(self.client.get(self.url("chat", "receiving")).status_code, 404)
        self.assertEqual(self.client.post(self.url("gift-status", "received")).status_code, 404)

    def test_delete_before_draw_transfers_or_removes_empty_group(self):
        solo = GiftGroup.objects.create(name="Один", organizer=self.owner, budget=10,
                                        draw_date=self.today, gift_date=self.today)
        solo.members.add(self.owner)
        self.group.exclusions.create(first=self.owner, second=self.older)
        self.client.post(reverse("delete-account"), {"current_password": "winter-for-test"})
        self.group.refresh_from_db()
        self.assertFalse(GiftGroup.objects.filter(pk=solo.pk).exists())
        self.assertEqual(self.group.organizer_id, self.first_join.pk)
        self.assertEqual(self.group.members.count(), 2)
        self.assertFalse(self.group.exclusions.exists())
