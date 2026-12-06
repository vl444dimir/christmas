import base64
import hashlib
import hmac
import json
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.templatetags.static import static
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from requests import Session

from .models import PushSubscription


def signing_key():
    seed = hmac.digest(settings.SECRET_KEY.encode(), b"exchange/web-push/v1", hashlib.sha256)
    return ec.derive_private_key(1 + int.from_bytes(seed[:31], "big"), ec.SECP256R1())


def public_key():
    raw = signing_key().public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode_key(value, length):
    if not isinstance(value, str) or len(value) > 90:
        raise ValueError
    raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    if len(raw) != length:
        raise ValueError
    return raw


@login_required
@require_POST
@never_cache
def subscription(request):
    try:
        if len(request.body) > 4096:
            raise ValueError
        data = json.loads(request.body)
        endpoint = data["endpoint"]
        url = urlsplit(endpoint)
        host = url.hostname or ""
        allowed = (host in {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"}
                   or host.endswith((".push.services.mozilla.com", ".notify.windows.com", ".push.apple.com")))
        if not (allowed and url.scheme == "https" and url.port in (None, 443)
                and url.username is None and not url.fragment and len(endpoint) <= 2048):
            raise ValueError
        if data.get("status"):
            enabled = PushSubscription.objects.filter(member=request.user, endpoint=endpoint).exists()
            return JsonResponse({"enabled": enabled})
        if data.get("remove"):
            PushSubscription.objects.filter(member=request.user, endpoint=endpoint).delete()
            return JsonResponse({"enabled": False})
        keys = data["keys"]
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), decode_key(keys["p256dh"], 65))
        decode_key(keys["auth"], 16)
    except (ValueError, KeyError, TypeError, AttributeError):
        return JsonResponse({"error": "Устройство передало неверную подписку."}, status=400)
    saved, created = PushSubscription.objects.get_or_create(
        endpoint=endpoint, defaults={"member": request.user, "p256dh": keys["p256dh"], "auth": keys["auth"]})
    if not created and (saved.member_id != request.user.pk or saved.p256dh != keys["p256dh"] or saved.auth != keys["auth"]):
        return JsonResponse({"error": "Подписка принадлежит другому сеансу."}, status=409)
    return JsonResponse({"enabled": True})


def send_push(device, title, path, event_key):
    info = {"endpoint": device.endpoint, "keys": {"p256dh": device.p256dh, "auth": device.auth}}
    payload = json.dumps({"title": title, "url": path, "tag": event_key, "icon": static("exchange/mark.png")})
    subject = settings.SITE_URL if settings.SITE_URL.startswith("https://") else "mailto:santa@localhost.localdomain"
    try:
        with Session() as session:
            session.max_redirects = 0
            response = webpush(info, payload, vapid_private_key=Vapid(private_key=signing_key()),
                               vapid_claims={"sub": subject}, ttl=86400, timeout=8, requests_session=session)
    except WebPushException as error:
        if error.response is not None and error.response.status_code in (404, 410):
            device.delete()
            return False
        raise OSError("Сервис push временно недоступен") from error
    if not 200 <= response.status_code < 300:
        raise OSError("Сервис push не принял уведомление")
    return True
