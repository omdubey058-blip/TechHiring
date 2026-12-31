import json

from django.conf import settings
from django.contrib.postgres.search import SearchQuery
from django.core.paginator import Paginator
from django.db.models import Exists, F, OuterRef, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from config.ads import placement
from publishing.models import Article

from .alerts import share
from .forms import Search
from .models import Job, Rule, vector


def canonical(path):
    return settings.SITE_URL + path


def structured(obj):
    return (
        json.dumps(obj, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def listings(request):
    home = request.path == "/"
    interns = request.path == "/internships"
    params = request.GET.copy()
    if home and params:
        return redirect("/jobs?" + params.urlencode())
    if interns:
        params.setlist("kind", ["Internship"])
    elif params.getlist("kind") == ["Internship"]:
        params.pop("kind")
        return redirect("/internships" + ("?" + params.urlencode() if params else ""))
    form = Search(params)
    jobs = Job.objects.active()
    if not form.is_valid():
        jobs = jobs.none()
    d = form.cleaned_data
    if q := d.get("q"):
        jobs = jobs.annotate(doc=vector).filter(
            Q(doc=SearchQuery(q, config="simple"))
            | Q(title__icontains=q)
            | Q(company__icontains=q)
            | Q(skills__icontains=q)
        )
    for key in ("kind", "mode"):
        if d.get(key):
            jobs = jobs.filter(**{key + "__in": d[key]})
    if d.get("location"):
        jobs = jobs.filter(cities__contains=[d["location"]])
    if d.get("experience"):
        n = int(d["experience"])
        jobs = jobs.filter(Q(max_years=None) | Q(max_years__gte=n), min_years__lte=n)
    strict = loose = Q()
    for k in ("branches", "degrees", "batches"):
        if d.get(k):
            match = Q(**{k + "__overlap": [*d[k], "*"]})
            strict &= match
            loose &= match | Q(**{k: []})
    rules = Rule.objects.filter(job=OuterRef("pk"))
    if strict:
        jobs = jobs.annotate(certain=Exists(rules.filter(strict))).filter(
            Exists(rules.filter(loose)) if d.get("unknown") else Q(certain=True)
        )
    if d.get("sort") == "closing":
        jobs = jobs.order_by(F("deadline").asc(nulls_last=True), "-published", "-id")
    page = Paginator(jobs, 6 if home else 10).get_page(params.get("page"))
    base = "/internships" if interns else "/jobs"
    chips = []
    for k, vs in list(params.lists()):
        if k not in form.fields or (interns and k == "kind"):
            params.pop(k)
            continue
        if k == "sort":
            continue
        for v in vs:
            if not v:
                continue
            out = params.copy()
            out.setlist(k, [i for i in vs if i != v])
            name = (
                dict(form.fields[k].choices).get(v, v)
                if k == "experience"
                else "Unspecified"
                if k == "unknown"
                else v
            )
            chips.append((name, base + "?" + out.urlencode()))
    if d.get("sort"):
        params["sort"] = d["sort"]
    groups = [
        form[k]
        for k in ["kind", "batches", "branches", "degrees", "mode"]
        if k != "kind" or not interns
    ]
    title = "Internships" if interns else "Jobs"
    show_ad = not interns and not chips and not form.errors and bool(page)
    ad_preview = settings.DEV and settings.ADS_PREVIEW and show_ad
    live_list = show_ad and not settings.DEV and any(not item.demo for item in page)
    return render(
        request,
        "list.html",
        dict(
            home=home,
            ad_slot=placement("home" if home else "job") if live_list else "",
            feed_slot=placement("feed") if home and live_list and len(page) >= 4 else "",
            feed_layout_key=settings.ADSENSE_HOME_FEED_LAYOUT_KEY,
            ad_preview=ad_preview,
            interns=interns,
            base=base,
            nav="Home" if home else title,
            title="Engineering jobs and internships" if home else title,
            form=form,
            groups=groups,
            chips=chips,
            page=page,
            query=params.urlencode(),
            noindex=bool(chips or d.get("sort") or not page.paginator.count),
            canonical=canonical(
                request.path + ("?page=" + str(page.number) if page.number > 1 else "")
            ),
            guides=Article.objects.visible().filter(kind="guide")[:2],
            closing=Job.objects.active()
            .filter(
                deadline__gt=timezone.now(),
                deadline__lte=timezone.now() + timezone.timedelta(days=7),
            )
            .order_by("deadline")[:3],
        ),
    )


def job_schema(j):
    if (
        j.availability != "Open"
        or not j.authorised
        or not j.employer_date
        or j.demo
        or not j.region == "India"
        or not j.original_id
    ):
        return None
    data = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": j.title,
        "datePosted": j.employer_date.isoformat(),
        "description": "\n".join(
            [j.summary, j.tasks, j.skills, j.preferred, j.restrictions, j.experience]
            + [
                " / ".join(
                    ", ".join(v) if v else "Not specified"
                    for v in [r.degrees, r.branches, r.batches]
                )
                for r in j.rules.all()
            ]
        ),
        "hiringOrganization": {
            "@type": "Organization",
            "name": j.company,
            **({"sameAs": j.employer.website} if j.employer.website else {}),
        },
    }
    if j.mode == "Remote":
        data.update(
            jobLocationType="TELECOMMUTE",
            applicantLocationRequirements={"@type": "Country", "name": j.region},
        )
    else:
        data["jobLocation"] = [
            {
                "@type": "Place",
                "address": {"@type": "PostalAddress", "addressLocality": x, "addressCountry": "IN"},
            }
            for x in j.cities
        ]
    if j.deadline:
        data["validThrough"] = (
            timezone.localtime(j.deadline).isoformat()[:10]
            if j.date_only
            else j.deadline.isoformat()
        )
    return structured(data)


def detail(request, slug, preview=None, preview_tools=None):
    j = preview or get_object_or_404(Job.objects.released(), slug=slug)
    opened = j.availability == "Open" and not preview
    return render(
        request,
        "detail.html",
        dict(
            job=j,
            share=share(j) if opened and not j.demo else None,
            opened=opened,
            preview=bool(preview),
            preview_tools=preview_tools,
            ad_slot=placement("job") if opened and not j.demo else "",
            article_slot=placement("article") if opened and not j.demo else "",
            ad_preview=settings.DEV and settings.ADS_PREVIEW and opened,
            title=j.title + " at " + j.company,
            page_title=j.search_title,
            page_description=j.search_description,
            nav="Internships" if j.kind == "Internship" else "Jobs",
            noindex=not opened,
            canonical=canonical(j.get_absolute_url()),
            schema=job_schema(j) if opened else None,
            related=Job.objects.active().filter(kind=j.kind).exclude(slug=slug)[:3],
        ),
    )


def saved(request):
    if "ids" in request.GET:
        ids = list(
            dict.fromkeys(
                int(i)
                for i in request.GET["ids"].split(",")[:60]
                if i.isascii() and i.isdigit() and len(i) < 16
            )
        )
        jobs = {j.original_id: j for j in Job.objects.active().filter(original_id__in=ids)}
        return render(request, "parts/saved.html", dict(entries=[(i, jobs.get(i)) for i in ids]))
    return render(request, "saved.html", dict(title="Saved jobs", nav="Saved", noindex=True))


def mock(request, slug):
    if not settings.DEMO:
        raise Http404
    j = get_object_or_404(Job.objects.active(), slug=slug, demo=True)
    return render(request, "mock.html", dict(title="Application preview", job=j, noindex=True))


def sitemap(request):
    from django.utils.html import escape

    items = [
        (url, None) for url in ["/", "/jobs", "/internships", "/guides", "/contact", "/corrections"]
    ]
    for qs in [Job.objects.active(), Article.objects.visible()]:
        items.extend((x.get_absolute_url(), x.updated) for x in qs)
    urls = "".join(
        "<url><loc>"
        + escape(canonical(url))
        + "</loc>"
        + ("<lastmod>" + date.isoformat() + "</lastmod>" if date else "")
        + "</url>"
        for url, date in items
    )
    return HttpResponse(
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + "</urlset>",
        content_type="application/xml",
    )
