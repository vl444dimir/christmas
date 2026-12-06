import json
import logging
from datetime import timedelta
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .models import GiftGroup, Notification, PushSubscription
from .push import send_push

log = logging.getLogger(__name__)


def queue_events(group, event, events):
    """Store independent deliveries for each participant and enabled channel."""
    devices = {}
    for device in PushSubscription.objects.filter(member_id__in=[row[0] for row in events]):
        devices.setdefault(device.member_id, []).append(device)
    queued = []
    now = timezone.now()
    for member_id, pair_id, key in events:
        targets = devices.get(member_id, [])
        if settings.EMAIL_DELIVERY_ENABLED:
            targets = [None, *targets]
        for target in targets:
            queued.append(Notification(
                group=group, member_id=member_id, assignment_id=pair_id, event=event,
                subscription=target, event_key=f"{key}:push:{target.pk}" if target else key, available_at=now,
            ))
    Notification.objects.bulk_create(queued, ignore_conflicts=True)


def queue_reminders(today):
    tomorrow = today + timedelta(days=1)
    groups = GiftGroup.objects.filter(gift_date=tomorrow).prefetch_related("members")
    for group in groups:
        queue_events(group, "reminder", [
            (member.pk, None, f"reminder:{group.pk}:{member.pk}:{tomorrow}")
            for member in group.members.all()
        ])


def send_notification(item):
    title, body = {
        "draw": ("Жеребьёвка прошла", "Откройте группу, чтобы узнать, кому вы дарите подарок."),
        "message": ("Новое сообщение", "В вашем анонимном чате появилось сообщение."),
        "reminder": ("Завтра вручение подарков", "Проверьте дату и детали обмена в группе."),
    }[item.event]
    path = reverse("group", args=[item.group_id])
    if item.event == "message":
        role = "giving" if item.member_id == item.assignment.giver_id else "receiving"
        path = reverse("chat", args=[item.group_id, role])
    if item.subscription_id:
        return send_push(item.subscription, title, path, item.event_key)
    body = f"{body}\n\nГруппа: {item.group.name}\n{settings.SITE_URL}{path}"
    if settings.BREVO_API_KEY:
        payload = {"sender": {"email": settings.DEFAULT_FROM_EMAIL, "name": "Тайный Санта"},
                   "to": [{"email": item.member.email}], "subject": title, "textContent": body,
                   "headers": {"IdempotencyKey": item.event_key}}
        request = Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode(),
                          headers={"api-key": settings.BREVO_API_KEY, "Content-Type": "application/json"})
        with urlopen(request, timeout=10) as response:
            if response.status != 201:
                raise OSError("Письмо не принято почтовым сервисом")
    else:
        send_mail(title, body, settings.DEFAULT_FROM_EMAIL, [item.member.email])
    return True


def deliver_pending(limit=50):
    sent = 0
    for _ in range(limit):
        with transaction.atomic():
            item = (Notification.objects.select_for_update(skip_locked=True, of=("self",))
                    .select_related("member", "group", "assignment", "subscription")
                    .filter(sent_at=None, available_at__lte=timezone.now()).order_by("available_at", "pk").first())
            if item is None:
                break
            if item.event == "reminder" and item.group.gift_date <= timezone.localdate():
                item.delete()
                continue
            try:
                delivered = send_notification(item)
            except (OSError, ValueError) as exc:
                item.attempts += 1
                item.available_at = timezone.now() + timedelta(minutes=min(60, 2 ** min(item.attempts, 6)))
                item.save(update_fields=["attempts", "available_at"])
                log.warning("Notification %s deferred (%s)", item.pk, type(exc).__name__)
            else:
                if not delivered:
                    continue
                item.sent_at = timezone.now()
                item.save(update_fields=["sent_at"])
                sent += 1
    return sent
