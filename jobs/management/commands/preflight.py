from django.conf import settings as s
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db.models import Q
from django.utils import timezone

from config.ads import live, seller, slots, usable, valid_id
from jobs.alerts import SOCIAL_URLS, channels
from jobs.models import Employer, Job
from publishing.models import Article, Event


class Command(BaseCommand):
    def handle(self, **options):
        issues = []
        if (
            s.DEV
            or s.DEBUG
            or not s.SITE_URL.startswith("https://")
            or any(x in s.SITE_URL for x in ["example.", "localhost", "127.0.0.1", ".invalid"])
        ):
            issues.append("Use production settings and a real HTTPS URL")
        if not s.PUBLISHER:
            issues.append("Complete PUBLISHER")
        try:
            validate_email(s.SUPPORT_EMAIL)
        except ValidationError:
            issues.append("Set a valid SUPPORT_EMAIL")
        if (
            Article.objects.filter(demo=True).exists()
            or Job.objects.filter(demo=True).exists()
            or Employer.objects.filter(
                Q(website__contains=".invalid") | Q(destinations__contains=".invalid")
            ).exists()
        ):
            issues.append("Demo data detected. Use a clean production database")
        for slug in ["about", "privacy", "editorial-policy", "terms", "disclaimer"]:
            if not Article.objects.filter(
                status="live", slug=slug, kind="page", owner_review=True
            ).exists():
                issues.append("Missing approved page " + slug)
        if (
            not Job.objects.active().exists()
            or not Article.objects.filter(status="live", kind="guide").exists()
        ):
            issues.append("Add real jobs and guides or hide empty sections")
        if not Event.objects.filter(
            action="maintenance", at__gte=timezone.now() - timezone.timedelta(days=1)
        ).exists():
            issues.append("Verify maintenance schedule")
        if not User.objects.filter(
            is_staff=True, is_active=True, totpdevice__confirmed=True
        ).exists():
            issues.append("Enrol a staff authenticator")
        if (
            s.ADS_MODE not in ("off", "verify", "live")
            or (s.ADS_MODE != "off" and not valid_id())
            or (s.ADS_MODE == "live" and not live())
            or any(slot and not usable(name, slot) for name, slot in slots().items())
            or (s.ADS_TXT_RECORD and not seller())
        ):
            issues.append("Verify consent, approval, ad IDs, in-feed layout key and seller record")
        urls = channels(None)
        for key, label, setting, _ in SOCIAL_URLS:
            if getattr(s, setting) and not urls[key]:
                issues.append(f"Check {setting}. Use a public {label} profile or channel URL.")
        if s.GOOGLE_SITE_VERIFICATION:
            import re

            if not re.fullmatch(r"[A-Za-z0-9_-]{8,256}", s.GOOGLE_SITE_VERIFICATION):
                issues.append("Enter just the Search Console HTML tag content value")
        if issues:
            raise CommandError("\n".join(issues))
        self.stdout.write("Automated release checks passed. Finish the manual checklist.")
