import json
from datetime import timedelta

from django.conf import settings
from django.core import serializers
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from jobs.models import Employer, Job

from .models import Event


def record(obj, user, action):
    data = [obj]
    if isinstance(obj, Job):
        data.extend(obj.rules.all())
    Event.objects.create(
        actor=user.username,
        subject=f"{obj._meta.label}/{obj.slug}",
        action=action,
        snapshot=json.loads(serializers.serialize("json", data)),
    )


@transaction.atomic
def transition(obj, user, action, *, revision=None):
    model = type(obj)
    if not user.is_staff or not user.has_perm(
        obj._meta.app_label
        + (".change_" + obj._meta.model_name if action == "submit" else ".publish")
    ):
        raise PermissionDenied
    draft = model.objects.select_for_update().get(pk=obj.pk, original=None)
    release = model.objects.select_for_update().filter(original=draft).first()
    now = timezone.now()
    if action == "submit":
        draft.status = "review"
    elif action in ("publish", "direct"):
        if action == "direct":
            if revision != draft.updated.isoformat() or draft.status not in ("draft", "review"):
                raise ValidationError(
                    "This preview has changed. Check the current draft before publishing."
                )
            if isinstance(draft, Job):
                draft.verified = now
                draft.next_check = now + timedelta(days=settings.REVIEW_DAYS)
        elif draft.status != "review":
            raise ValidationError("Submit the draft for review first.")
        draft.full_clean()
        if not all(value.strip() for value in (draft.author, draft.title, draft.summary)):
            raise ValidationError("Missing content.")
        if draft.demo and not settings.DEMO:
            raise ValidationError("Demo content disabled.")
        if isinstance(draft, Job):
            draft.employer.full_clean()
            if not all(
                v.strip()
                for v in [
                    draft.skills,
                    draft.tasks,
                    draft.steps,
                    draft.rights,
                ]
            ):
                raise ValidationError("Complete the job details and reuse rights.")
            if not draft.rules.exists():
                raise ValidationError("Add an eligibility row, even if unspecified.")
            for rule in draft.rules.all():
                rule.full_clean()
            if (
                not draft.verified
                or not draft.next_check
                or not draft.verified
                <= now
                < draft.next_check
                <= draft.verified + timedelta(days=settings.REVIEW_DAYS)
            ):
                raise ValidationError(
                    "Verify manually and schedule a future check within the review period."
                )
            if draft.deadline and draft.deadline <= now:
                raise ValidationError("Deadline has passed.")
            if release and release.availability != "Open" and draft.verified <= release.verified:
                raise ValidationError("Reopening requires fresh verification.")
            if draft.employer_date and draft.employer_date > timezone.localdate():
                raise ValidationError("Employer posting date is in the future.")
        elif draft.kind == "page" and draft.slug not in [
            "about",
            "privacy",
            "disclaimer",
            "terms",
            "editorial-policy",
        ]:
            raise ValidationError("Choose a valid information page slug.")
        elif draft.kind == "page" and not draft.owner_review and not settings.DEMO:
            raise ValidationError("Owner sign-off required.")
        if isinstance(draft, Job) and draft.pending_logo is not None:
            Employer.objects.filter(pk=draft.employer_id).update(logo_png=draft.pending_logo)
            draft.pending_logo = None
        if release:
            record(release, user, "replaced")
            release.delete()
        first_publication = not draft.published
        draft.published = draft.published or now
        draft.updated = now
        draft.status = "published"
        draft.reviewer = user.username
        draft.save()
        public = model.objects.get(pk=draft.pk)
        public.pk = None
        public.status = "live"
        public.published = draft.published
        public.updated = now
        public.reviewer = user.username
        public.original = draft
        if isinstance(draft, Job):
            # Keep editorial keyword notes on the private working record only.
            public.focus_keyword = public.additional_keywords = ""
        public.save()
        if isinstance(draft, Job):
            if first_publication and not public.demo and not settings.DEV:
                from jobs.alerts import enqueue

                enqueue(draft)
            for rule in draft.rules.all():
                rule.pk = None
                rule.job = public
                rule.save()
    elif action in ["paused", "closed"]:
        if not release:
            raise ValidationError("No published copy.")
        if isinstance(release, Job):
            release.closure = "Paused by publisher" if action == "paused" else "Closed by publisher"
        release.status = draft.status = action
        release.updated = now
        release.save()
    else:
        raise ValueError(action)
    if action not in ("direct", "publish"):
        draft.save()
    record(draft, user, action)
