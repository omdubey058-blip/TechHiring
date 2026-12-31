from django.db import models as m


class Message(m.Model):
    created = m.DateTimeField(auto_now_add=True)
    reason = m.CharField(
        max_length=40,
        choices=[
            (x, x)
            for x in (
                "General enquiry",
                "Closed role",
                "Incorrect criteria",
                "Broken link",
                "Suspected scam",
                "Correction",
                "Privacy request",
            )
        ],
    )
    job = m.CharField(max_length=155, blank=True, help_text="Job title or slug, if relevant")
    message = m.TextField(max_length=2000)
    email = m.EmailField(blank=True, help_text="Optional, only if you need a reply")
    resolved = m.BooleanField(default=False)
    resolution = m.TextField(blank=True)


class Rate(m.Model):
    key = m.CharField(max_length=64, primary_key=True)
    hits = m.IntegerField(default=0)
    updated = m.DateTimeField(auto_now=True)
