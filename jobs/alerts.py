"""Public invitation URLs, safe share text and opt-in delivery adapters."""

import http.client
import json
import re
from urllib.parse import urlencode, urlsplit

from django.conf import settings as s
from django.utils import timezone

from .models import Announcement, Job

# Accept pasted channel and profile URLs, dropping mobile share tracking parameters.
SOCIAL_URLS = (
    (
        "whatsapp",
        "WhatsApp",
        "WHATSAPP_CHANNEL_URL",
        r"https://(?:www\.)?whatsapp\.com/channel/[A-Za-z0-9_-]{5,120}",
    ),
    (
        "instagram",
        "Instagram",
        "INSTAGRAM_PROFILE_URL",
        r"https://(?:www\.)?instagram\.com/(?!\.)[A-Za-z0-9_.]{1,30}(?<!\.)",
    ),
    (
        "youtube",
        "YouTube",
        "YOUTUBE_CHANNEL_URL",
        r"https://(?:(?:www|m)\.)?youtube\.com/(?:@|channel/|c/|user/)[\w.-]{1,120}",
    ),
    ("telegram", "Telegram", "TELEGRAM_CHANNEL_URL", r"https://t\.me/[+A-Za-z0-9_-]{3,100}"),
)


def channels(request):
    links = []
    context = {"social_links": links}
    for key, label, setting, pattern in SOCIAL_URLS:
        raw = getattr(s, setting).strip()
        url = raw.split("?", 1)[0].split("#", 1)[0].rstrip("/")
        context[key] = ""
        if re.fullmatch(pattern, url) and not url.endswith(("/.", "/..")):
            context[key] = url
            links.append((key, label, url))
    if not links:
        context["social_preview"] = [(key, label) for key, label, _, _ in SOCIAL_URLS]
    return context


def announcement(job):
    title = f"{job.company} • {job.title}"
    text = f"{title}\n{job.kind} · {', '.join(job.cities)[:160]} · {job.mode}\nExperience: {job.experience}"
    if job.deadline:
        text += "\nApply by " + timezone.localtime(job.deadline).strftime("%d %b %Y")
    url = s.SITE_URL + job.get_absolute_url()
    return {"title": title, "text": text + "\n" + url, "url": url}


def share(job):
    data = announcement(job)
    return dict(
        message=data["text"],
        whatsapp="https://wa.me/?" + urlencode({"text": data["text"]}),
        telegram="https://t.me/share/url?" + urlencode({"text": data["title"], "url": data["url"]}),
    )


def enqueue(draft):
    for name, enabled in [("telegram", s.TELEGRAM_AUTO), ("whatsapp", s.WHATSAPP_AUTO)]:
        if enabled:
            Announcement.objects.get_or_create(draft=draft, channel=name)


def deliver(item, job):
    payload = announcement(job)
    headers = {"Content-Type": "application/json"}
    if item.channel == "telegram":
        if (
            not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", s.TELEGRAM_BOT_TOKEN)
            or not s.TELEGRAM_CHAT_ID
        ):
            raise ValueError("Configure Telegram on the web service")
        host = "api.telegram.org"
        path = f"/bot{s.TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {"chat_id": s.TELEGRAM_CHAT_ID, "text": payload["text"]}
    else:
        u = urlsplit(s.WHATSAPP_WEBHOOK_URL)
        if (
            u.scheme != "https"
            or not u.hostname
            or u.username
            or u.port not in (443, None)
            or not s.WHATSAPP_WEBHOOK_TOKEN
        ):
            raise ValueError("Configure the approved WhatsApp integration on the web service")
        host = u.hostname
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        headers["Authorization"] = "Bearer " + s.WHATSAPP_WEBHOOK_TOKEN
        headers["Idempotency-Key"] = f"job-{item.draft_id}"
    conn = http.client.HTTPSConnection(host, timeout=10)
    try:
        conn.request("POST", path, json.dumps(payload).encode(), headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise ValueError("Delivery rejected")
        if item.channel == "telegram" and json.loads(response.read(65536)).get("ok") is not True:
            raise ValueError("Delivery rejected")
    finally:
        conn.close()


def dispatch():
    if s.DEV:
        return 0
    now = timezone.now()
    pending = Announcement.objects.filter(state__in=["waiting", "sending"], next_try__lte=now)
    pending.filter(created__lt=now - timezone.timedelta(days=1)).update(state="skipped")
    failures = 0
    for item in list(pending.order_by("pk")[:25]):
        # Atomic lease keeps overlapping runs from claiming the same message.
        if not pending.filter(pk=item.pk, attempts=item.attempts).update(
            attempts=item.attempts + 1,
            state="sending",
            next_try=now + timezone.timedelta(minutes=10),
        ):
            continue
        job = Job.objects.active().filter(original_id=item.draft_id, demo=False).first()
        state = "skipped"
        if job:
            try:
                deliver(item, job)
                state = "sent"
            except (ValueError, OSError, http.client.HTTPException, AttributeError):
                failures += 1
                state = "failed" if item.attempts >= 3 else "waiting"
        Announcement.objects.filter(pk=item.pk).update(state=state)
    return failures
