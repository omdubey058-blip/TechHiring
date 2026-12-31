import markdown
import nh3
from django.shortcuts import get_object_or_404, render
from django.utils.safestring import mark_safe

from config.ads import eligible, placement
from jobs.views import canonical, structured

from .models import Article
from .starter_pages import pages


def clean(text):
    return mark_safe(
        nh3.clean(
            markdown.markdown(text),
            tags={
                "p",
                "strong",
                "em",
                "ol",
                "ul",
                "li",
                "h2",
                "h3",
                "blockquote",
                "a",
                "code",
                "pre",
            },
            url_schemes={"https", "mailto"},
        )
    )


def guides(request):
    items = Article.objects.visible().filter(kind="guide").order_by("-published")
    return render(
        request,
        "guides.html",
        dict(title="Career guides", guides=items, nav="Guides", noindex=not items.exists()),
    )


def article(request, slug, kind="guide", preview=None, preview_tools=None):
    starter = False
    if preview is None and kind == "page" and slug in pages:
        a = Article.objects.visible().filter(slug=slug, kind=kind).first()
        if a is None:
            title, summary, text = pages[slug]
            a = Article(slug=slug, kind=kind, title=title, summary=summary, body=text)
            starter = True
    else:
        a = preview or get_object_or_404(Article.objects.visible(), slug=slug, kind=kind)
    guide = a.kind == "guide"
    body = a.body.split("<!--ad-->") if not preview and eligible(a) else [a.body]
    url = canonical(a.get_absolute_url())
    schema = (
        structured(
            [
                {
                    "@context": "https://schema.org",
                    "@type": "Article",
                    "headline": a.title,
                    "author": {"@type": "Person", "name": a.author},
                    "datePublished": a.published.isoformat(),
                    "dateModified": a.updated.isoformat(),
                    "mainEntityOfPage": url,
                },
                {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": 1,
                            "name": "Career guides",
                            "item": canonical("/guides"),
                        },
                        {"@type": "ListItem", "position": 2, "name": a.title, "item": url},
                    ],
                },
            ]
        )
        if guide and not preview
        else None
    )
    return render(
        request,
        "article.html",
        dict(
            title=a.title,
            preview_tools=preview_tools,
            ad_slot=placement("guide") if len(body) == 2 else "",
            article=a,
            description=a.summary,
            guide=guide,
            nav="Guides" if guide else "",
            starter=starter,
            noindex=starter or bool(preview),
            canonical=url,
            schema=schema,
            body=clean(body[0]),
            after=clean(body[1]) if len(body) == 2 else None,
            sources=clean(a.sources),
            related=Article.objects.visible().filter(kind="guide").exclude(slug=slug)[:2],
        ),
    )
