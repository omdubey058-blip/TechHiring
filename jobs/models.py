from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector
from django.core.exceptions import ValidationError
from django.db import models as m
from django.utils import timezone

from publishing.models import Content


def address(url):
    p = urlsplit(url)
    if (
        p.scheme != "https"
        or not p.hostname
        or p.username is not None
        or p.password is not None
        or p.port not in (None, 443)
        or "\\" in url
        or any(c.isspace() for c in url)
        or any(c in unquote(p.path) for c in ("..", "\\", "%"))
        or p.hostname in ("bit.ly", "tinyurl.com", "t.co", "shorturl.at", "goo.gl")
    ):
        raise ValueError
    return p.hostname, p.path.rstrip("/") + "/"


class Employer(m.Model):
    name = m.CharField(max_length=90, unique=True)
    slug = m.SlugField(unique=True)
    logo_png = m.TextField(blank=True, editable=False)
    website = m.URLField(blank=True)
    destinations = m.TextField(
        blank=True,
        help_text="One approved HTTPS base per line. Include the employer tenant path on shared recruitment hosts.",
    )
    mark = m.IntegerField(
        default=0,
        choices=[
            (0, "Initial"),
            (1, "Prism"),
            (2, "Wave"),
            (3, "Stack"),
            (4, "Orbit"),
            (5, "Bolt"),
            (6, "Grid"),
        ],
    )

    def clean(self):
        try:
            for u in filter(None, [self.website, *self.destinations.splitlines()]):
                host, path = address(u)
                if host.endswith(".invalid") and not settings.DEMO:
                    raise ValueError
        except ValueError:
            raise ValidationError("Supply complete approved HTTPS destinations.")

    def accepts(self, url):
        try:
            host, path = address(url)
            if host.endswith(".invalid") and not settings.DEMO:
                return False
            # A name-only employer has no reusable URL grants. Publishers
            # verify the individual application link on each preview.
            if not self.destinations and not self.website:
                return True
            return any(
                host == h and path.startswith(base)
                for h, base in map(address, self.destinations.splitlines())
            )
        except ValueError:
            return False

    def __str__(self):
        return self.name


def strings(**kwargs):
    return ArrayField(m.CharField(max_length=80), **kwargs)


class Openings(m.QuerySet):
    def released(self):
        return (
            self.filter(original__isnull=False, **({} if settings.DEMO else {"demo": False}))
            .select_related("employer")
            .prefetch_related(m.Prefetch("rules", queryset=Rule.objects.order_by("pk")))
        )

    def active(self):
        now = timezone.now()
        return (
            self.released()
            .filter(
                m.Q(deadline__isnull=True) | m.Q(deadline__gt=now),
                status="live",
                next_check__gt=now,
            )
            .order_by("-published", "-id")
        )


vector = SearchVector("title", "skills", "company", "summary", config="simple")


