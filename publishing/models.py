from django.conf import settings
from django.db import models as m
from django.utils import timezone


class Content(m.Model):
    """Working rows remain private. Publication creates a separate public copy."""

    original = m.OneToOneField(
        "self", null=True, blank=True, on_delete=m.PROTECT, related_name="release", editable=False
    )
    slug = m.SlugField(max_length=155)
    title = m.CharField(max_length=145)
    author = m.CharField(max_length=85)
    summary = m.TextField()
    status = m.CharField(default="draft", max_length=15, db_index=True, editable=False)
    published = m.DateTimeField(null=True, editable=False)
    updated = m.DateTimeField(default=timezone.now, editable=False)
    reviewer = m.CharField(blank=True, max_length=150, editable=False)
    demo = m.BooleanField(default=False, editable=False)

    class Meta:
        abstract = True
        permissions = [("publish", "Approve and withdraw content")]
        constraints = [
            m.UniqueConstraint(fields=["slug"], condition=m.Q(original=None), name="%(class)s_slug")
        ]

    def __str__(self):
        return self.title


class ArticleQuery(m.QuerySet):
    def visible(self):
        return self.filter(
            status="live", original__isnull=False, **({} if settings.DEMO else {"demo": False})
        )


class Article(Content):
    objects = ArticleQuery.as_manager()
    kind = m.CharField(
        max_length=10, choices=[("guide", "Guide"), ("page", "Site page")], default="guide"
    )
    body = m.TextField(help_text="Markdown. Optional <!--ad--> between substantial guide sections.")
    sources = m.TextField(blank=True)
    allow_ad = m.BooleanField(default=False)
    owner_review = m.BooleanField(
        default=False, help_text="Confirm owner details and disclosures before release."
    )

    def get_absolute_url(self):
        return ("/guides/" if self.kind == "guide" else "/") + self.slug


class Event(m.Model):
    at = m.DateTimeField(default=timezone.now)
    actor = m.CharField(max_length=150)
    subject = m.CharField(max_length=200)
    action = m.CharField(max_length=60)
    snapshot = m.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-at"]
