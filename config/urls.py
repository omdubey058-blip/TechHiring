from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django.urls import path, re_path
from django.views.generic import RedirectView

from jobs import views
from publishing.views import article, guides
from support.views import contact

from .ads import seller


def health(request):
    # Frequent Render liveness probes should let Neon suspend between visits.
    return HttpResponse("OK", content_type="text/plain", headers={"X-Robots-Tag": "noindex"})


urlpatterns = [
    path("healthz", health),
    path("admin/", admin.site.urls),
    *[path(p, views.listings) for p in ("", "jobs", "internships")],
    path("jobs/<slug:slug>", views.detail),
    path("saved", views.saved),
    path("demo/apply/<slug:slug>", views.mock),
    path("guides", guides),
    path("guides/<slug:slug>", article),
    re_path(
        r"^(?P<page>about|privacy|terms|disclaimer|editorial-policy|contact|corrections)/$",
        RedirectView.as_view(url="/%(page)s", query_string=True),
    ),
    path("contact", contact),
    path("corrections", contact),
    path("sitemap.xml", views.sitemap),
    path(
        "robots.txt",
        lambda r: HttpResponse(
            "User-agent: *\nDisallow: /"
            if settings.DEV
            else "User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: "
            + settings.SITE_URL
            + "/sitemap.xml\n",
            content_type="text/plain",
        ),
    ),
    path(
        "ads.txt",
        lambda r: HttpResponse(
            seller(), status=200 if seller() else 404, content_type="text/plain"
        ),
    ),
    path("<slug:slug>", article, {"kind": "page"}),
]
