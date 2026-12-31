from django.conf import settings
from django.contrib.admin import AdminSite
from django_otp.admin import OTPAdminSite


class StaffSite(AdminSite if settings.DEV else OTPAdminSite):
    site_header = settings.SITE_NAME + " publishing"
    site_title = settings.SITE_NAME
    index_title = "Editorial dashboard"

    enable_nav_sidebar = False

    def index(self, request, extra_context=None):
        from jobs.review import queues

        if request.user.has_perm("jobs.publish"):
            sets = queues()
            extra_context = {
                **(extra_context or {}),
                "due_count": sets["review"].count(),
                "closing_count": sets["closing"].count(),
            }
        return super().index(request, extra_context)

    def get_urls(self):
        from django.urls import path

        return [
            path("invite-editor/", self.admin_view(self.invite), name="invite_editor")
        ] + super().get_urls()

    def invite(self, request):
        from django.contrib import messages
        from django.contrib.auth.forms import UserCreationForm
        from django.contrib.auth.models import Group
        from django.core.exceptions import PermissionDenied
        from django.db import transaction
        from django.shortcuts import redirect, render

        from publishing.models import Event

        if not request.user.has_perm("jobs.publish"):
            raise PermissionDenied
        form = UserCreationForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            with transaction.atomic():
                editor = form.save(commit=False)
                editor.is_staff = True
                editor.save()
                editor.groups.add(Group.objects.get(name="Editor"))
                Event.objects.create(
                    actor=request.user.username,
                    subject=editor.username,
                    action="editor provisioned",
                )
            messages.success(request, "Editor account created. No email has been sent.")
            return redirect("admin:index")
        return render(
            request,
            "admin/invite.html",
            {**self.each_context(request), "form": form, "title": "Invite an editor"},
        )
