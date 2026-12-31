"""Limited HTTPS probes. Never follow redirects or change a vacancy's status."""

import http.client
import ipaddress
import socket
import ssl
from urllib.parse import urlsplit

from django.conf import settings
from django.db.models import F, Q
from django.utils import timezone

from .models import Job, address


def probe(url):
    try:
        host, _ = address(url)
        parts = urlsplit(url)
        target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        # Use only a checked public IPv4 address. Retain the original TLS identity.
        addresses = [
            ipaddress.IPv4Address(rec[4][0])
            for rec in socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
        ]
        if not addresses or any(
            not ip.is_global or ip.is_multicast or ip.is_reserved for ip in addresses
        ):
            return "Address skipped"
        ctx = ssl.create_default_context()
        conn = http.client.HTTPSConnection(host, timeout=5, context=ctx)
        try:
            with socket.create_connection((str(addresses[0]), 443), timeout=5) as sock:
                conn.sock = ctx.wrap_socket(sock, server_hostname=host)
                conn.request("HEAD", target, headers={"User-Agent": "TechHiring-LinkCheck/1.0"})
                status = conn.getresponse().status
        finally:
            conn.close()
        if status in (404, 410):
            return f"Potentially broken link (HTTP {status})"
        if status >= 400:
            return f"Check manually (HTTP {status})"
        return "Redirect · check destination" if status >= 300 else ""
    except (ValueError, OSError, http.client.HTTPException):
        return "Could not reach site"


def scan():
    if settings.DEV or not settings.CHECK_JOB_LINKS:
        return
    due = timezone.now() - timezone.timedelta(days=1)
    jobs = (
        Job.objects.active()
        .filter(Q(link_checked=None) | Q(link_checked__lt=due), demo=False)
        .order_by(F("link_checked").asc(nulls_first=True), "pk")
    )
    for job in jobs[:12]:
        warning = probe(job.apply)
        Job.objects.filter(pk=job.pk, updated=job.updated, status="live").update(
            link_checked=timezone.now(), link_warning=warning
        )
