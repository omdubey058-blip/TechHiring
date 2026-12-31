from django import template
from django.templatetags.static import static
from django.utils import timezone
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name):
    return format_html(
        '<svg class="icon" aria-hidden="true"><use href="{}#{}"></use></svg>',
        static("img/icons.svg"),
        name,
    )


@register.filter
def age(stamp):
    if not stamp:
        return "Draft"
    s = (timezone.now() - stamp).total_seconds()
    if s < 60:
        return "Just now"
    for sec, unit in [(86400, "day"), (3600, "hour"), (60, "minute")]:
        n = int(s // sec)
        if n:
            return f"{n} {unit}" + ("s" if n > 1 else "") + " ago"


@register.filter
def criteria(arr):
    return "All" if arr == ["*"] else ", ".join(arr) if arr else "Not specified"
