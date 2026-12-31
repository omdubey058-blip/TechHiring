"""Run on the disposable Django test database only."""

import shutil
from pathlib import Path

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import LiveServerTestCase, override_settings
from playwright.sync_api import expect, sync_playwright


@override_settings(DEMO=True, DEV=True)
class Browser(LiveServerTestCase):
    def setUp(self):
        call_command("seed_demo")
        call_command("staff_setup")
        u = User.objects.create_user("publisher", password="Test-database-only-111", is_staff=True)
        u.groups.add(Group.objects.get(name="Publisher"))
        if self._testMethodName == "test_delete_jobs_mobile":
            from django.contrib.auth.models import Permission

            u.user_permissions.add(
                Permission.objects.get(content_type__app_label="jobs", codename="delete_job")
            )
        self.runtime = sync_playwright().start()
        self.addCleanup(self.runtime.stop)
        self.browser = self.runtime.chromium.launch(executable_path=shutil.which("chromium"))
        self.addCleanup(self.browser.close)

    def page(self, width=1440, js=True):
        p = self.browser.new_page(viewport={"width": width, "height": 900}, java_script_enabled=js)
        p.set_default_timeout(3500)
        self.err = []
        p.on("pageerror", lambda e: self.err.append(str(e)))
        p.on(
            "request",
            lambda req: self.err.append(req.url) if "googlesyndication" in req.url else None,
        )
        return p

    def test_layout(self):
        for width in (360, 768, 1440):
            p = self.page(width)
            for path in (
                "/",
                "/jobs",
                "/internships",
                "/jobs/prismbyte-software-engineer",
                "/guides",
                "/contact",
                "/saved",
            ):
                self.assertEqual(p.goto(self.live_server_url + path).status, 200)
                p.evaluate("document.fonts.ready")
                self.assertTrue(
                    p.evaluate("document.documentElement.scrollWidth<=innerWidth"), (width, path)
                )
            self.assertEqual(self.err, [])

    def test_mobile(self):
        p = self.page(360)
        p.goto(self.live_server_url + "/internships")
        p.select_option("[name=location]", "Pune")
        p.click("#showfilters")
        p.locator("label").filter(has_text="2027").first.click()
        p.check("[value=ECE]")
        p.click(".filter-submit")
        expect(p.locator(".card")).to_have_count(2)
        p.locator(".bookmark").first.click()
        p.click(".saved-link")
        p.reload()
        expect(p.locator(".bookmark")).to_have_attribute("aria-pressed", "true")
        p.click(".cardfoot a")
        p.click('a[href^="/demo/apply/"]')
        expect(p.locator("h1")).to_have_text("Demo application")
        p.click(".saved-link")
        p.click(".bookmark")
        expect(p.locator("#saved")).to_contain_text("No saved jobs")
        self.assertEqual(self.err, [])

    def test_nojs(self):
        p = self.page(768, False)
        p.goto(self.live_server_url + "/")
        p.fill("[name=q]", "Prismbyte")
        p.click("#search button")
        expect(p.locator(".card")).to_have_count(2)
        p.locator(".cardfoot a").first.click()
        p.get_by_text("Report a problem").click()
        p.fill("textarea", "Sample report")
        p.click("form button")
        expect(p.locator("[role=status]").first).to_contain_text("Thank you")

    def test_desktop(self):
        p = self.page()
        p.goto(self.live_server_url + "/")
        p.check('[value="Full-time"]')
        expect(p.locator(".card")).to_have_count(6)
        p.locator(".cardfoot a").first.click()
        p.go_back()
        expect(p.locator('[value="Full-time"]')).to_be_checked()
        p.select_option("select[name=sort]", "closing")
        expect(p.locator(".card h3").first).to_contain_text("Mechanical Design Engineer")
        self.assertEqual(self.err, [])

    def test_staff(self):
        p = self.page()
        p.goto(self.live_server_url + "/admin/")
        p.fill("[name=username]", "publisher")
        p.fill("[name=password]", "Test-database-only-111")
        p.click("input[type=submit]")
        expect(p.locator("body")).to_contain_text("Editorial dashboard")
        p.goto(self.live_server_url + "/admin/jobs/job/add/")
        expect(p.locator("#id_rules-0-branches")).to_be_visible()
        p.goto(self.live_server_url + "/admin/jobs/job/")
        p.locator(".action-select").first.check()
        p.select_option("[name=action]", "pause")
        p.click("button[name=index]")
        expect(p.locator(".messagelist")).to_contain_text("successful")

    def test_consent_adapter(self):
        p = self.page()
        requests = []

        def mock(route):
            requests.append(route.request.url)
            route.fulfill(status=200, content_type="text/javascript", body="/* stub */")

        p.route("**/*googlesyndication*/**", mock)
        p.set_content(
            "<button data-privacy></button>"
            + "".join(
                f'<aside hidden class="adbox" data-position="{position}" data-layout-key="-ab+12" data-slot="123456789{i}" data-client="ca-pub-1111111111111111"><div></div></aside>'
                for i, position in enumerate(("banner", "feed", "display", "article"))
            )
        )
        p.evaluate("window.TechHiringCMP={subscribe(fn){window.decide=fn},openSettings(){}}")
        p.add_script_tag(path=str(Path(__file__).resolve().parents[1] / "static/js/ads.js"))
        p.evaluate("decide(false)")
        self.assertEqual(requests, [])
        with p.expect_request("**/adsbygoogle.js?*"):
            p.evaluate("decide(true);decide(true)")
        expect(p.locator("ins")).to_have_count(4)
        expect(p.locator("script[src*=adsbygoogle]")).to_have_count(1)
        self.assertEqual(p.evaluate("window.adsbygoogle.length"), 4)
        expect(p.locator("[data-position=banner] ins")).to_have_attribute(
            "data-ad-format", "horizontal"
        )
        expect(p.locator("[data-position=feed] ins")).to_have_attribute(
            "data-ad-layout-key", "-ab+12"
        )
        expect(p.locator("[data-position=article] ins")).to_have_attribute(
            "data-ad-layout", "in-article"
        )
        expect(p.locator("[data-position=display] ins")).to_have_attribute("data-ad-format", "auto")
        with p.expect_navigation():
            p.evaluate("decide(false)")
        expect(p.locator("ins")).to_have_count(0)
        self.assertEqual(len(requests), 1)

    @override_settings(ADS_PREVIEW=True)
    def test_ad_layout(self):
        for width in (360, 768, 1440):
            p = self.page(width)
            p.goto(self.live_server_url + "/")
            p.evaluate("document.fonts.ready")

            def top(selector, index=0):
                return p.locator(selector).nth(index).bounding_box()["y"]

            self.assertTrue(top("#search") < top("[data-position=banner]") < top(".results .card"))
            self.assertTrue(
                top(".results .card", 2) < top("[data-position=feed]") < top(".results .card", 3)
            )
            self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            p.locator(".cardfoot a").first.click()
            p.evaluate("document.fonts.ready")
            self.assertTrue(top("h1") < top("[data-position=display]") < top("article h2"))
            self.assertTrue(
                top("article h2", 1) < top("[data-position=article]") < top("article h2", 2)
            )
            if width == 360:
                self.assertTrue(top("article h2", 2) < top(".apply .primary"))
            self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            self.assertEqual(self.err, [])

    @override_settings(ADS_PREVIEW=True)
    def test_mobile_direct(self):
        from io import BytesIO

        from PIL import Image

        icon = BytesIO()
        Image.new("RGB", (96, 64), "#027b76").save(icon, format="PNG")
        p = self.page(360)
        p.goto(self.live_server_url + "/admin/")
        p.fill("[name=username]", "publisher")
        p.fill("[name=password]", "Test-database-only-111")
        p.click("input[type=submit]")
        expect(p.locator(".studio-card")).to_have_count(2)
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        p.get_by_text("Job Posting", exact=True).click()
        expect(p.locator("#id_company_name")).to_be_visible()
        for field in ("restrictions", "preparation", "source", "evidence", "employer"):
            expect(p.locator("#id_" + field)).to_have_count(0)
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        for key, value in {
            "company_name": "Example Labs",
            "title": "Analytics Engineer",
            "summary": "Build reporting tools.",
            "cities": "Noida",
            "tasks": "Build dashboards",
            "skills": "SQL",
            "steps": "Submit your CV",
            "apply": "https://careers.example.org/analytics",
            "rights": "Original description",
        }.items():
            p.fill("#id_" + key, value)
        p.locator(".job-seo summary").click()
        expect(p.locator(".search-proof-title")).to_have_text(
            "Analytics Engineer at Example Labs | TechHiring.in"
        )
        expect(p.locator(".search-proof-url")).to_contain_text(
            "/jobs/example-labs-analytics-engineer"
        )
        p.fill("#id_seo_title", "Analytics Engineer in Noida | Example Labs")
        p.fill("#id_meta_description", "Build reporting tools with SQL in Noida.")
        p.fill("#id_focus_keyword", "Noida")
        p.fill("#id_additional_keywords", "analytics role, SQL dashboards")
        expect(p.locator(".seo-match")).to_contain_text("title, description")
        expect(p.locator(".search-proof-summary")).to_have_text(
            "Build reporting tools with SQL in Noida."
        )
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        p.set_input_files(
            "#id_company_logo",
            {"name": "brand.png", "mimeType": "image/png", "buffer": icon.getvalue()},
        )
        p.select_option("#id_kind", "Full-time")
        p.select_option("#id_mode", "Hybrid")
        p.click("[name=_preview]")
        expect(p.locator(".proof-bar")).to_contain_text("Preview Job")
        expect(p.locator(".search-proof-title")).to_have_text(
            "Analytics Engineer in Noida | Example Labs"
        )
        expect(p.locator("article .company-logo")).to_be_visible()
        expect(p.locator(".placement-preview")).to_have_count(0)
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        p.get_by_text("Edit Job", exact=True).click()
        expect(p.locator("#id_company_name")).to_have_value("Example Labs")
        p.fill("#id_skills", "SQL and Python")
        p.click("[name=_preview]")
        expect(p.locator("article")).to_contain_text("SQL and Python")
        p.get_by_text("Publish Directly", exact=True).click()
        expect(p.locator(".apply .primary")).to_have_attribute(
            "href", "https://careers.example.org/analytics"
        )
        expect(p.locator(".proof-bar")).to_contain_text("is live")
        expect(p).to_have_title("Analytics Engineer in Noida | Example Labs")
        expect(p.locator("meta[name=description]")).to_have_attribute(
            "content", "Build reporting tools with SQL in Noida."
        )
        expect(p.locator(".search-proof")).to_have_count(0)
        expect(p.locator(".placement-preview")).to_have_count(2)
        expect(p.locator('[data-position="display"]')).to_be_visible()
        expect(p.locator('[data-position="article"]')).to_be_visible()
        expect(p.locator("article .company-logo")).to_be_visible()
        p.goto(self.live_server_url + "/")
        expect(p.locator(".card").first).to_contain_text("Analytics Engineer")
        logo = p.locator(".card").first.locator(".company-logo")
        expect(logo).to_be_visible()
        self.assertEqual(logo.evaluate("i => i.naturalWidth"), 96)
        expect(p.locator(".placement-preview")).to_have_count(2)
        expect(p.locator(".card + .placement-preview + .card")).to_have_count(1)
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        p.goto(self.live_server_url + "/admin/")
        p.get_by_text("Article Posting", exact=True).click()
        p.fill("#id_title", "Technical interviews")
        p.fill("#id_summary", "Start here")
        p.fill("#id_body", "## Interview practice")
        p.click("[name=_preview]")
        expect(p.locator(".proof-bar")).to_contain_text("Preview Article")
        p.get_by_text("Publish Directly", exact=True).click()
        expect(p).to_have_url(self.live_server_url + "/guides/technical-interviews")
        self.assertEqual(self.err, [])

    def test_delete_jobs_mobile(self):
        p = self.page(360)
        p.goto(self.live_server_url + "/admin/")
        p.fill("[name=username]", "publisher")
        p.fill("[name=password]", "Test-database-only-111")
        p.click("input[type=submit]")
        p.goto(self.live_server_url + "/admin/jobs/job/")
        total = p.locator(".action-select").count()
        p.locator(".job-delete-link").first.click()
        modal = p.get_by_role("dialog")
        expect(modal).to_be_visible()
        expect(modal.locator("li")).to_have_count(1)
        self.assertTrue(modal.evaluate("el => el.scrollWidth <= el.clientWidth"))
        modal.get_by_text("Cancel").click()
        expect(modal).to_have_count(0)
        expect(p.locator(".action-select")).to_have_count(total)
        p.locator("#result_list tbody th a").first.click()
        p.locator(".job-delete-edit").click()
        expect(modal).to_be_visible()
        p.keyboard.press("Escape")
        expect(modal).to_have_count(0)
        p.locator(".job-delete-edit").click()
        modal.get_by_role("button", name="Delete 1 job permanently").click()
        expect(p.locator(".action-select")).to_have_count(total - 1)
        for i in range(2):
            p.locator(".action-select").nth(i).check()
        p.select_option("[name=action]", "delete_selected")
        p.click("button[name=index]")
        expect(modal).to_be_visible()
        expect(modal.locator("li")).to_have_count(2)
        modal.get_by_role("button", name="Delete 2 jobs permanently").click()
        expect(p.locator(".action-select")).to_have_count(total - 3)
        self.assertEqual(self.err, [])

    @override_settings(
        TELEGRAM_CHANNEL_URL="https://t.me/techhiring",
        WHATSAPP_CHANNEL_URL="https://whatsapp.com/channel/abc123",
    )
    def test_channel_and_review_mobile(self):
        p = self.page(360)
        for path in ("/", "/jobs/prismbyte-software-engineer"):
            p.goto(self.live_server_url + path)
            expect(p.locator(".channel-links a")).to_have_count(2)
            self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        p.goto(self.live_server_url + "/admin/")
        p.fill("[name=username]", "publisher")
        p.fill("[name=password]", "Test-database-only-111")
        p.click("input[type=submit]")
        p.locator(".studio-card").first.click()
        p.get_by_text("Job verification", exact=True).click()
        p.locator('a[href="?show=active"]').click()
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        form = p.locator(".review-row form").first
        form.locator("input[type=checkbox]").check()
        form.locator("input[type=submit]").click()
        expect(p.locator(".messagelist")).to_contain_text("Verification saved")
        self.assertEqual(self.err, [])

    def test_cookiebot(self):
        p = self.page()
        p.route(
            "**/*googlesyndication*/**", lambda route: route.fulfill(status=200, body="/* mock */")
        )
        p.set_content(
            '<script id="Cookiebot"></script><aside class="adbox" data-slot="1234567890" data-client="ca-pub-1111111111111111" hidden><div></div></aside><button data-privacy>Settings</button>'
        )
        p.evaluate(
            "window.Cookiebot={consent:{marketing:false},hasResponse:true,renew(){window.opened=true}}"
        )
        p.add_script_tag(path=str(Path(__file__).resolve().parents[1] / "static/js/ads.js"))
        expect(p.locator("ins")).to_have_count(0)
        p.click("[data-privacy]")
        self.assertTrue(p.evaluate("window.opened"))
        with p.expect_request("**/adsbygoogle.js?*"):
            p.evaluate(
                "Cookiebot.consent.marketing=true; dispatchEvent(new Event('CookiebotOnAccept'))"
            )
        expect(p.locator("ins")).to_have_count(1)

    @override_settings(
        TELEGRAM_CHANNEL_URL="https://t.me/example_jobs",
        WHATSAPP_CHANNEL_URL="https://whatsapp.com/channel/TestExample",
        INSTAGRAM_PROFILE_URL="https://www.instagram.com/example_jobs/",
        YOUTUBE_CHANNEL_URL="https://www.youtube.com/@example_jobs",
    )
    def test_connect_menu(self):
        p = self.page()
        p.goto(self.live_server_url + "/guides/backlog-rules")
        toggle = p.locator("#social-dock summary")
        options = p.locator("#social-options")
        expect(options).to_be_hidden()
        toggle.hover()
        expect(options).to_be_visible()
        options.locator("a").first.hover()
        expect(options).to_be_visible()
        p.mouse.move(10, 10)
        expect(options).to_be_hidden()
        toggle.click()
        p.mouse.move(10, 10)
        expect(options).to_be_visible()
        p.keyboard.press("Tab")
        expect(options.locator("a").first).to_be_focused()
        p.keyboard.press("Escape")
        expect(options).to_be_hidden()
        expect(toggle).to_be_focused()
        p.keyboard.press("Enter")
        expect(options).to_be_visible()
        p.locator("h1").click()
        expect(options).to_be_hidden()
        self.assertEqual(self.err, [])

        mobile = self.browser.new_page(
            viewport={"width": 360, "height": 760},
            has_touch=True,
            is_mobile=True,
            reduced_motion="reduce",
        )
        mobile.set_default_timeout(3500)
        mobile.context.route(
            "https://**/*",
            lambda route: route.fulfill(status=200, body="Mock channel", content_type="text/html"),
        )
        mobile.goto(self.live_server_url + "/jobs/prismbyte-software-engineer")
        button = mobile.locator("#social-dock summary")
        expect(button).to_have_css("animation-name", "none")
        for i, target in enumerate(
            [
                "https://whatsapp.com/channel/TestExample",
                "https://www.instagram.com/example_jobs",
                "https://www.youtube.com/@example_jobs",
                "https://t.me/example_jobs",
            ]
        ):
            button.tap()
            expect(mobile.locator("#social-options")).to_be_visible()
            with mobile.expect_popup() as popup:
                mobile.locator(".social-link").nth(i).tap()
            expect(popup.value).to_have_url(target)
            popup.value.close()
            expect(mobile.locator("#social-options")).to_be_hidden()
        mobile.locator(".apply .primary").evaluate("el => el.scrollIntoView({block:'end'})")
        mobile.wait_for_function(
            """() => document.querySelector('#social-dock summary').getBoundingClientRect().bottom <= document.querySelector('.apply .primary').getBoundingClientRect().top"""
        )
        mobile.goto(self.live_server_url + "/")
        mobile.tap("#showfilters")
        expect(button).to_be_hidden()
        mobile.tap(".filters .close")
        expect(button).to_be_visible()
        button.tap()
        mobile.set_viewport_size({"width": 640, "height": 320})
        self.assertTrue(
            mobile.evaluate(
                "document.documentElement.scrollWidth<=innerWidth && document.querySelector('#social-options').getBoundingClientRect().top >= 0"
            )
        )

    @override_settings(
        TELEGRAM_CHANNEL_URL="",
        WHATSAPP_CHANNEL_URL="",
        INSTAGRAM_PROFILE_URL="",
        YOUTUBE_CHANNEL_URL="",
    )
    def test_connect_before_setup(self):
        for width in (360, 1440):
            p = self.page(width)
            for path in ("/", "/jobs/prismbyte-software-engineer", "/guides/backlog-rules"):
                p.goto(self.live_server_url + path)
                button = p.locator("#social-dock summary")
                expect(button).to_be_visible()
                box = button.bounding_box()
                self.assertGreater(box["x"], width - 100)
                self.assertLessEqual(box["x"] + box["width"], width)
                self.assertGreater(box["y"], 450)
                self.assertLessEqual(box["y"] + box["height"], 900)
                button.click()
                expect(p.get_by_text("Channel links coming soon")).to_be_visible()
                expect(p.locator("#social-options .social-logo")).to_have_count(4)
                expect(p.locator("#social-options a")).to_have_count(0)
                button.click()
                expect(p.locator("#social-options")).to_be_hidden()
                self.assertFalse(self.err)
            p.close()
