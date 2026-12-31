from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from jobs.models import Job
from publishing.models import Event
from support.models import Message, Rate


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, **options):
        now = timezone.now()
        active = Job.objects.filter(original__isnull=False)
        closed = active.filter(status__in=["live", "paused"], deadline__lte=now).update(
            status="closed", updated=now, closure="Deadline passed"
        )
        stale = active.filter(status="live", next_check__lte=now).update(
            status="paused", updated=now
        )
        Rate.objects.filter(updated__lt=now - timezone.timedelta(days=1)).delete()
        Message.objects.filter(created__lt=now - timezone.timedelta(days=90)).delete()
        Event.objects.create(
            actor="scheduler",
            subject="jobs",
            action="maintenance",
            snapshot={"closed": closed, "paused": stale},
        )
        self.stdout.write(f"{closed} closed, {stale} paused.")
