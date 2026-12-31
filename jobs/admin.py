from urllib.parse import urlsplit
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.db.models import Q
from django.utils.text import slugify

from publishing.admin import Editorial

from .deletion import JobDeletion
from .logos import encode_logo
from .models import Employer, Job, Rule
from .review import JobReviews


class Eligibility(admin.StackedInline):
    model = Rule
    extra = 1
    verbose_name_plural = "Eligibility · Separate values with commas. Leave unknowns blank."


@admin.register(Employer)
class Companies(admin.ModelAdmin):
    list_display = ("name", "website")
    search_fields = ("name",)

    def get_readonly_fields(self, request, obj=None):
        return (
            ("name", "slug", "destinations", "website", "mark")
            if obj and obj.job_set.exists()
            else ()
        )


class JobForm(forms.ModelForm):
    company_name = forms.CharField(
        label="Employer",
        max_length=90,
        widget=forms.TextInput(attrs={"placeholder": "Company name", "class": "vTextField"}),
    )
    company_logo = forms.FileField(
        label="Company logo",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
        help_text="Optional PNG, JPG or WebP, up to 2 MB. Publishing updates the logo on every job for this employer.",
    )
    remove_logo = forms.BooleanField(
        required=False, label="Remove this employer’s logo on publication"
    )
    can_create_company = False

    def clean_company_logo(self):
        upload = self.cleaned_data["company_logo"]
        return encode_logo(upload) if upload else None

    class Meta:
        model = Job
        fields = "__all__"
        widgets = {
            "meta_description": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Summarise the role, location and eligibility."}
            ),
        }
        labels = {
            "slug": "URL slug",
            "apply": "Application link",
            "kind": "Job type",
            "mode": "Work mode",
            "min_years": "Minimum experience (years)",
            "max_years": "Maximum experience (years)",
            "tasks": "Responsibilities",
            "steps": "How to apply",
            "rights": "Right to publish",
            "authorised": "Eligible for JobPosting markup",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["company_name"] = self.instance.company

    def clean(self):
        data = super().clean()
        name = " ".join(data.get("company_name", "").split())
        if not name:
            return data
        company = Employer.objects.filter(name__iexact=name).first()
        if not company and not self.can_create_company:
            self.add_error(
                "company_name", "Choose an existing employer or ask a publisher to add it."
            )
            return data
        if (
            company
            and data.get("requisition")
            and Job.objects.filter(original=None, employer=company, requisition=data["requisition"])
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            self.add_error("requisition", "This employer already has a job with that ID.")
        if self.instance.pk and (
            self.instance.employer_id != getattr(company, "pk", None)
            or self.instance.apply != data.get("apply")
        ):
            # Never attach an old source link to a different application.
            self.instance.source = ""
        if self.instance.employer_id != getattr(company, "pk", None):
            self.instance.pending_logo = None
        if data.get("remove_logo"):
            if data.get("company_logo"):
                self.add_error("company_logo", "Choose either upload or removal.")
            elif not company or self.instance.employer_id != company.pk:
                self.add_error(
                    "remove_logo", "Edit an existing job for this employer to remove its logo."
                )
            else:
                self.instance.pending_logo = ""
        elif data.get("company_logo"):
            self.instance.pending_logo = data["company_logo"]
        self.instance.employer = company or Employer(name=name)
        if data.get("apply") and not self.instance.employer.accepts(data["apply"]):
            self.add_error("apply", "Use a direct HTTPS link allowed for this employer.")
        return data


@admin.register(Job)
class Jobs(JobReviews, JobDeletion, Editorial):
    change_list_template = "admin/job_list.html"
    actions = [*Editorial.actions, "delete_selected"]

    class Media:
        css = {"all": ("css/job-removal.css",)}
        js = ("js/job-removal.js",)

    form = JobForm
    inlines = [Eligibility]
    list_display = ("company",) + Editorial.list_display + ("next_check", "deadline")
    search_fields = Editorial.search_fields + (
        "company",
        "requisition",
        "seo_title",
        "focus_keyword",
        "additional_keywords",
    )
    list_filter = Editorial.list_filter + ("mode",)
    fieldsets = (
        (
            "Job details",
            {
                "fields": (
                    "company_name",
                    "company_logo",
                    "title",
                    "kind",
                    "mode",
                    "cities",
                    "summary",
                )
            },
        ),
        (
            "Qualifications and work",
            {"fields": ("min_years", "max_years", "pay", "tasks", "skills", "preferred")},
        ),
        ("Application", {"fields": ("apply", "steps", "deadline", "author", "rights")}),
        (
            "Job SEO",
            {
                "classes": ("collapse", "job-seo"),
                "fields": (
                    "seo_title",
                    "meta_description",
                    "slug",
                    "focus_keyword",
                    "additional_keywords",
                ),
            },
        ),
        (
            "Additional details",
            {
                "classes": ("collapse",),
                "fields": (
                    "remove_logo",
                    "region",
                    "requisition",
                    "employer_date",
                    "deadline_note",
                    "date_only",
                    "authorised",
                ),
            },
        ),
    )

    def render_change_form(self, request, context, *args, **kwargs):
        context["job_url_prefix"] = settings.SITE_URL + "/jobs/"
        return super().render_change_form(request, context, *args, **kwargs)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if "slug" in form.base_fields:
            form.base_fields[
                "slug"
            ].help_text = "Use letters, numbers and hyphens or leave blank to generate it. The URL is fixed after publication."
        form.can_create_company = request.user.has_perm("jobs.add_employer")
        return form

    def get_readonly_fields(self, request, obj=None):
        return super().get_readonly_fields(request, obj) + (
            () if self.has_publish_permission(request) else ("authorised",)
        )

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        if not form.instance.rules.exists():
            Rule.objects.create(job=form.instance)

    def save_model(self, request, obj, form, change):
        if not self.has_publish_permission(request):
            obj.authorised = False
        if not obj.employer_id:
            name = obj.employer.name
            obj.employer, _ = Employer.objects.get_or_create(
                name=name,
                defaults={"slug": (slugify(name)[:40] or "company") + "-" + uuid4().hex[:8]},
            )
        super().save_model(request, obj, form, change)
        u = urlsplit(obj.apply)
        matches = (
            Job.objects.filter(original=None)
            .exclude(pk=obj.pk)
            .filter(
                Q(apply__istartswith="https://" + u.hostname + u.path.rstrip("/"))
                | Q(employer=obj.employer, title__iexact=obj.title, cities__overlap=obj.cities)
            )
        )
        if matches.exists():
            self.message_user(
                request,
                "Possible duplicate. Compare with "
                + ", ".join(matches.values_list("slug", flat=True)[:4]),
                messages.WARNING,
            )
