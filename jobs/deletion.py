"""Two-step, job-only removal for the staff site."""

from django.contrib import admin, messages
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from publishing.models import Event

from .models import Job

SALT = "jobs.delete.confirmation"


def versions(jobs):
    result = []
    for job in jobs:
        released = getattr(job, "release", None)
        result.append(
            [
                job.pk,
                job.updated.isoformat(),
                job.status,
                [released.pk, released.updated.isoformat(), released.status] if released else None,
            ]
        )
    return result


class JobDeletion:
    """Single and bulk requests always review an explicit set of working rows."""

    def has_delete_permission(self, request, obj=None):
        return request.user.has_perm("jobs.delete_job") and self.has_view_permission(request, obj)

    def get_urls(self):
        return [
            path(
                "confirm-removal/",
                self.admin_site.admin_view(self.confirm_removal),
                name="jobs_job_confirm_removal",
            )
        ] + super().get_urls()

    def get_list_display(self, request):
        fields = super().get_list_display(request)
        if self.has_delete_permission(request):
            return (*fields[:2], "remove_link", *fields[2:])
        return fields

    @admin.display(description="Remove")
    def remove_link(self, obj):
        return format_html(
            '<a class="job-delete-link" href="{}" aria-label="Delete {} at {}">Delete</a>',
            reverse("admin:jobs_job_delete", args=[obj.pk]),
            obj.title,
            obj.company,
        )

    def delete_view(self, request, object_id, extra_context=None):
        # The stock delete route only displays a preview. The final POST uses
        # a separate endpoint bound to the reviewed records and staff account.
        if request.method != "GET":
            return HttpResponseNotAllowed(["GET"])
        if not object_id.isascii() or not object_id.isdigit() or len(object_id) > 19:
            raise Http404
        return self.review_removal(request, self.get_queryset(request).filter(pk=object_id))

    @admin.action(permissions=["delete"], description="Delete selected jobs permanently")
    def delete_selected(self, request, queryset):
        return self.review_removal(request, queryset)

    def review_removal(self, request, queryset):
        if not self.has_delete_permission(request):
            raise PermissionDenied
        jobs = list(queryset.order_by("pk"))
        if not jobs:
            raise Http404
        ticket = signing.dumps(
            {"user": request.user.pk, "rows": versions(jobs)}, salt=SALT, compress=True
        )
        return render(
            request,
            "admin/job_removal.html",
            {
                **self.admin_site.each_context(request),
                "title": "Confirm job deletion",
                "jobs": jobs,
                "ticket": ticket,
                "opts": self.model._meta,
            },
        )

    def confirm_removal(self, request):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_delete_permission(request):
            raise PermissionDenied
        try:
            selection = signing.loads(request.POST.get("ticket", ""), salt=SALT, max_age=900)
        except signing.BadSignature:
            self.message_user(
                request,
                "Confirmation expired or invalid. No jobs were deleted. Review your selection again.",
                messages.ERROR,
            )
            return redirect("admin:jobs_job_changelist")
        if selection["user"] != request.user.pk:
            raise PermissionDenied
        if request.POST.get("confirm") != "delete":
            return redirect("admin:jobs_job_changelist")

        ids = [row[0] for row in selection["rows"]]
        with transaction.atomic():
            # Use the same lock order as publication. Never widen a confirmed
            # selection by rerunning its filters against newly created jobs.
            drafts = list(
                self.get_queryset(request)
                .select_related(None)
                .filter(pk__in=ids)
                .order_by("pk")
                .select_for_update()
            )
            copies = Job.objects.filter(original_id__in=ids).order_by("pk").select_for_update()
            published = {job.original_id: job for job in copies}
            for job in drafts:
                job.release = published.get(job.pk)
            if versions(drafts) != selection["rows"]:
                self.message_user(
                    request,
                    "The selection changed. No jobs were deleted. Check the jobs and try again.",
                    messages.WARNING,
                )
                return redirect("admin:jobs_job_changelist")
            self.log_deletions(request, drafts)
            Event.objects.bulk_create(
                [
                    Event(
                        actor=request.user.get_username(),
                        subject=f"jobs.Job/{job.slug}",
                        action="deleted",
                        snapshot={"job_id": job.pk, "company": job.company, "title": job.title},
                    )
                    for job in drafts
                ]
            )
            # The public copy protects its draft. Both own cascading eligibility rows.
            Job.objects.filter(original_id__in=ids).delete()
            Job.objects.filter(original=None, pk__in=ids).delete()
        count = len(drafts)
        self.message_user(
            request,
            f"Deleted {count} job{'s' if count != 1 else ''} permanently.",
            messages.SUCCESS,
        )
        return redirect("admin:jobs_job_changelist")
