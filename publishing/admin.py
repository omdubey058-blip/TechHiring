from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.text import slugify

from .models import Article, Event
from .services import record, transition


class Editorial(admin.ModelAdmin):
    list_display = ("title", "status", "public_state", "updated", "preview")
    list_filter = ("status", "kind", "demo")
    search_fields = ("title", "slug", "author")
    readonly_fields = ("status", "published", "reviewer", "updated", "preview")
    actions = ["pause", "close"]
    change_form_template = "admin/post_form.html"

    def get_changeform_initial_data(self, request):
        return {"author": (request.user.get_full_name() or request.user.get_username())[:85]}

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if "slug" in form.base_fields:
            form.base_fields["slug"].required = False
            form.base_fields["slug"].help_text = "Leave blank to generate a URL from the title."
        return form

    def response_add(self, request, obj, post_url_continue=None):
        return redirect("admin:" + self.model._meta.model_name + "_preview", obj.pk)

    def response_change(self, request, obj):
        return redirect("admin:" + self.model._meta.model_name + "_preview", obj.pk)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(original=None).select_related("release")

    def has_delete_permission(self, *args, **kwargs):
        return False

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (("slug", "kind") if obj and obj.published else ())

    def save_model(self, request, obj, form, change):
        if not obj.slug:
            prefix = obj.employer.name + " " if hasattr(obj, "employer") else ""
            base = slugify(prefix + obj.title)[:145] or self.model._meta.model_name
            obj.slug = base
            number = 2
            while (
                self.model.objects.filter(original=None, slug=obj.slug).exclude(pk=obj.pk).exists()
            ):
                obj.slug = f"{base}-{number}"
                number += 1
        obj.status = "draft"
        obj.updated = timezone.now()
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        record(form.instance, request.user, "edited")

    def get_urls(self):
        return [
            path(
                "<int:pk>/preview/",
                self.admin_site.admin_view(self.inspect),
                name=self.model._meta.model_name + "_preview",
            )
        ] + super().get_urls()

    def preview(self, obj):
        if obj and obj.pk:
            return format_html(
                '<a href="{}">Preview draft</a>',
                reverse("admin:" + obj._meta.model_name + "_preview", args=[obj.pk]),
            )
        return "Save to preview"

    def public_state(self, obj):
        release = getattr(obj, "release", None)
        return (
            (release.availability if hasattr(release, "availability") else release.status)
            if release
            else "Unpublished"
        )

    def inspect(self, request, pk):
        from django.core.exceptions import PermissionDenied

        from jobs.views import detail

        from .views import article

        obj = get_object_or_404(self.get_queryset(request), pk=pk)
        if not self.has_view_permission(request, obj):
            raise PermissionDenied
        can_publish = self.has_publish_permission(request) and self.has_change_permission(
            request, obj
        )
        if request.method == "POST":
            if not can_publish:
                raise PermissionDenied
            try:
                transition(obj, request.user, "direct", revision=request.POST.get("revision"))
            except ValidationError as exc:
                self.message_user(request, " ".join(exc.messages), messages.ERROR)
                return redirect(request.path)
            self.message_user(request, f"{obj.title} is live.")
            return redirect(obj.get_absolute_url())
        info = self.model._meta
        preview_tools = {
            "edit_url": reverse(f"admin:{info.app_label}_{info.model_name}_change", args=[pk]),
            "list_url": reverse(f"admin:{info.app_label}_{info.model_name}_changelist"),
            "can_publish": can_publish and obj.status in ("draft", "review"),
            "revision": obj.updated.isoformat(),
            "label": info.model_name.title(),
        }
        return (article if self.model == Article else detail)(
            request, obj.slug, preview=obj, preview_tools=preview_tools
        )

    def has_publish_permission(self, request):
        return request.user.has_perm(self.model._meta.app_label + ".publish")

    def run_action(self, request, qs, name):
        for item in qs:
            try:
                transition(item, request.user, name)
            except ValidationError as e:
                self.message_user(request, f"{item}: " + ", ".join(e.messages), messages.ERROR)
            else:
                self.message_user(request, f"{item} · {name} successful")

    @admin.action(description="Pause public copies", permissions=["publish"])
    def pause(self, r, q):
        self.run_action(r, q, "paused")

    @admin.action(description="Close or archive public copies", permissions=["publish"])
    def close(self, r, q):
        self.run_action(r, q, "closed")


@admin.register(Article)
class Articles(Editorial):
    fieldsets = (
        (
            "Article details",
            {"fields": ("title", "author", "summary", "body", "sources", "allow_ad")},
        ),
        (
            "Additional details",
            {"classes": ("collapse",), "fields": ("slug", "kind", "owner_review")},
        ),
    )

    def save_model(self, request, obj, form, change):
        if not self.has_publish_permission(request):
            obj.owner_review = obj.allow_ad = False
        super().save_model(request, obj, form, change)

    list_display = Editorial.list_display + ("owner_review",)

    def get_readonly_fields(self, request, obj=None):
        return super().get_readonly_fields(request, obj) + (
            () if self.has_publish_permission(request) else ("owner_review", "allow_ad")
        )


@admin.register(Event)
class Events(admin.ModelAdmin):
    list_display = ("at", "subject", "action", "actor")
    search_fields = ("subject", "actor")
    list_filter = ("action",)

    def has_add_permission(self, *a, **k):
        return False

    has_delete_permission = has_change_permission = has_add_permission
