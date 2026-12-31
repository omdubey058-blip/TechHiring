from django.contrib import admin

from .models import Message


@admin.register(Message)
class Inbox(admin.ModelAdmin):
    list_display = ("reason", "job", "created", "resolved")
    list_filter = ("resolved", "reason")
    readonly_fields = ("message", "email", "reason", "job", "created")

    def has_add_permission(self, request):
        return False
