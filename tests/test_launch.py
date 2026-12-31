from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from config.settings import postgres
from jobs.alerts import dispatch
from jobs.linkcheck import probe, scan
from jobs.models import Announcement, Employer, Job, Rule
from publishing.services import transition


@override_settings(
    DEV=False,
    DEMO=False,
    TELEGRAM_AUTO=False,
    WHATSAPP_AUTO=False,
    CHECK_JOB_LINKS=False,
)
class Launch(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser("owner", password=None)
        self.client.force_login(self.owner)
        company = Employer.objects.create(name="Test & Co", slug="test")
        self.draft = Job.objects.create(
            employer=company,
            slug="test",
            title="Developer",
            kind="Full-time",
            cities=["Pune"],
            mode="Hybrid",
            tasks="Develop",
            skills="Python",
            steps="Apply",
            apply="https://example.org/apply",
            rights="Original",
            summary="Testing",
            author="Test",
        )
        Rule.objects.create(job=self.draft)
        self.route = f"/admin/jobs/job/{self.draft.pk}/reverify/"

    def publish(self):
        transition(self.draft, self.owner, "direct", revision=self.draft.updated.isoformat())
        self.draft.refresh_from_db()
        return self.draft.release

    def test_neon(self):
        db = postgres(
            "postgresql://user:pass@ep-test-pooler.ap-southeast-1.aws.neon.tech/db?sslmode=require&channel_binding=require"
        )
        self.assertTrue(db["DISABLE_SERVER_SIDE_CURSORS"])
        self.assertEqual(db["OPTIONS"]["channel_binding"], "require")
        self.assertIsNone(db["OPTIONS"]["prepare_threshold"])
        with self.assertRaises(ImproperlyConfigured):
            postgres("postgresql://user:pass@ep-db.neon.tech/db?sslmode=disable")
        self.assertEqual(self.client.get("/healthz").status_code, 200)

    @override_settings(
        TELEGRAM_CHANNEL_URL="https://t.me/my_channel",
        WHATSAPP_CHANNEL_URL="https://whatsapp.com/channel/123456",
        GOOGLE_SITE_VERIFICATION="sampleToken1234",
        ADS_MODE="off",
    )
    def test_public(self):
        job = self.publish()
        home = self.client.get("/")
        self.assertContains(
            home, 'name="google-site-verification" content="sampleToken1234"', count=1
        )
        self.assertContains(home, "https://t.me/my_channel")
        self.assertContains(home, "https://whatsapp.com/channel/123456")
        self.assertNotContains(home, "Cookiebot")
        self.assertNotContains(home, "ads.js")
        detail = self.client.get(job.get_absolute_url())
        self.assertNotContains(detail, "google-site-verification")
        self.assertContains(detail, "https://wa.me/?text=")
        self.assertContains(detail, "https://t.me/share/url?")
        self.assertContains(self.client.get("/sitemap.xml"), job.get_absolute_url())
        self.assertContains(self.client.get("/robots.txt"), "/sitemap.xml")
        with self.settings(
            WHATSAPP_CHANNEL_URL="https://whatsapp.com.evil.com/channel/fake",
            TELEGRAM_CHANNEL_URL="javascript:alert(1)",
        ):
            self.assertNotContains(self.client.get("/"), "job-alerts")

    @override_settings(
        ADS_MODE="live",
        ADS_APPROVED=True,
        ADS_KILL=False,
        ADSENSE_CLIENT_ID="ca-pub-1234567890123456",
        ADSENSE_HOME_SLOT="1234567891",
        COOKIEBOT_ID="0a13c16a-1584-4bd4-8731-96e188282216",
        CMP_SCRIPT="",
    )
    def test_env_ads(self):
        self.publish()
        body = self.client.get("/")
        self.assertContains(body, 'data-framework="TCF"')
        self.assertContains(body, 'data-slot="1234567891"')
        self.assertIn("cookiebot.com", body["Content-Security-Policy"])
        with self.settings(COOKIEBOT_ID=""):
            self.assertNotContains(self.client.get("/"), "ads.js")
        with self.settings(ADS_MODE="verify"):
            home = self.client.get("/")
            self.assertNotContains(home, "ads.js")
            self.assertContains(home, "google-adsense-account")

    def test_renew_preserves_unpublished_edits(self):
        job = self.publish()
        job.next_check = timezone.now() - timedelta(hours=1)
        job.save()
        self.draft.title = "Unpublished"
        self.draft.status = "draft"
        self.draft.save()
        call_command("maintain_jobs")
        job.refresh_from_db()
        listing = self.client.get("/admin/jobs/job/review/")
        self.assertContains(listing, "Developer")
        data = {"checked": "yes", "release": job.pk, "version": job.updated.isoformat()}
        self.assertContains(listing, data["version"])
        self.assertEqual(self.client.get(self.route).status_code, 405)
        self.client.post(self.route, data)
        self.assertEqual(Job.objects.active().get().title, "Developer")
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.title, "Unpublished")
        self.assertEqual(self.draft.status, "draft")
        job.refresh_from_db()
        after = job.next_check
        self.client.post(self.route, data)
        job.refresh_from_db()
        self.assertEqual(job.next_check, after)

    def test_no_expired_or_editor_renewals(self):
        job = self.publish()
        job.deadline = timezone.now() - timedelta(days=1)
        job.save()
        data = {"checked": "yes", "release": job.pk, "version": job.updated.isoformat()}
        self.client.post(self.route, data)
        self.assertFalse(Job.objects.active().exists())
        self.client.force_login(User.objects.create(username="staff", is_staff=True))
        self.assertEqual(self.client.post(self.route, data).status_code, 403)
        self.assertEqual(self.client.get("/admin/jobs/job/review/").status_code, 403)

    @override_settings(
        TELEGRAM_AUTO=True,
        WHATSAPP_AUTO=True,
        TELEGRAM_CHAT_ID="@test",
        TELEGRAM_BOT_TOKEN="1234:abc",
        WHATSAPP_WEBHOOK_URL="https://example.org/hook",
        WHATSAPP_WEBHOOK_TOKEN="private",
    )
    @patch("jobs.alerts.http.client.HTTPSConnection")
    def test_send_once(self, https):
        conn = https.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"ok":true}'
        self.publish()
        self.assertEqual(Announcement.objects.count(), 2)
        self.assertEqual(dispatch(), 0)
        self.draft.status = "draft"
        self.draft.save()
        self.publish()
        dispatch()
        self.assertEqual(conn.request.call_count, 2)
        self.assertEqual(Announcement.objects.filter(state="sent").count(), 2)
        self.assertContains(
            self.client.get("/admin/jobs/job/review/?show=active"), "Share job alert"
        )
        self.assertNotContains(self.client.get("/"), "1234:abc")

    @override_settings(TELEGRAM_AUTO=True)
    @patch("jobs.alerts.deliver")
    def test_stop_when_closed(self, send):
        self.publish()
        transition(self.draft, self.owner, "closed")
        dispatch()
        send.assert_not_called()
        self.assertEqual(Announcement.objects.get().state, "skipped")

    @override_settings(CHECK_JOB_LINKS=True)
    def test_link_check(self):
        for url in ["https://127.0.0.1/", "https://169.254.169.254/path", "https://10.1.1.1/"]:
            self.assertEqual(probe(url), "Address skipped")
        self.publish()
        with patch("jobs.linkcheck.probe", return_value="HTTP 404") as check:
            scan()
            scan()
        check.assert_called_once()
        self.assertEqual(Job.objects.active().get().link_warning, "HTTP 404")
        self.assertContains(self.client.get("/admin/jobs/job/review/"), "HTTP 404")

    def test_manual_pause_blocks_renewal(self):
        job = self.publish()
        transition(self.draft, self.owner, "paused")
        job.refresh_from_db()
        Job.objects.filter(pk=self.draft.pk).update(status="draft")
        self.client.post(
            self.route, {"checked": "yes", "release": job.pk, "version": job.updated.isoformat()}
        )
        self.assertEqual(Job.objects.get(pk=job.pk).status, "paused")

    @override_settings(TELEGRAM_AUTO=True)
    @patch("jobs.alerts.deliver", side_effect=OSError("unavailable"))
    def test_delivery_retries_bounded(self, send):
        self.publish()
        for _ in range(4):
            Announcement.objects.update(next_try=timezone.now() - timedelta(minutes=1))
            dispatch()
        self.assertEqual(send.call_count, 4)
        self.assertEqual(Announcement.objects.get().state, "failed")
        self.assertEqual(dispatch(), 0)
        self.assertEqual(send.call_count, 4)

    @override_settings(
        TELEGRAM_CHANNEL_URL="https://t.me/tech_jobs",
        WHATSAPP_CHANNEL_URL="https://whatsapp.com/channel/ExampleCode?utm=source",
        INSTAGRAM_PROFILE_URL="https://www.instagram.com/my.profile/?igsh=123",
        YOUTUBE_CHANNEL_URL="https://www.youtube.com/@MyChannel?si=xyz",
    )
    def test_social_destinations(self):
        job = self.publish()
        for path in [
            "/",
            "/jobs",
            "/internships",
            job.get_absolute_url(),
            "/guides",
            "/privacy",
            "/saved",
            "/contact",
        ]:
            response = self.client.get(path)
            self.assertContains(response, 'id="social-dock"', count=1)
            self.assertContains(response, 'class="social-link"', count=4)
            self.assertContains(response, 'href="https://www.instagram.com/my.profile"')
            self.assertContains(response, 'href="https://www.youtube.com/@MyChannel"')
            self.assertNotContains(response, "igsh=")
        self.assertNotContains(self.client.get("/admin/"), 'id="social-dock"')
        self.assertNotContains(
            self.client.get(f"/admin/jobs/job/{self.draft.pk}/preview/"), 'id="social-dock"'
        )

    @override_settings(
        TELEGRAM_CHANNEL_URL="https://t.me.evil.invalid/wrong",
        WHATSAPP_CHANNEL_URL="",
        INSTAGRAM_PROFILE_URL="javascript:alert(1)",
        YOUTUBE_CHANNEL_URL="https://youtube.com/watch?v=123",
    )
    def test_no_false_destinations(self):
        home = self.client.get("/")
        self.assertContains(home, 'id="social-dock"', count=1)
        self.assertContains(home, "Channel links coming soon")
        self.assertNotContains(home, 'class="social-link"')
        self.assertNotContains(home, "t.me.evil.invalid")
        self.assertNotContains(home, "javascript:alert(1)")
        with self.settings(YOUTUBE_CHANNEL_URL="https://youtube.com/channel/UCtesting"):
            home = self.client.get("/")
            self.assertNotContains(home, "Channel links coming soon")
            self.assertContains(home, 'class="social-link"', count=1)
            self.assertContains(home, 'href="https://youtube.com/channel/UCtesting"')
            self.assertNotContains(home, 'class="social-logo social-whatsapp"')

    @override_settings(REMINDER_EMAIL="legacy@example.org", EMAIL_HOST="smtp.example.org")
    def test_maintenance_without_reminders(self):
        job = self.publish()
        job.deadline = timezone.now() - timedelta(minutes=1)
        job.save()
        call_command("run_schedule")
        job.refresh_from_db()
        self.assertEqual(job.status, "closed")
        self.assertEqual(mail.outbox, [])
        self.assertContains(self.client.get("/admin/"), "0 to check · 0 closing soon")
        self.assertNotContains(self.client.get("/sitemap.xml"), job.get_absolute_url())

    def test_counts_refresh_without_any_scheduled_run(self):
        job = self.publish()
        now = timezone.now()
        job.next_check = now + timedelta(hours=55)
        job.deadline = now + timedelta(hours=60)
        job.save()
        self.assertContains(self.client.get("/admin/"), "0 to check · 0 closing soon")
        with patch("jobs.review.timezone.now", return_value=now + timedelta(hours=14)):
            self.assertContains(self.client.get("/admin/"), "1 to check · 1 closing soon")
        with patch("jobs.review.timezone.now", return_value=now + timedelta(hours=57)):
            self.assertContains(self.client.get("/admin/"), "1 to check · 0 closing soon")
        with patch("jobs.review.timezone.now", return_value=now + timedelta(hours=61)):
            self.assertContains(self.client.get("/admin/"), "0 to check · 0 closing soon")
        job.refresh_from_db()
        self.assertEqual(job.status, "live")
        self.assertEqual(mail.outbox, [])
