import json
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from config import ads
from jobs.models import Job, Rule
from jobs.views import job_schema
from publishing.models import Article, Event
from publishing.services import transition
from support.models import Message


@override_settings(DEMO=True, DEV=True)
class BoardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo")
        call_command("staff_setup")
        for role in ["Editor", "Publisher"]:
            u = User.objects.create(username=role, is_staff=True)
            u.groups.add(Group.objects.get(name=role))
        cls.publisher = User.objects.get(username="Publisher")
        cls.editor = User.objects.get(username="Editor")
        cls.j = Job.objects.active().first()
        cls.d = cls.j.original
        cls.url = cls.j.get_absolute_url()

    def test_browse(self):
        for path in [
            "/",
            "/jobs",
            "/jobs?page=2",
            "/internships",
            "/saved",
            "/contact",
            "/corrections",
            "/guides",
            "/privacy",
            "/terms",
            "/about",
            "/disclaimer",
            "/editorial-policy",
            "/guides/backlog-rules",
            "/robots.txt",
            "/sitemap.xml",
            self.url,
        ]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertNotContains(response, "adsbygoogle.js")
            self.assertNotContains(response, "JobPosting")
        self.assertContains(self.client.get("/jobs?q=Software+Engineer"), "Software Engineer")
        self.assertEqual(self.client.get("/jobs?kind=Internship").url, "/internships")
        self.assertEqual(
            self.client.get("/jobs?sort=closing").context["page"][0].title,
            "Graduate Engineer Trainee",
        )
        self.assertContains(self.client.get("/jobs?branches=unknown"), "No matching")

    def test_eligibility(self):
        url = "/internships?location=Pune&branches=ECE&batches=2027"
        self.assertEqual(self.client.get(url).context["page"].paginator.count, 2)
        self.assertContains(self.client.get(url + "&unknown=on"), "Check eligibility", count=1)
        Rule.objects.create(job=self.j, branches=["Civil"], degrees=["ME"], batches=["2028"])
        self.assertNotContains(
            self.client.get("/jobs?degrees=ME&branches=CSE&unknown=on"), self.j.title + "</a>"
        )

    def test_permissions(self):
        draft = self.d
        draft.title = "Private test revision"
        draft.status = "draft"
        draft.save()
        self.assertNotContains(self.client.get(self.url), draft.title)
        self.assertNotContains(self.client.get("/saved?ids=" + str(draft.id)), draft.title)
        self.assertEqual(self.client.get("/admin/jobs/job/").status_code, 302)
        transition(draft, self.editor, "submit")
        with self.assertRaises(PermissionDenied):
            transition(draft, self.editor, "publish")
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get("/admin/auth/user/").status_code, 403)
        self.assertEqual(self.client.get("/admin/support/message/").status_code, 403)
        self.assertContains(self.client.get("/admin/jobs/job/%s/preview/" % draft.pk), draft.title)
        transition(draft, self.publisher, "publish")
        self.assertContains(self.client.get(self.url), draft.title)
        transition(draft, self.publisher, "closed")
        self.assertNotContains(self.client.get(self.url), "Try demo")
        transition(draft, self.editor, "submit")
        with self.assertRaises(ValidationError):
            transition(draft, self.publisher, "publish")

    def test_dashboard(self):
        self.client.force_login(self.publisher)
        for p in [
            "/admin/",
            "/admin/jobs/job/",
            "/admin/jobs/job/add/",
            "/admin/jobs/job/%d/change/" % self.d.id,
            "/admin/publishing/article/",
            "/admin/support/message/",
        ]:
            self.assertEqual(self.client.get(p).status_code, 200, p)

    def test_expired_without_cron(self):
        self.j.deadline = timezone.now() - timedelta(seconds=1)
        self.j.save()
        for p in ["/jobs", "/sitemap.xml", "/saved?ids=" + str(self.d.id)]:
            self.assertNotContains(self.client.get(p), self.url)
        r = self.client.get(self.url)
        self.assertNotContains(r, "Try demo")
        self.assertContains(r, "Closed")
        self.assertNotContains(r, "JobPosting")
        self.assertEqual(self.client.get("/demo/apply/" + self.j.slug).status_code, 404)
        call_command("maintain_jobs")
        call_command("maintain_jobs")
        self.j.refresh_from_db()
        self.assertEqual(self.j.status, "closed")
        self.d.verified = timezone.now()
        self.d.save()
        transition(self.d, self.publisher, "submit")
        transition(self.d, self.publisher, "publish")
        self.assertContains(self.client.get(self.url), "Try demo")

    def test_overdue(self):
        self.j.deadline = None
        self.j.next_check = timezone.now() - timedelta(minutes=1)
        self.j.save()
        self.assertContains(self.client.get(self.url), "Under review")
        self.assertFalse(Job.objects.active().filter(id=self.j.id).exists())

    def test_submission(self):
        self.assertEqual(
            self.client.post(
                "/corrections",
                {"reason": "Broken link", "message": "Sample issue", "job": self.j.slug},
            ).status_code,
            302,
        )
        self.assertEqual(Message.objects.get().job, self.j.slug)
        self.assertNotContains(self.client.get("/corrections"), "Sample issue")

    def test_destinations(self):
        e = self.j.employer
        e.destinations = "https://ats.example.com/team"
        for url in [
            "http://ats.example.com/team",
            "https://ats.example.com/team2",
            "https://ats.example.com.other.org/team",
            "https://name@ats.example.com/team",
            "https://ats.example.com/team/%2e%2e/other",
        ]:
            self.assertFalse(e.accepts(url))
        self.assertTrue(e.accepts("https://ats.example.com/team/apply?q=1"))

    def test_schema(self):
        j = self.j
        j.demo = False
        self.assertIsNone(job_schema(j))
        j.authorised = True
        self.assertIsNone(job_schema(j))
        j.employer_date = timezone.localdate()
        j.cities = ["Pune", "Delhi"]
        self.assertEqual(len(json.loads(job_schema(j))["jobLocation"]), 2)
        j.mode = "Remote"
        j.deadline = None
        obj = json.loads(job_schema(j))
        self.assertNotIn("validThrough", obj)
        self.assertEqual(obj["jobLocationType"], "TELECOMMUTE")
        j.status = "closed"
        self.assertIsNone(job_schema(j))

    @override_settings(
        DEV=False,
        ADS_MODE="verify",
        ADSENSE_CLIENT_ID="ca-pub-1111111111111111",
        ADS_TXT_RECORD="google.com, pub-1111111111111111, DIRECT, f08c47fec0942fa0",
    )
    def test_ads(self):
        r = self.client.get("/")
        self.assertContains(r, "google-adsense-account")
        self.assertNotContains(r, "adsbygoogle")
        self.assertContains(self.client.get("/ads.txt"), "pub-111")
        a = Article.objects.filter(status="live", kind="guide").first()
        with self.settings(
            ADS_MODE="live",
            ADS_KILL=False,
            ADS_APPROVED=True,
            ADSENSE_GUIDE_SLOT="1234567890",
            CMP_SCRIPT="https://consent.example.com/adapter.js",
        ):
            self.assertFalse(ads.eligible(a))
            a.body = ("Paragraph " * 70) + "<!--ad-->" + ("Tests " * 100)
            a.allow_ad = True
            a.save()
            self.assertContains(self.client.get(a.get_absolute_url()), 'class="adbox"', count=1)
            self.assertNotContains(self.client.get(self.url), 'class="adbox"')
            with self.settings(ADS_KILL=True):
                self.assertFalse(ads.eligible(a))
            with self.settings(ADSENSE_CLIENT_ID=""):
                self.assertFalse(ads.eligible(a))

    def test_invite_restricted(self):
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get("/admin/invite-editor/").status_code, 403)
        self.client.force_login(self.publisher)
        data = dict(
            username="writer",
            password1="Only-test-invite-782",
            password2="Only-test-invite-782",
            is_superuser=True,
        )
        self.assertEqual(self.client.post("/admin/invite-editor/", data).status_code, 302)
        writer = User.objects.get(username="writer")
        self.assertTrue(writer.has_perm("jobs.add_rule"))
        self.assertFalse(writer.has_perm("jobs.publish"))
        self.assertFalse(writer.is_superuser)

    def test_job_creation(self):
        from django.forms.models import model_to_dict

        self.client.force_login(self.editor)
        data = model_to_dict(self.d, exclude=["id", "authorised", "original"])
        data.update(
            company_name=self.d.company,
            title="Designer",
            slug="new-designer",
            cities="Pune",
            verified_0="2026-01-01",
            verified_1="10:00:00",
            next_check_0="2026-01-02",
            next_check_1="10:00:00",
        )
        data.update(
            {
                "rules-TOTAL_FORMS": 1,
                "rules-INITIAL_FORMS": 0,
                "rules-0-degrees": "BE,BTech",
                "rules-0-batches": "2026",
                "rules-0-branches": "IT,CSE",
            }
        )
        for key in ("verified", "next_check", "deadline"):
            data.pop(key, None)
        r = self.client.post(
            "/admin/jobs/job/add/",
            {k: v for k, v in data.items() if v is not None and v is not False},
        )
        self.assertEqual(
            r.status_code, 302, r.context["adminform"].form.errors if r.status_code == 200 else ""
        )
        job = Job.objects.get(slug="new-designer")
        self.assertEqual(job.rules.first().branches, ["IT", "CSE"])
        self.assertEqual(self.client.get(job.get_absolute_url()).status_code, 404)

    def test_site_identity(self):
        for path in ["/", "/guides", "/about", "/privacy", self.url]:
            response = self.client.get(path)
            self.assertContains(response, '<meta property="og:site_name" content="TechHiring.in">')
            self.assertContains(
                response, f'<link rel="canonical" href="https://techhiring.in{path}">'
            )
        self.assertContains(
            self.client.get("/sitemap.xml"), "<loc>https://techhiring.in/jobs</loc>"
        )
        self.assertContains(self.client.get("/admin/login/"), "TechHiring.in publishing")

    def create_job_preview(self, **extra):
        self.client.force_login(self.publisher)
        data = {
            "company_name": "Orchid Systems",
            "kind": "Full-time",
            "mode": "Hybrid",
            "cities": "Pune",
            "region": "India",
            "title": "Platform engineer",
            "summary": "Build internal services.",
            "author": "Writer",
            "rights": "Original reporting",
            "apply": "https://careers.example.com/job/123",
            "tasks": "Develop APIs",
            "skills": "Python",
            "steps": "Submit a CV",
            "rules-TOTAL_FORMS": "1",
            "rules-INITIAL_FORMS": "0",
        }
        data.update(extra)
        response = self.client.post("/admin/jobs/job/add/", data)
        self.assertEqual(
            response.status_code,
            302,
            response.context["adminform"].form.errors if response.status_code == 200 else "",
        )
        job = Job.objects.get(company="Orchid Systems", original=None)
        return job, response.url

    def test_custom_job_seo(self):
        job, preview = self.create_job_preview(
            slug="platform-engineer-pune",
            seo_title="Platform Engineer in Pune | Orchid Systems",
            meta_description='Build APIs in Pune. Learn about the "Hybrid" role & requirements.',
            focus_keyword="private focus notes",
            additional_keywords="editorial phrase only",
            authorised="on",
            employer_date=timezone.localdate().isoformat(),
        )
        r = self.client.get(preview)
        self.assertContains(r, 'class="search-proof"')
        self.assertContains(r, job.seo_title)
        self.assertContains(r, 'name="robots" content="noindex"')
        self.assertEqual(self.client.get(job.get_absolute_url()).status_code, 404)
        transition(job, self.publisher, "direct", revision=job.updated.isoformat())
        with self.settings(DEV=False):
            r = self.client.get(job.get_absolute_url())
            self.assertNotContains(r, 'name="robots" content="noindex"')
        self.assertContains(r, "<title>" + job.seo_title + "</title>")
        self.assertContains(r, '<meta property="og:title" content="' + job.seo_title + '">')
        self.assertContains(
            r,
            "Build APIs in Pune. Learn about the &quot;Hybrid&quot; role &amp; requirements.",
            count=2,
        )
        self.assertContains(r, "<h1>Platform engineer</h1>")
        self.assertEqual(json.loads(r.context["schema"])["title"], job.title)
        self.assertNotContains(r, 'class="search-proof"')
        self.assertNotContains(r, job.focus_keyword)
        self.assertNotContains(r, job.additional_keywords)
        self.assertNotContains(r, 'name="keywords"')
        self.assertFalse(job.release.focus_keyword)
        self.assertFalse(job.release.additional_keywords)
        self.assertContains(
            r, 'rel="canonical" href="https://techhiring.in/jobs/platform-engineer-pune"'
        )
        self.assertContains(self.client.get("/sitemap.xml"), "/jobs/platform-engineer-pune")
        edit = self.client.get(f"/admin/jobs/job/{job.pk}/change/")
        self.assertNotContains(edit, 'id="id_slug"')
        self.assertContains(edit, job.focus_keyword)
        self.assertContains(edit, job.additional_keywords)
        job.refresh_from_db()
        job.seo_title = "Updated listing"
        job.status = "draft"
        job.updated = timezone.now()
        job.save()
        self.assertNotContains(self.client.get(job.get_absolute_url()), job.seo_title)
        self.assertContains(self.client.get(preview), job.seo_title)
        transition(job, self.publisher, "direct", revision=job.updated.isoformat())
        self.assertContains(
            self.client.get(job.get_absolute_url()), "<title>Updated listing</title>"
        )
        transition(job, self.publisher, "closed")
        with self.settings(DEV=False):
            closed = self.client.get(job.get_absolute_url())
            self.assertContains(closed, 'name="robots" content="noindex"')
            self.assertNotContains(closed, "application/ld+json")
            self.assertNotContains(self.client.get("/sitemap.xml"), job.get_absolute_url())

    def test_seo_fallback_and_escaping(self):
        job, preview = self.create_job_preview(summary="Short summary. " * 20)
        r = self.client.get(preview)
        self.assertContains(r, "<title>Platform engineer at Orchid Systems | TechHiring.in</title>")
        self.assertEqual(len(r.context["page_description"]), 160)
        self.assertTrue(r.context["page_description"].endswith("…"))
        job.seo_title = "Research & Development <Team>"
        job.meta_description = 'A "quoted" summary. ' * 12
        job.save()
        r = self.client.get(preview)
        self.assertContains(r, "<title>Research &amp; Development &lt;Team&gt;</title>")
        self.assertEqual(r.context["page_description"], job.meta_description.strip())

    def enable_job_removal(self):
        from django.contrib.auth.models import Permission

        self.publisher.user_permissions.add(
            Permission.objects.get(content_type__app_label="jobs", codename="delete_job")
        )
        self.client.force_login(self.publisher)

    def test_delete_single_review_and_confirm(self):
        self.enable_job_removal()
        path = f"/admin/jobs/job/{self.d.pk}/delete/"
        confirm = "/admin/jobs/job/confirm-removal/"
        self.assertContains(self.client.get(f"/admin/jobs/job/{self.d.pk}/change/"), "Delete job")
        check = self.client.get(path)
        self.assertContains(check, self.d.title)
        self.assertContains(check, self.d.company)
        self.assertContains(check, "Delete 1 job permanently")
        ticket = check.context["ticket"]
        self.assertEqual(self.client.post(path, {"post": "yes"}).status_code, 405)
        self.assertEqual(self.client.get(confirm).status_code, 405)
        self.assertEqual(self.client.get(f"/admin/jobs/job/{self.j.pk}/delete/").status_code, 404)
        self.client.post(confirm, {"ticket": ticket})
        self.client.post(confirm, {"ticket": "x" + ticket, "confirm": "delete"})
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertTrue(Job.objects.filter(pk=self.d.pk).exists())
        company = self.d.employer
        pages = Article.objects.count()
        history = Event.objects.count()
        self.assertRedirects(
            self.client.post(confirm, {"ticket": ticket, "confirm": "delete"}), "/admin/jobs/job/"
        )
        self.assertFalse(Job.objects.filter(pk__in=[self.d.pk, self.j.pk]).exists())
        self.assertFalse(Rule.objects.filter(job_id__in=[self.d.pk, self.j.pk]).exists())
        company.refresh_from_db()
        self.assertEqual(Article.objects.count(), pages)
        self.assertEqual(Event.objects.count(), history + 1)
        self.assertTrue(Event.objects.filter(action="deleted", snapshot__job_id=self.d.pk).exists())
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertNotContains(self.client.get("/sitemap.xml"), self.url)
        self.assertNotContains(self.client.get("/"), self.url)
        self.assertContains(self.client.get("/saved?ids=" + str(self.d.pk)), "Opening unavailable")
        self.assertContains(
            self.client.post(confirm, {"ticket": ticket, "confirm": "delete"}, follow=True),
            "No jobs were deleted",
        )

    def test_delete_bulk_and_stale(self):
        draft, _ = self.create_job_preview()
        self.enable_job_removal()
        ids = [draft.pk, self.d.pk]
        unselected = Job.objects.active().exclude(original=self.d).first()
        data = {"action": "delete_selected", "_selected_action": ids, "index": "0", "post": "yes"}
        review = self.client.post("/admin/jobs/job/", data)
        self.assertContains(review, "Delete 2 jobs permanently")
        self.assertContains(review, "Draft only")
        self.assertTrue(Job.objects.filter(pk=draft.pk).exists())
        confirm = "/admin/jobs/job/confirm-removal/"
        Job.objects.filter(pk=draft.pk).update(updated=timezone.now())
        self.assertContains(
            self.client.post(
                confirm, {"confirm": "delete", "ticket": review.context["ticket"]}, follow=True
            ),
            "No jobs were deleted",
        )
        self.assertEqual(Job.objects.filter(pk__in=ids).count(), 2)
        review = self.client.post("/admin/jobs/job/", data)
        self.assertContains(
            self.client.post(
                confirm,
                {
                    "confirm": "delete",
                    "ticket": review.context["ticket"],
                    "_selected_action": [unselected.original_id],
                },
                follow=True,
            ),
            "Deleted 2 jobs permanently.",
        )
        self.assertFalse(Job.objects.filter(pk__in=ids + [self.j.pk]).exists())
        self.assertTrue(Job.objects.active().filter(pk=unselected.pk).exists())

    def test_delete_permissions(self):
        path = f"/admin/jobs/job/{self.d.pk}/delete/"
        self.client.force_login(
            User.objects.create(username="Owner", is_staff=True, is_superuser=True)
        )
        ticket = self.client.get(path).context["ticket"]
        for user in [self.editor, self.publisher]:
            self.client.force_login(user)
            self.assertNotContains(
                self.client.get("/admin/jobs/job/"), "Delete selected jobs permanently"
            )
            self.assertNotContains(
                self.client.get(f"/admin/jobs/job/{self.d.pk}/change/"), "Delete job"
            )
            self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(
                self.client.post(
                    "/admin/jobs/job/confirm-removal/", {"ticket": ticket, "confirm": "delete"}
                ).status_code,
                403,
            )
        self.enable_job_removal()
        self.assertEqual(
            self.client.post(
                "/admin/jobs/job/confirm-removal/", {"ticket": ticket, "confirm": "delete"}
            ).status_code,
            403,
        )
        self.assertTrue(Job.objects.filter(pk=self.d.pk).exists())

    def test_direct_job(self):
        job, url = self.create_job_preview()
        self.assertFalse(job.employer.website)
        self.assertEqual(job.slug, "orchid-systems-platform-engineer")
        self.assertEqual(self.client.get(job.get_absolute_url()).status_code, 404)
        screen = self.client.get(url)
        self.assertContains(screen, "Publish Directly")
        self.assertContains(screen, job.apply)
        self.assertNotContains(screen, "Preparation tip")
        self.assertNotContains(screen, "Official source")
        data = {"revision": screen.context["preview_tools"]["revision"]}
        self.assertRedirects(self.client.post(url, data), job.get_absolute_url())
        self.assertContains(self.client.get("/"), job.title)
        self.assertTrue(Job.objects.active().filter(original=job).exists())
        self.assertRedirects(self.client.post(url, data), url)
        self.assertEqual(Job.objects.filter(original=job).count(), 1)

    def test_stale_and_editor_preview(self):
        job, url = self.create_job_preview()
        data = {"revision": job.updated.isoformat()}
        self.client.force_login(self.editor)
        self.assertNotContains(self.client.get(url), "Publish Directly")
        self.assertEqual(self.client.post(url, data).status_code, 403)
        self.client.force_login(self.publisher)
        Job.objects.filter(pk=job.pk).update(title="New title", updated=timezone.now())
        self.assertContains(self.client.post(url, data, follow=True), "preview has changed")
        self.assertFalse(Job.objects.filter(original=job).exists())

    def test_article_direct(self):
        self.client.force_login(self.publisher)
        response = self.client.post(
            "/admin/publishing/article/add/",
            {
                "title": "Preparing for interviews",
                "summary": "Interview basics",
                "body": "## Getting ready",
                "author": "Writer",
                "kind": "guide",
            },
        )
        self.assertEqual(response.status_code, 302)
        preview = self.client.get(response.url)
        self.assertContains(preview, "Publish Directly")
        article = Article.objects.get(slug="preparing-for-interviews")
        self.assertEqual(self.client.get(article.get_absolute_url()).status_code, 404)
        self.assertRedirects(
            self.client.post(response.url, {"revision": article.updated.isoformat()}),
            article.get_absolute_url(),
        )

    @override_settings(
        DEV=False,
        ADS_MODE="live",
        ADS_KILL=False,
        ADS_APPROVED=True,
        ADSENSE_CLIENT_ID="ca-pub-1111111111111111",
        ADSENSE_HOME_SLOT="1111111111",
        ADSENSE_JOB_SLOT="2222222222",
        ADSENSE_GUIDE_SLOT="",
        CMP_SCRIPT="https://consent.example.org/a.js",
    )
    def test_home_job_ads(self):
        draft, preview = self.create_job_preview()
        self.assertNotContains(self.client.get("/"), 'class="adbox"')
        self.assertNotContains(self.client.get(preview), "ads.js")
        transition(draft, self.publisher, "direct", revision=draft.updated.isoformat())
        self.assertContains(self.client.get("/"), 'data-slot="1111111111"', count=1)
        for path in ["/jobs", draft.get_absolute_url()]:
            self.assertContains(self.client.get(path), 'data-slot="2222222222"', count=1)
        with self.settings(
            ADSENSE_HOME_FEED_SLOT="3333333333",
            ADSENSE_HOME_FEED_LAYOUT_KEY="-ab+12",
            ADSENSE_JOB_ARTICLE_SLOT="4444444444",
        ):
            home = self.client.get("/")
            self.assertContains(home, 'class="adbox"', count=2)
            self.assertContains(home, 'data-slot="3333333333"', count=1)
            self.assertContains(home, 'data-layout-key="-ab+12"', count=1)
            detail = self.client.get(draft.get_absolute_url())
            self.assertContains(detail, 'class="adbox"', count=2)
            self.assertContains(detail, 'data-slot="4444444444"', count=1)
            with self.settings(ADSENSE_HOME_FEED_LAYOUT_KEY=""):
                self.assertNotContains(self.client.get("/"), 'data-position="feed"')
            with self.settings(ADSENSE_HOME_SLOT="", ADSENSE_JOB_SLOT=""):
                self.assertContains(self.client.get("/"), 'class="adbox"', count=1)
                self.assertContains(
                    self.client.get(draft.get_absolute_url()), 'class="adbox"', count=1
                )
            with self.settings(ADS_KILL=True):
                self.assertNotContains(self.client.get("/"), 'class="adbox"')
                self.assertNotContains(self.client.get(draft.get_absolute_url()), 'class="adbox"')
            with self.settings(DEMO=False):
                self.assertNotContains(self.client.get("/"), 'data-position="feed"')
        for path in [preview, self.url, "/jobs?q=missing", "/privacy", "/admin/"]:
            self.assertNotContains(self.client.get(path), 'class="adbox"')
        for disabled in [
            {"ADS_KILL": True},
            {"DEV": True},
            {"ADS_APPROVED": False},
            {"CMP_SCRIPT": ""},
            {"ADS_MODE": "verify"},
        ]:
            with self.settings(**disabled):
                for path in ["/", draft.get_absolute_url()]:
                    self.assertNotContains(self.client.get(path), 'class="adbox"')
        with self.settings(ADSENSE_JOB_SLOT=""):
            self.assertNotContains(self.client.get(draft.get_absolute_url()), 'class="adbox"')
            self.assertContains(self.client.get("/"), 'class="adbox"')
        transition(draft, self.publisher, "closed")
        self.assertNotContains(self.client.get(draft.get_absolute_url()), 'class="adbox"')

    def test_logo_workflow(self):
        from base64 import b64decode
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        raw = BytesIO()
        Image.new("RGB", (400, 200), "teal").save(raw, format="JPEG")
        file = SimpleUploadedFile("brand.jpg", raw.getvalue(), content_type="image/jpeg")
        job, url = self.create_job_preview(company_logo=file)
        self.assertFalse(job.employer.logo_png)
        self.assertTrue(job.pending_logo)
        self.assertContains(self.client.get(url), job.pending_logo)
        self.assertNotContains(self.client.get("/"), job.pending_logo)
        self.assertEqual(Image.open(BytesIO(b64decode(job.pending_logo))).size, (128, 64))
        self.assertRedirects(
            self.client.post(url, {"revision": job.updated.isoformat()}), job.get_absolute_url()
        )
        for path in ["/", "/jobs", job.get_absolute_url(), "/saved?ids=" + str(job.pk)]:
            self.assertContains(self.client.get(path), job.pending_logo)
        job.refresh_from_db()
        self.assertIsNone(job.pending_logo)
        self.assertTrue(job.company_logo)
        self.assertEqual(job.company_logo, job.release.company_logo)
        job.pending_logo = ""
        job.status = "draft"
        job.save()
        self.assertNotContains(self.client.get(url), 'class="company-logo"')
        self.assertContains(self.client.get(job.get_absolute_url()), 'class="company-logo"')
        transition(job, self.publisher, "direct", revision=job.updated.isoformat())
        self.assertNotContains(self.client.get(job.get_absolute_url()), 'class="company-logo"')

    def test_invalid_logos(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from jobs.logos import encode_logo

        for content in (b"bad data", b"X" * (2 * 1024 * 1024 + 1)):
            with self.assertRaises(ValidationError):
                encode_logo(SimpleUploadedFile("upload.png", content, content_type="image/png"))

    @override_settings(DEV=True, ADS_PREVIEW=True)
    def test_ad_positions(self):
        job, url = self.create_job_preview()
        transition(job, self.publisher, "direct", revision=job.updated.isoformat())
        import re

        home = self.client.get("/").content.decode()
        self.assertEqual(home.count('class="placement-preview"'), 2)
        cards = [m.start() for m in re.finditer('class="panel card"', home)]
        banner = home.index('data-position="banner"')
        feed = home.index('data-position="feed"')
        self.assertTrue(home.index('id="search"') < banner < cards[0] < cards[2] < feed < cards[3])
        self.assertNotIn('class="adbox"', home)
        listings = self.client.get("/jobs").content.decode()
        self.assertEqual(listings.count('class="placement-preview"'), 1)
        self.assertIn('data-position="listing"', listings)
        html = self.client.get(job.get_absolute_url()).content.decode()
        self.assertEqual(html.count('class="placement-preview"'), 2)
        sequence = [
            "<h1>" + job.title,
            'data-position="display"',
            "Job overview",
            "Job description",
            job.tasks,
            'data-position="article"',
            "Eligibility criteria",
            "Required skills",
            "Apply on employer site",
        ]
        offsets = [html.index(part, html.index('class="detail-layout"')) for part in sequence]
        self.assertEqual(offsets, sorted(offsets))
        self.assertNotContains(self.client.get(url), "placement-preview")
        with self.settings(DEMO=False):
            html = self.client.get("/").content.decode()
            self.assertEqual(html.count('class="placement-preview"'), 1)
            self.assertNotIn('data-position="feed"', html)
            self.assertLess(
                html.index('class="placement-preview"'), html.index('class="panel card"')
            )
        with self.settings(DEV=False):
            self.assertNotContains(self.client.get("/"), "placement-preview")


@override_settings(DEMO=False)
class EmptySite(TestCase):
    def test_footer(self):
        for slug in (
            "about",
            "privacy",
            "terms",
            "disclaimer",
            "editorial-policy",
            "contact",
            "corrections",
        ):
            page = self.client.get("/" + slug)
            self.assertEqual(page.status_code, 200)
            self.assertRedirects(self.client.get("/" + slug + "/"), "/" + slug)
            if slug in ("contact", "corrections"):
                self.assertContains(page, "Send message")
            else:
                self.assertContains(page, "Sample page")
                self.assertContains(page, 'name="robots" content="noindex"')
        self.assertFalse(Article.objects.exists())
        self.assertEqual(self.client.get("/unknown-page").status_code, 404)
        self.assertEqual(self.client.get("/guides/about").status_code, 404)
        self.assertEqual(self.client.get("/jobs/about").status_code, 404)

    def test_published_policy_wins(self):
        user = User.objects.create(username="owner", is_staff=True, is_superuser=True)
        page = Article.objects.create(
            kind="page",
            slug="about",
            title="Our team",
            author="Publisher",
            summary="The team",
            body="Private draft",
            owner_review=True,
        )
        self.assertNotContains(self.client.get("/about"), "Private draft")
        transition(page, user, "direct", revision=page.updated.isoformat())
        r = self.client.get("/about")
        self.assertContains(r, "Our team")
        self.assertNotContains(r, "Sample page")
