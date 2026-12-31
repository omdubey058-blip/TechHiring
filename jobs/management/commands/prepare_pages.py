from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from publishing.models import Article
from publishing.starter_pages import pages


class Command(BaseCommand):
    help = "Prepare unpublished starter policies for owner review."

    def handle(self, **kwargs):
        if not settings.PUBLISHER:
            raise CommandError("Set PUBLISHER before creating policy drafts.")
        for slug, (title, summary, body) in pages.items():
            _, created = Article.objects.get_or_create(
                slug=slug,
                original=None,
                defaults=dict(
                    title=title, kind="page", author=settings.PUBLISHER, summary=summary, body=body
                ),
            )
            self.stdout.write(f"{slug} - {'draft created' if created else 'left unchanged'}")
