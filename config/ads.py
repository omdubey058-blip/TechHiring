import re

from django.conf import settings as s


def valid_id():
    return s.ADSENSE_CLIENT_ID != "ca-pub-0000000000000000" and bool(
        re.fullmatch(r"ca-pub-[0-9]{16}", s.ADSENSE_CLIENT_ID)
    )


def seller():
    rows = s.ADS_TXT_RECORD.splitlines()
    expected = s.ADSENSE_CLIENT_ID.removeprefix("ca-")
    if valid_id() and any(
        [v.strip() for v in row.split(",")]
        == ["google.com", expected, "DIRECT", "f08c47fec0942fa0"]
        for row in rows
    ):
        return "\n".join(rows) + "\n"
    return ""


def slots():
    return {
        "guide": s.ADSENSE_GUIDE_SLOT,
        "home": s.ADSENSE_HOME_SLOT,
        "feed": s.ADSENSE_HOME_FEED_SLOT,
        "job": s.ADSENSE_JOB_SLOT,
        "article": s.ADSENSE_JOB_ARTICLE_SLOT,
    }


def valid_slot(value):
    return value != "0000000000" and bool(re.fullmatch(r"[0-9]{10}", value))


def usable(name, slot):
    if name == "feed" and not s.ADSENSE_HOME_FEED_LAYOUT_KEY:
        return False
    return valid_slot(slot)


def cookiebot():
    return (
        bool(re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", s.COOKIEBOT_ID))
        and s.COOKIEBOT_ID != "00000000-0000-0000-0000-000000000000"
    )


def live():
    return bool(
        not s.DEV
        and not s.ADS_KILL
        and s.ADS_MODE == "live"
        and s.ADS_APPROVED
        and valid_id()
        and any(usable(name, slot) for name, slot in slots().items())
        and (cookiebot() or re.fullmatch(r"https://[a-zA-Z0-9.-]+/[^\s]+", s.CMP_SCRIPT))
    )


def placement(name):
    slot = slots()[name]
    return slot if live() and usable(name, slot) else ""


def eligible(article):
    parts = article.body.split("<!--ad-->")
    return bool(
        placement("guide")
        and article.kind == "guide"
        and article.status == "live"
        and article.original_id
        and article.allow_ad
        and len(parts) == 2
        and all(len(p.strip()) >= 500 for p in parts)
    )


def context(request):
    ready = live() and not request.path.startswith("/admin/")
    return dict(
        brand=s.SITE_NAME,
        canonical=s.SITE_URL + request.path,
        owner=s.PUBLISHER,
        contact_email=s.SUPPORT_EMAIL,
        demo=s.DEMO,
        dev=s.DEV,
        ads_ready=ready,
        cmp=s.CMP_SCRIPT if ready else "",
        cookiebot_id=s.COOKIEBOT_ID if ready and cookiebot() else "",
        search_token=s.GOOGLE_SITE_VERIFICATION
        if not s.DEV
        and request.path == "/"
        and re.fullmatch(r"[A-Za-z0-9_-]{8,256}", s.GOOGLE_SITE_VERIFICATION)
        else "",
        client=s.ADSENSE_CLIENT_ID
        if not s.DEV and s.ADS_MODE in ("verify", "live") and valid_id()
        else "",
    )