class Job(Content):
    objects = Openings.as_manager()
    employer = m.ForeignKey(Employer, on_delete=m.PROTECT)
    company = m.CharField(max_length=90, editable=False)
    # None keeps the current logo, an empty string removes it on publication.
    pending_logo = m.TextField(null=True, blank=True, editable=False)

    @property
    def company_logo(self):
        return self.employer.logo_png if self.pending_logo is None else self.pending_logo

    seo_title = m.CharField(
        "SEO title",
        max_length=150,
        blank=True,
        help_text="Enter the full search title, or leave blank to use the role, employer and site name.",
    )
    meta_description = m.CharField(
        max_length=320,
        blank=True,
        help_text="Write a short, accurate summary. Leave blank to use the job summary.",
    )
    focus_keyword = m.CharField(
        max_length=100,
        blank=True,
        help_text="Private planning note. Check where this phrase appears in the preview.",
    )
    additional_keywords = m.CharField(
        max_length=300,
        blank=True,
        help_text="Optional comma-separated phrases for your own reference. Only staff can see these.",
    )

    @property
    def search_title(self):
        return self.seo_title.strip() or f"{self.title} at {self.company} | {settings.SITE_NAME}"

    @property
    def search_description(self):
        if self.meta_description.strip():
            return " ".join(self.meta_description.split())
        summary = " ".join(self.summary.split())
        return summary if len(summary) <= 160 else summary[:159].rstrip() + "…"

    requisition = m.CharField(max_length=120, blank=True)
    kind = m.CharField(
        max_length=32,
        choices=[
            (k, k) for k in ["Full-time", "Internship", "Graduate trainee", "Part-time", "Contract"]
        ],
        db_index=True,
    )
    cities = strings(help_text="Separate cities with commas")
    mode = m.CharField(
        max_length=12, choices=[(k, k) for k in ["On-site", "Hybrid", "Remote"]], db_index=True
    )
    region = m.CharField(max_length=70, default="India")
    min_years = m.PositiveSmallIntegerField(null=True, blank=True)
    max_years = m.PositiveSmallIntegerField(null=True, blank=True)
    pay = m.CharField(
        max_length=95, blank=True, help_text="Employer-confirmed only. Include currency and period."
    )
    tasks = m.TextField()
    skills = m.TextField()
    preferred = m.TextField(blank=True)
    restrictions = m.TextField(blank=True)
    preparation = m.TextField(blank=True)
    steps = m.TextField()
    source = m.URLField(max_length=1200, blank=True)
    apply = m.URLField(max_length=1200)
    evidence = m.TextField(
        blank=True, help_text="Record manual source, destination and fact checks. Private."
    )
    rights = m.CharField(max_length=200, help_text="Basis for reuse. Private.")
    authorised = m.BooleanField(
        default=False,
        help_text="Employer authorisation and complete job details verified for JobPosting.",
    )
    employer_date = m.DateField(null=True, blank=True)
    verified = m.DateTimeField(null=True, blank=True)
    next_check = m.DateTimeField(null=True, blank=True, db_index=True)
    deadline = m.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Enter in site timezone. For ambiguous cutoffs use a conservative review date instead.",
    )
    deadline_note = m.CharField(
        blank=True, max_length=120, help_text="Original timezone and deadline wording"
    )
    date_only = m.BooleanField(default=False)
    link_checked = m.DateTimeField(null=True, editable=False)
    link_warning = m.CharField(max_length=80, blank=True, editable=False)
    closure = m.CharField(blank=True, max_length=160)

    class Meta(Content.Meta):
        constraints = Content.Meta.constraints + [
            m.UniqueConstraint(
                fields=["employer", "requisition"],
                condition=m.Q(original=None) & ~m.Q(requisition=""),
                name="employer_req",
            ),
            m.CheckConstraint(
                condition=m.Q(max_years__gte=m.F("min_years"))
                | m.Q(max_years=None)
                | m.Q(min_years=None),
                name="years_order",
            ),
        ]
        indexes = [
            GinIndex(vector, name="search_idx"),
            GinIndex(fields=["cities"], name="cities_idx"),
        ]

    @property
    def availability(self):
        if self.status == "closed" or (self.deadline and self.deadline <= timezone.now()):
            return "Closed"
        if self.status != "live" or not self.next_check or self.next_check <= timezone.now():
            return "Under review"
        return "Open"

    @property
    def experience(self):
        a, b = self.min_years, self.max_years
        if a is None:
            return "Not specified"
        if a == b == 0:
            return "Fresher"
        return (str(a) if a == b else f"{a}–{b}" if b is not None else f"{a}+") + " years"

    @property
    def host(self):
        return urlsplit(self.apply).hostname

    @property
    def stop(self):
        return min(x for x in [self.deadline, self.next_check] if x) if self.next_check else None

    def get_absolute_url(self):
        return "/jobs/" + self.slug

    def clean(self):
        if self.employer_id and not all(
            self.employer.accepts(x) for x in [self.source, self.apply] if x
        ):
            raise ValidationError(
                "Use a direct HTTPS application link matching any existing employer destinations."
            )
        if self.min_years is None and self.max_years is not None:
            raise ValidationError("Enter minimum experience too.")
        if (
            self.date_only
            and self.deadline
            and timezone.localtime(self.deadline).time().isoformat() != "23:59:59"
        ):
            raise ValidationError(
                "Use 23:59:59 local time for confirmed inclusive date-only deadlines."
            )

    def save(self, *args, **kw):
        self.company = self.employer.name
        super().save(*args, **kw)


class Rule(m.Model):
    job = m.ForeignKey(Job, on_delete=m.CASCADE, related_name="rules")
    branches = strings(blank=True, default=list)
    degrees = strings(blank=True, default=list)
    batches = strings(blank=True, default=list)

    class Meta:
        indexes = [GinIndex(fields=[key]) for key in ("branches", "degrees", "batches")]

    def clean(self):
        for arr in [self.branches, self.degrees, self.batches]:
            if ("*" in arr and len(arr) > 1) or any(not x.strip() for x in arr):
                raise ValidationError("Use * alone for all or leave blank for unspecified.")
        if any(b != "*" and (not b.isdigit() or len(b) != 4) for b in self.batches):
            raise ValidationError("Use four-digit graduation years.")


class Announcement(m.Model):
    # The private row survives re-publication and owns its delivery history.
    draft = m.ForeignKey(Job, on_delete=m.CASCADE, related_name="announcements")
    channel = m.CharField(max_length=12)
    created = m.DateTimeField(auto_now_add=True)
    state = m.CharField(max_length=12, default="waiting")
    attempts = m.PositiveSmallIntegerField(default=0)
    next_try = m.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [m.UniqueConstraint(fields=["draft", "channel"], name="announce_once")]


class Reminder(m.Model):
    """Retained for data compatibility with older deployments. No mail is sent."""

    day = m.DateField(unique=True)
    sent = m.BooleanField(default=False)
    claimed = m.DateTimeField(default=timezone.now)
