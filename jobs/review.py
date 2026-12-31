"""The public release is the source of truth, even while a new draft is open."""

from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path
from django.utils import timezone

from publishing.models import Event
from support.models import Message

from .alerts import share
from .models import Announcement, Job


def queues():
    now = timezone.now()
    soon = now + timedelta(hours=48)
    base = Job.objects.released().order_by("next_check", "pk")
    valid = base.filter(Q(deadline=None) | Q(deadline__gt=now))
    active = valid.filter(status="live", next_check__gt=now)
    return {
        "review": valid.filter(status__in=["live", "paused"]).filter(
            Q(status="paused") | Q(next_check__lte=soon) | Q(next_check=None) | ~Q(link_warning="")
        ),
        "closing": active.filter(deadline__lte=soon).order_by("deadline"),
        "active": active,
        "expired": base.filter(Q(status="closed") | Q(deadline__lte=now)).order_by("-updated"),
    }


@transaction.atomic
def reverify(request, pk):
    draft = get_object_or_404(Job.objects.select_for_update(), pk=pk, original=None)
    job = get_object_or_404(Job.objects.select_for_update(), original=draft)
    now = timezone.now()
    if (
        request.POST.get("version") != job.updated.isoformat()
        or request.POST.get("release") != str(job.pk)
        or request.POST.get("checked") != "yes"
    ):
        raise ValidationError(
            "Check the current application page and confirm the vacancy is still open."
        )
    if job.status not in ("live", "paused") or (job.deadline and job.deadline <= now):
        raise ValidationError(
            "This role has closed. Update and preview it before publishing again."
        )
    if (
        draft.status == "paused"
        or job.closure == "Paused by publisher"
        or not job.employer.accepts(job.apply)
        or (job.demo and not settings.DEMO)
    ):
        raise ValidationError("Manually paused or invalid listing. Review it in the editor.")
    timing = dict(verified=now, next_check=now + timedelta(days=settings.REVIEW_DAYS))
    Job.objects.filter(pk=job.pk).update(
        **timing, status="live", updated=now, link_warning="", link_checked=now
    )
    if draft.status == "published":
        Job.objects.filter(pk=draft.pk).update(**timing)
    Event.objects.create(
        actor=request.user.username,
        subject="jobs.Job/" + job.slug,
        action="reverified",
        snapshot={"release": job.pk, "next_check": timing["next_check"].isoformat()},
    )


class JobReviews:
    def get_urls(self):
        return [
            path("review/", self.admin_site.admin_view(self.queue), name="jobs_review"),
            path(
                "<int:pk>/reverify/", self.admin_site.admin_view(self.confirm), name="jobs_reverify"
            ),
        ] + super().get_urls()

    def permitted(self, request):
        if not self.has_publish_permission(request) or not self.has_change_permission(request):
            raise PermissionDenied

    def confirm(self, request, pk):
        from django.http import HttpResponseNotAllowed

        self.permitted(request)
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        try:
            reverify(request, pk)
            messages.success(request, "Verification saved. The published job is active.")
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        return redirect("admin:jobs_review")

    def queue(self, request):
        self.permitted(request)
        sets = queues()
        section = request.GET.get("show", "review")
        if section not in sets:
            section = "review"
        page = Paginator(
            sets[section].select_related("original").prefetch_related("original__announcements"), 20
        ).get_page(request.GET.get("page"))
        for job in page:
            if job.availability == "Open" and not job.demo:
                job.share = share(job)
        labels = {
            "review": "Check soon",
            "closing": "Closing soon",
            "active": "Active",
            "expired": "Closed",
        }
        return render(
            request,
            "admin/reviews.html",
            {
                **self.admin_site.each_context(request),
                "title": "Job verification",
                "section": section,
                "tabs": [(k, labels[k], v.count()) for k, v in sets.items()],
                "page": page,
                "reports": Message.objects.filter(resolved=False).count(),
                "failed": Announcement.objects.filter(state="failed").count(),
            },
        )
