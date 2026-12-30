"""Check the public Academy under its GitHub Pages project path."""

import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from scripts.build_site import build
from tests.language_support import LANGUAGES, speak, untranslated

SLUG = "data-engineering-studio"


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # A page opens many connections at once. A short queue loses some, and the page then hangs.


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format_string, *args):
        pass


class AcademySmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        build(root / SLUG)
        server = Server(("127.0.0.1", 0), partial(QuietHandler, directory=root))
        cls.addClassCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/{SLUG}/learn.html"
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def guess(self, page):
        """Answer the question of the picture. The lab with the numbers opens only then."""
        expect(page.locator("#lab")).to_be_hidden()
        page.locator("#picture .sc-choice").first.click()
        expect(page.locator("#lab")).to_be_visible()

    def test_responsive_translated_and_operable_offline(self):
        for width in (320, 390, 768, 1366):
            with self.subTest(width=width):
                context = self.browser.new_context(viewport={"width": width, "height": 900})
                try:
                    self.check_layout(context, width)
                finally:
                    context.close()

    def check_layout(self, context, width):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.assertEqual(page.goto(self.url).status, 200)
        terraform = page.locator("#lessons button[data-id='terraform']")
        expect(terraform).to_be_visible()

        context.set_offline(True)
        terraform.click()
        expect(terraform).to_have_attribute("aria-current", "true")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)

        speak(page, "de")
        expect(page.locator("html")).to_have_attribute("lang", "de")
        expect(terraform).to_have_attribute("aria-current", "true")

        page.locator("#map").click()
        expect(page.locator("#architecture")).to_be_visible()
        expect(page.locator("#map")).to_have_attribute("aria-expanded", "true")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        self.assertEqual(errors, [])

    def test_guided_retry_challenge_and_local_progress(self):
        context = self.browser.new_context(viewport={"width": 390, "height": 900})
        self.addCleanup(context.close)
        page = context.new_page()
        self.assertEqual(page.goto(self.url).status, 200)
        page.locator("#lessons button[data-id='scala']").click()
        levels = page.locator("#levels button")
        for index in (1, 2, 0):
            levels.nth(index).click()
            expect(levels.nth(index)).to_have_attribute("aria-pressed", "true")

        options = page.locator("#exercise button")
        action = page.locator("#actions button").first
        expect(options).to_have_count(3)
        options.nth(0).click()
        action.click()
        expect(page.locator("#feedback")).to_be_visible()
        expect(page.locator("#feedback.good")).to_have_count(0)

        action.click()
        options.nth(1).click()
        action.click()
        expect(page.locator("#feedback.good")).to_be_visible()

        progress = page.locator("#progress")
        before_challenge = progress.evaluate("element => element.value")
        page.locator("#modes button").nth(1).click()
        expect(page.locator("#feedback.good")).to_have_count(0)
        options.nth(2).click()
        action.click()
        expect(page.locator("#feedback.good")).to_be_visible()
        after_challenge = progress.evaluate("element => element.value")
        self.assertGreater(after_challenge, before_challenge)

        self.assertEqual(page.reload().status, 200)
        expect(progress).to_have_js_property("value", after_challenge)

    def test_labs_timers_and_self_report(self):
        context = self.browser.new_context(viewport={"width": 390, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.clock.install()
        page.goto(self.url)
        page.locator("#levels button").nth(1).click()
        self.guess(page)
        page.locator('#lab input[type=text]').fill('999')
        page.get_by_role("button", name="Check type").click()
        expect(page.locator("#lab output")).to_have_text("Right(999)")
        page.locator('#lab input[type=text]').fill('1.0')
        page.get_by_role("button", name="Check type").click()
        expect(page.locator("#lab output")).to_have_text("Left(invalid_level)")

        page.locator('[data-id="terraform"]').click()
        expect(page.locator("#lab output")).to_contain_text("Remaining 600")
        self.guess(page)
        page.locator("#lab select").first.select_option("2")
        page.locator("#lab select").last.select_option("balanced")
        expect(page.locator("#lab output")).to_contain_text("Target met")
        page.locator('[data-id="ci"]').click()
        expect(page.locator("#lab output")).to_contain_text("blocked")
        self.guess(page)
        page.locator("#lab input").nth(2).check()
        expect(page.locator("#lab output")).to_contain_text("Ready")
        expect(page.locator('#lab a[href*="/actions/runs/"]')).to_have_count(2)
        page.locator('[data-id="capstone"]').click()
        page.locator("#levels button").nth(1).click()
        expect(page.locator("#lab pre")).to_contain_text("pipeline.incident")
        expect(page.locator("#lab input")).to_have_count(8)
        self.guess(page)
        page.locator('[name="missing"]').uncheck()
        expect(page.locator("#lab output")).to_have_text("KPI release blocked")
        page.get_by_role("button", name="Reset decisions").click()
        expect(page.locator("#lab output")).to_contain_text("2095")
        page.locator("#modes button").nth(1).click()
        expect(page.locator("#lab")).to_be_hidden()
        page.clock.fast_forward(91000)
        expect(page.locator("#feedback")).to_contain_text("Time is up")
        expect(page.locator("#time")).to_have_text("0 / 1")
        page.locator("#modes button").last.click()
        routes = page.locator("#exercise details")
        expect(routes).to_have_count(3)
        for route, count in zip(routes.all(), (4, 7, 13), strict=True):
            route.locator("summary").click()
            expect(route.locator("li")).to_have_count(count)
        expect(page.locator("#time")).to_have_count(0)
        page.get_by_role("button", name="3 min", exact=True).click()
        expect(page.locator('[data-id="scala"]')).to_have_attribute("aria-current", "true")
        page.get_by_role("button", name="Next stop").click()
        expect(page.locator('[data-id="terraform"]')).to_have_attribute("aria-current", "true")
        expect(page.locator("#exercise > p")).to_have_text("Stop 2 / 4")
        page.locator('[data-id="growth"]').click()
        expect(page.locator("#exercise > p")).to_have_text("Outside this route")
        page.get_by_role("button", name="Return to route").click()
        expect(page.locator("#exercise > p")).to_have_text("Stop 2 / 4")
        page.get_by_role("button", name="Previous stop").click()
        expect(page.locator("#exercise > p")).to_have_text("Stop 1 / 4")
        page.get_by_text("Jump to a route topic", exact=True).click()
        page.locator("#exercise details").get_by_role("button", name="CI/CD", exact=True).click()
        expect(page.locator("#exercise > p")).to_have_text("Stop 3 / 4")
        expect(page.locator('#exercise [aria-current="step"]')).to_have_text("CI/CD")
        page.get_by_role("button", name="Pause timer").click()
        paused_time = page.locator("#time").inner_text()
        page.clock.fast_forward(20000)
        expect(page.locator("#time")).to_have_text(paused_time)
        page.get_by_role("button", name="Resume timer").click()
        expect(page.locator("#time")).to_have_text(paused_time)
        page.clock.fast_forward(185000)
        expect(page.locator("#time")).to_contain_text("Overtime +0:")
        page.get_by_role("button", name="Next stop").click()
        page.get_by_role("button", name="Finish", exact=True).click()
        expect(page.locator("#exercise > p")).to_contain_text("Visited stops 4 / 4")
        expect(page.locator("#time")).to_have_count(0)
        summary = page.locator("#exercise details").last
        summary.locator("summary").click()
        speak(page, "tr")
        expect(summary).to_have_attribute("open", "")
        speak(page, "en")
        page.get_by_role("button", name="10 min", exact=True).click()
        expect(page.locator("#exercise > p")).to_have_text("Stop 1 / 7")
        page.locator("#stats summary").last.click()
        page.locator('input[type=file]').set_input_files({
            "name": "result.json", "mimeType": "application/json",
            "buffer": b'{"version":1,"checks":{"scala":true,"terraform":true,"sql":false}}',
        })
        expect(page.locator("#stats")).to_contain_text("sql ×")
        page.locator('input[type=file]').set_input_files({"name": "broken.json", "mimeType": "application/json", "buffer": b"{}"})
        expect(page.locator("#stats")).to_contain_text("Invalid result file.")
        page.locator("#modes button").first.click()
        page.locator("#levels button").nth(2).click()  # Another level leaves the list open as well.
        expect(page.locator("#stats details").last).to_have_attribute("open", "")
        speak(page, "de")  # What somebody has opened stays open, and only the words change.
        expect(page.locator("#stats details").last).to_have_attribute("open", "")
        expect(page.locator("#stats")).to_contain_text("Ungültige Ergebnisdatei.")
        speak(page, "en")
        expect(page.locator("#progress")).to_have_js_property("value", 0)

    def test_lesson_contract_and_layout(self):
        context = self.browser.new_context(viewport={"width": 320, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url)
        lessons = page.evaluate("async () => (await import('./curriculum.js')).lessons")
        self.assertEqual(len({lesson["id"] for lesson in lessons}), 13)
        for lesson in lessons:
            english = [set() for _ in range(3)]  # One for each level.
            for task in ("practice", "challenge"):
                self.assertIn(lesson["en"][task][4], range(3))
                for lang in LANGUAGES:
                    self.assertEqual(lesson[lang][task][4], lesson["en"][task][4])
                    self.assertEqual(len(lesson[lang][task]), 6)
            page.locator(f'[data-id="{lesson["id"]}"]').click()
            page.locator("#levels button").nth(1).click()
            for lang in LANGUAGES:
                speak(page, lang)
                expect(page.locator("#reading")).to_have_text(lesson[lang]["implement"])
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 320)
                for level in range(page.locator("#levels button").count()):
                    page.locator("#levels button").nth(level).click()
                    with self.subTest(lesson=lesson["id"], lang=lang, level=level):
                        self.assertEqual(untranslated(page, english[level]), [])
                page.locator("#levels button").nth(1).click()

    def test_sql_grain_comparison(self):
        context = self.browser.new_context(viewport={"width": 390, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=sql")
        page.locator("#levels button").nth(1).click()
        context.set_offline(True)
        result = page.locator("#lab output")
        expect(result).to_contain_text("1497 cents")
        self.guess(page)
        strategy = page.locator("#lab select").last
        strategy.select_option("amount")
        expect(result).to_contain_text("499 cents")
        strategy.select_option("transaction")
        expect(result).to_contain_text("998 cents")
        page.locator("#lab select").first.select_option("alternate")
        expect(result).to_contain_text("1197 cents")
        speak(page, "de")
        expect(result).to_contain_text("1197 Cent")
        expect(strategy).to_have_value("transaction")

    def test_stream_partition_lag(self):
        context = self.browser.new_context(viewport={"width": 390, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=stream")
        expect(page.locator("#lab li")).to_have_count(4)
        expect(page.locator("#lab output")).to_contain_text("Remaining 600")
        self.guess(page)
        page.locator("#lab select").first.select_option("2")
        page.locator("#lab select").last.select_option("balanced")
        expect(page.locator("#lab output")).to_contain_text("Remaining 0")
        expect(page.locator("#lab li").filter(has_text="Worker 2")).to_have_count(2)
        speak(page, "de")
        expect(page.locator("#lab li").filter(has_text="Worker 2 · Maximum")).to_have_count(2)
        expect(page.locator("#lab output")).to_contain_text("Rest 0")

    def test_hourly_backfill_requires_matching_original(self):
        context = self.browser.new_context(viewport={"width": 390, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=airflow")
        lab = page.locator("#lab")
        expect(lab.locator("li")).to_have_count(4)
        expect(lab.locator("output")).to_have_text("Revenue report blocked.")
        self.guess(page)
        lab.locator("select").last.select_option("restore")
        expect(lab.locator("output")).to_have_text("4 sales · 1696 cents")
        for source in ("unavailable", "mismatch"):
            lab.locator("select").first.select_option(source)
            expect(lab.locator("output")).to_have_text("Revenue report blocked.")
        speak(page, "de")
        expect(lab.locator("select").first).to_have_value("mismatch")
        expect(lab.locator("output")).to_have_text("Umsatzbericht gesperrt.")

    def test_warehouse_equal_totals_can_hide_transaction_mismatch(self):
        context = self.browser.new_context(viewport={"width": 390, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=warehouse")
        lab = page.locator("#lab")
        expect(lab.locator("output")).to_have_text(
            "Local 998 cents · Warehouse 998 cents · 2 transaction IDs differ"
        )
        self.guess(page)
        lab.locator("select").select_option("cutoff")
        expect(lab.locator("output")).to_contain_text("Warehouse 499 cents")
        lab.locator("select").select_option("matched")
        expect(lab.locator("output")).to_contain_text("Transactions match")
        speak(page, "de")
        expect(lab.locator("select")).to_have_value("matched")
        expect(lab.locator("output")).to_contain_text("Transaktionen stimmen überein")

    def test_roas_changes_with_duplicate_revenue_and_zero_spend(self):
        context = self.browser.new_context(viewport={"width": 320, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=growth")
        lab = page.locator("#lab")
        expect(lab.locator("output")).to_contain_text("ROAS 99.8%")
        self.guess(page)
        lab.locator("select").last.select_option("raw")
        expect(lab.locator("output")).to_contain_text("ROAS 149.7%")
        lab.locator("select").first.select_option("0")
        expect(lab.locator("output")).to_contain_text("undefined (zero spend)")
        speak(page, "de")
        expect(lab.locator("output")).to_contain_text("nicht definiert")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 320)

    def test_feature_availability_and_staleness(self):
        context = self.browser.new_context(viewport={"width": 320, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=design")
        lab = page.locator("#lab")
        result = lab.locator("output")
        expect(result).to_have_text("Level 4 · Feature age 25 minutes")
        self.guess(page)
        for time, expected in (
            ("10:02", "Feature unavailable"),
            ("10:40", "Feature is stale"),
            ("10:50", "Level 8 · Feature age 30 minutes"),
        ):
            lab.locator("select").select_option(time)
            expect(result).to_contain_text(expected)
        speak(page, "de")
        expect(lab.locator("select")).to_have_value("10:50")
        expect(result).to_contain_text("Level 8")

    def test_governance_scope_and_human_review(self):
        context = self.browser.new_context(viewport={"width": 320, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=ai")
        lab = page.locator("#lab")
        expect(lab.locator("output")).to_contain_text("Allowed")
        # The picture asks about the restricted table with an approval at hand. The lab shows the same case.
        self.guess(page)
        expect(lab.locator("output")).to_contain_text("Denied")
        lab.locator("select").first.select_option("publish")
        lab.locator("select").last.select_option("pending")
        expect(lab.locator("output")).to_contain_text("Held")
        lab.locator("select").last.select_option("approved")
        expect(lab.locator("output")).to_contain_text("Allowed")
        lab.locator("select").first.select_option("raw")
        expect(lab.locator("output")).to_contain_text("Denied")
        expect(lab.locator("pre")).to_contain_text("restricted_table")
        speak(page, "de")
        expect(lab.locator("output")).to_contain_text("Abgelehnt")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 320)

    def test_rollback_requires_verified_image_and_compatible_schema(self):
        context = self.browser.new_context(viewport={"width": 320, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url + "?lesson=docker")
        lab = page.locator("#lab")
        expect(lab.locator("output")).to_contain_text("Verify image provenance")
        self.guess(page)
        lab.locator("select").first.select_option("digest")
        expect(lab.locator("output")).to_contain_text("cannot read schema v2")
        lab.locator("select").last.select_option("v1")
        expect(lab.locator("output")).to_contain_text("Eligible for rehearsal")
        speak(page, "de")
        expect(lab.locator("output")).to_contain_text("Bereit für die Probe")
        expect(lab.locator("select").first).to_have_value("digest")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 320)

    def test_presentation_summary_links_skipped_topics(self):
        context = self.browser.new_context(viewport={"width": 320, "height": 850})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url)
        page.locator("#modes button").last.click()
        page.get_by_role("button", name="3 min", exact=True).click()
        page.get_by_text("Jump to a route topic", exact=True).click()
        page.locator("#exercise details").get_by_role("button", name="Failure Lab", exact=True).click()
        page.get_by_role("button", name="Finish", exact=True).click()
        expect(page.locator("#exercise > p")).to_contain_text("Visited stops 2 / 4")
        speak(page, "de")
        page.get_by_text("Themen zum Nachholen", exact=True).click()
        review = page.locator("#exercise ul")
        expect(review.get_by_role("link")).to_have_count(2)
        review.get_by_role("link", name="Terraform").click()
        expect(page.locator('[data-id="terraform"]')).to_have_attribute("aria-current", "true")
        expect(page.get_by_role("button", name="Lernen", exact=True)).to_have_attribute("aria-pressed", "true")
