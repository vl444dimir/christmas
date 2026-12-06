from django.core.management.base import BaseCommand
from django.utils import timezone

from exchange.notifications import deliver_pending, queue_reminders


class Command(BaseCommand):
    help = "Запланировать завтрашние напоминания и доставить ожидающие письма."

    def handle(self, *args, **options):
        queue_reminders(timezone.localdate())
        self.stdout.write(f"Доставлено писем: {deliver_pending()}")
