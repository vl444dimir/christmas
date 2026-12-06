import logging
import os
import time
from threading import Thread

from django.db import close_old_connections
from django.utils import timezone
from waitress import serve

from config.wsgi import application
from exchange.notifications import deliver_pending, queue_reminders


def run_delivery():
    next_reminder_check = 0
    while True:
        try:
            close_old_connections()
            if time.monotonic() >= next_reminder_check:
                queue_reminders(timezone.localdate())
                next_reminder_check = time.monotonic() + 60
            deliver_pending()
        except Exception:
            logging.getLogger(__name__).exception("Notification worker will retry")
        time.sleep(10)


if __name__ == "__main__":
    Thread(target=run_delivery, name="notifications", daemon=True).start()
    serve(application, host="0.0.0.0", port=int(os.getenv("PORT", "8000")),
          url_scheme="https" if os.getenv("DJANGO_HTTPS") == "1" else "http")
