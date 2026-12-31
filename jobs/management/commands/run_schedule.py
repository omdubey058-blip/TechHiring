from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from jobs.alerts import dispatch
from jobs.linkcheck import scan


class Command(BaseCommand):
    help = "Expire old openings, dispatch queued alerts and check links."

    def handle(self, **options):
        call_command("maintain_jobs")
        failures = dispatch()
        scan()
        if failures:
            raise CommandError(
                f"{failures} channel deliveries failed. Check the web service environment."
            )
