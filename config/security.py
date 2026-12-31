import time
from urllib.parse import urlsplit

from django.conf import settings
from django.db.models import F
from django.http import HttpResponse
from django.utils.crypto import salted_hmac

from support.models import Rate

from .ads import cookiebot, live


class Guard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST" and request.path.rstrip("/") in [
            "/contact",
            "/corrections",
            "/admin/login",
        ]:
            key = salted_hmac(
                "throttle",
                f"{request.path}:{request.META.get('REMOTE_ADDR')}:{int(time.time() / 600)}",
            ).hexdigest()
            Rate.objects.get_or_create(key=key)
            if not Rate.objects.filter(pk=key, hits__lt=15).update(hits=F("hits") + 1):
                return HttpResponse("Too many submissions. Try again in ten minutes.", status=429)
        response = self.get_response(request)
        staff = request.path.startswith("/admin/")
        if staff or settings.DEV:
            response["X-Robots-Tag"] = "noindex, nofollow"
        if not staff:
            response["Cache-Control"] = "private, no-store"
        extra = ""
        if live() and not staff:
            extra = (
                (
                    " https://*.cookiebot.com https://*.cookiebot.eu"
                    if cookiebot()
                    else " https://" + urlsplit(settings.CMP_SCRIPT).netloc
                )
                + " https://*.googlesyndication.com https://*.doubleclick.net https://*.google.com https://*.googleadservices.com"
            )
        response["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
            + extra
            + "; script-src 'self'"
            + extra
            + "; frame-src 'self'"
            + extra
            + "; connect-src 'self'"
            + extra
        )
        return response
