import base64
import json
import os
from datetime import timedelta
from unittest.mock import patch

import http_ece
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from requests import Response

from .models import GiftGroup, Member, Notification, PushSubscription
from .notifications import deliver_pending, queue_reminders


def encoded(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


@override_settings(EMAIL_DELIVERY_ENABLED=False, SITE_URL="https://santa.example")
class DeviceDeliveryTests(TestCase):
    def setUp(self):
        self.member = Member.objects.create_user("member@example.test")
        self.other = Member.objects.create_user("other@example.test")
        self.client.force_login(self.member)
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.auth = os.urandom(16)
        self.endpoint = "https://updates.push.services.mozilla.com/wpush/v2/test"
        self.payload = {"endpoint": self.endpoint, "keys": {
            "p256dh": encoded(self.key.public_key().public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)), "auth": encoded(self.auth)}}
        self.path = reverse("push-subscription")
        self.group = GiftGroup.objects.create(name="Тест", organizer=self.member, budget=500,
                                              draw_date=timezone.localdate(), gift_date=timezone.localdate()+timedelta(days=1))
        self.group.members.add(self.member, self.other)

    def test_subscription_does_not_move_between_accounts(self):
        self.assertEqual(self.client.post(self.path, dict(self.payload, endpoint="https://example.org"),
                                          content_type="application/json").status_code, 400)
        for _ in range(2):
            self.assertTrue(self.client.post(self.path, self.payload, content_type="application/json").json()["enabled"])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.path, self.payload, content_type="application/json").status_code, 409)
        self.client.post(self.path, {"endpoint": self.endpoint, "remove": True}, content_type="application/json")
        self.assertTrue(PushSubscription.objects.filter(member=self.member).exists())
        self.client.force_login(self.member)
        self.client.post(self.path, {"endpoint": self.endpoint, "remove": True}, content_type="application/json")
        self.assertFalse(PushSubscription.objects.exists())

    def test_all_push_events_are_encrypted_for_the_subscribed_browser(self):
        self.client.post(self.path, self.payload, content_type="application/json")
        self.client.post(reverse("draw", args=[self.group.pk]))
        self.client.force_login(self.other)
        self.client.post(reverse("chat", args=[self.group.pk, "giving"]), {"body": "Личный текст"})
        queue_reminders(timezone.localdate())
        received = []

        def accept(url, **kwargs):
            self.assertEqual(url, self.endpoint)
            self.assertIn("authorization", {k.lower() for k in kwargs["headers"]})
            plain = http_ece.decrypt(kwargs["data"], private_key=self.key, auth_secret=self.auth, version="aes128gcm")
            received.append(json.loads(plain))
            response = Response()
            response.status_code = 201
            response._content = b""
            return response

        with patch("requests.Session.post", side_effect=accept):
            self.assertEqual(deliver_pending(), 3)
        self.assertCountEqual([item["title"] for item in received],
                              ["Жеребьёвка прошла", "Новое сообщение", "Завтра вручение подарков"])
        self.assertNotIn("Личный текст", str(received))
        self.assertEqual(deliver_pending(), 0)

    def test_expired_subscription_is_removed(self):
        self.client.post(self.path, self.payload, content_type="application/json")
        queue_reminders(timezone.localdate())
        response = Response()
        response.status_code = 410
        response._content = b"expired"
        with patch("requests.Session.post", return_value=response):
            self.assertEqual(deliver_pending(), 0)
        self.assertFalse(Notification.objects.exists())
        self.assertFalse(PushSubscription.objects.exists())
