"""Browser checks for the six local Data Odyssey missions."""

import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer

from playwright.sync_api import expect, sync_playwright

from web.server import PUBLIC, GuestHandler, Handler

ROUTES = ("/", "/traffic", "/packets", "/recovery", "/revenue", "/incident")
VIEWPORTS = (320, 390, 768, 1366)


class Server(HTTPServer):
    request_queue_size = 64  # A page opens many connections at once. A short queue loses some, and the page then hangs.


class QuietHandler(Handler):
    def log_message(self, format_string, *args):
        pass


class BrowserSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = Server(("127.0.0.1", 0), QuietHandler)
        cls.server = server
        cls.addClassCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}"
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)
        print(f"Chromium {cls.browser.version} at {cls.url}", flush=True)

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 390, "height": 900})
        self.addCleanup(self.page.close)
        self.errors = []
        self.external_requests = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("request", self.capture_request)

    def capture_request(self, request):
        if not request.url.startswith(self.url + "/"):
            self.external_requests.append(request.url)

    def tearDown(self):
        self.assertEqual(self.errors, [], "Uncaught page errors")
        self.assertEqual(self.external_requests, [], "External browser requests")

    def open(self, route):
        response = self.page.goto(self.url + route)
        self.assertIsNotNone(response)
        self.assertEqual(response.status, 200)
        expect(self.page.locator(".mission-nav a")).to_have_count(6)
        expect(self.page.locator(".mission-nav a[aria-current=page]")).to_have_attribute("href", route)

    def click(self, name):
        self.page.get_by_role("button", name=name, exact=True).click()

    def test_analytics_challenge(self):
        page = self.page
        page.goto(self.url + "/analytics")
        page.click("#challenge")
        expect(page.locator("#hint")).to_be_disabled()
        page.fill("#editor", "SELECT 0")
        page.click("#run")
        expect(page.locator("#feedback")).to_contain_text("differs", timeout=35000)
        page.click("#challenge")
        page.click("#solution")
        page.click("#use-solution")
        page.click("#run")
        expect(page.locator("#feedback")).to_contain_text("matches the reference", timeout=35000)
        page.click("#present")
        expect(page.locator("#present")).to_have_attribute("aria-pressed", "true")
        page.keyboard.press("Escape")
        expect(page.locator("#present")).to_have_attribute("aria-pressed", "false")

    def test_architecture_local(self):
        self.page.goto(self.url)
        self.page.locator('a[href="/architecture"]').click()
        expect(self.page.locator("#evidence")).to_contain_text("SIGKILL")
        self.page.select_option("#pattern", "lambda")
        expect(self.page.locator("#flow .line")).to_have_count(2)
        self.page.locator("#links a", has_text="Kafka").click()
        expect(self.page).to_have_url(self.url + "/streaming")

    def test_resilience_recorded_local_view(self):
        self.page.goto(self.url)
        self.page.locator('a[href="/resilience"]').click()
        self.page.select_option("#lab-case", "spark")
        expect(self.page.locator("#case-metrics")).to_contain_text("SIGKILL")
        self.page.locator("#streaming-link").click()
        expect(self.page).to_have_url(self.url + "/streaming")

    def test_streaming_local_capture(self):
        self.page.goto(self.url)
        self.page.locator('a[href="/streaming"]').click()
        expect(self.page.locator("#report-status")).to_contain_text("Measured on an isolated runner")
        self.page.select_option("#scenario", "optimized")
        expect(self.page.locator("#comparison")).to_contain_text("End-to-end P95")
        self.page.locator("#operations-link").click()
        expect(self.page).to_have_url(self.url + "/operations")

    def test_operations_measures_then_replays_incidents(self):
        page = self.page
        page.goto(self.url)
        page.locator('a[href="/operations"]').click()
        with page.expect_response(self.url + "/api/operations") as reply:
            page.locator("#run-measurement").click()
        self.assertEqual(reply.value.status, 200)
        report = reply.value.json()
        measured = report["measured"]
        self.assertEqual(measured["source"], "measured")
        self.assertEqual(measured["lag"], 0)
        self.assertGreater(measured["throughput_eps"], 0)
        expect(page.locator("#measured-throughput")).to_be_visible()
        original = page.locator("#measured-metrics").inner_text()
        for case, index in (("slow_consumer", 4), ("stale_source", 6)):
            page.select_option("#scenario", case)
            scenario = report["simulations"][case]
            step = scenario["timeline"][index]
            page.locator(f"#timeline button[data-index='{index}']").click()
            expect(page.locator("#pipeline-health")).to_contain_text(step["health"], ignore_case=True)
            expect(page.locator("#alerts")).to_contain_text(step["alerts"][0])
            page.locator("#time-step").press("End")
            expect(page.locator("#pipeline-health")).to_contain_text("healthy", ignore_case=True)
            self.assertEqual(page.locator("#measured-metrics").inner_text(), original)
        page.locator("#diagnosis > summary").click()
        expect(page.locator("#root-cause")).to_contain_text(scenario["root_cause"])
        page.route("**/api/operations", lambda route: route.fulfill(status=503))
        page.locator("#run-measurement").click()
        expect(page.locator("#measurement-status[data-error]")).to_be_visible()

    def test_labs_of_the_studio_show_their_pictures(self):
        """The local Studio serves the shared frame and the same pictures as the public site. See docs/DESIGN.md."""
        self.page.emulate_media(reduced_motion="reduce")
        for route in ("/streaming", "/resilience", "/operations", "/reliability", "/architecture", "/analytics",
                      "/modeling.html", "/simulator.html", "/whiteboard.html", "/technical.html", "/atlas.html"):
            with self.subTest(route=route):
                self.page.goto(self.url + route)
                expect(self.page.locator(".st-strip .st-title")).to_be_visible()
                self.page.locator(".sc-choice").first.click()
                expect(self.page.locator('.sc-choice[data-verdict="right"]')).to_have_count(1)
                expect(self.page.locator(".st-idea")).to_be_visible()
        connection = HTTPConnection("127.0.0.1", self.server.server_port)
        self.addCleanup(connection.close)
        for page in sorted(PUBLIC):
            connection.request("GET", page)
            response = connection.getresponse()
            response.read()
            self.assertEqual((response.status, response.headers["Location"]),
                             (302, "https://arslanmit.github.io/data-engineering-studio" + page))

    def test_reliability_runs_real_recovery(self):
        self.page.goto(self.url + "/reliability")
        for case, count in (("late", 7), ("missing", 6), ("corrupt", 6)):
            with self.subTest(case=case):
                self.page.locator(f'[name=scenario][value={case}]').check()
                with self.page.expect_response(self.url + "/api/reliability") as response:
                    self.page.locator("#reliability button[type=submit]").click()
                self.assertEqual(response.value.status, 200)
                payload = response.value.json()
                self.assertEqual(payload["scenario"], case)
                self.assertTrue(payload["idempotent"])
                expect(self.page.locator("#gate-status")).to_have_text("Blocked")
                expect(self.page.locator("#recovery-status")).to_have_text("Verified")
                expect(self.page.locator("#events-after")).to_have_text(str(count))
                expect(self.page.locator("#lab-steps li")).to_have_count(6)
                expect(self.page.locator("#retry-status")).to_have_text("Unchanged")
        self.page.route("**/api/reliability", lambda route: route.fulfill(status=503))
        self.page.locator("#reliability button[type=submit]").click()
        expect(self.page.locator("#feedback")).to_contain_text("Could not complete")
        expect(self.page.locator("#reliability-totals")).to_be_hidden()
        expect(self.page.locator("#reliability-trace")).to_be_hidden()

    def test_six_routes_render_in_both_languages_at_four_widths(self):
        for width in VIEWPORTS:
            self.page.set_viewport_size({"width": width, "height": 900})
            for route in ROUTES:
                with self.subTest(width=width, route=route):
                    self.open(route)
                    expect(self.page.locator("html")).to_have_attribute("lang", "en")
                    expect(self.page.get_by_role("heading", level=1)).to_be_visible()
                    self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                    self.click("Türkçe")
                    expect(self.page.locator("html")).to_have_attribute("lang", "tr")
                    expect(self.page.get_by_role("heading", level=1)).to_be_visible()
                    self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)

    def test_purchase_counts_distinct_ids_with_equal_amount(self):
        self.open("/")
        checks = self.page.get_by_role("checkbox")
        checks.nth(0).check()
        checks.nth(1).check()
        self.click("Check with SQL")
        expect(self.page.locator("#verified-value")).to_have_text("$9.98")
        expect(self.page.locator("#sales-value")).to_have_text("2")

    def test_traffic_gate_rejects_over_budget(self):
        self.open("/traffic")
        self.page.locator("#routing").select_option("balanced")
        self.page.locator("#workers").select_option("4")
        self.click("Run simulation")
        expect(self.page.get_by_role("status")).to_contain_text("Cost target missed")
        self.page.locator("#workers").select_option("2")
        self.click("Run simulation")
        expect(self.page.locator("#drain")).to_have_text("9 s")
        expect(self.page.get_by_role("status")).to_contain_text("Recovery and cost targets met")

    def test_malformed_packets_reach_quarantine(self):
        self.open("/packets")
        for line in ("Line 1", "Line 4"):
            self.page.get_by_role("checkbox", name=line, exact=True).check()
        self.click("Run validation")
        expect(self.page.locator("#accepted")).to_have_text("2")
        expect(self.page.locator("#quarantined")).to_have_text("5")
        expect(self.page.locator("#decisions")).to_contain_text("Duplicate field name.")

    def test_checkpoint_gap_blocks_revenue_before_safe_replay(self):
        self.open("/recovery")
        self.page.locator("input[value=optimistic]").check()
        self.click("Restart and verify")
        expect(self.page.locator("#revenue")).to_have_text("Blocked")
        expect(self.page.locator("[data-missing=true]")).to_contain_text("sale-104")
        self.page.locator("input[value=committed]").check()
        self.click("Restart and verify")
        expect(self.page.locator("#replayed")).to_have_text("1")
        expect(self.page.locator("#revenue")).to_have_text("$20.95")

    def test_source_digest_blocks_an_equal_total_from_altered_rows(self):
        self.open("/revenue")
        self.page.locator("#archive").select_option("mismatch")
        self.click("Backfill verified rows")
        expect(self.page.locator("#amount")).to_have_text("Blocked")
        expect(self.page.get_by_role("status")).to_contain_text("Archive records differ")
        self.page.locator("#archive").select_option("available")
        self.click("Backfill verified rows")
        expect(self.page.locator("#amount")).to_have_text("$16.96")
        expect(self.page.locator("#restored-count")).to_have_text("2")

    def test_incident_withholds_then_releases_after_all_four_gates(self):
        self.open("/incident")
        self.page.locator("#workers").select_option("2")
        self.page.locator("#routing").select_option("balanced")
        self.page.locator("#policy").select_option("discard")
        self.click("Run incident response")
        expect(self.page.locator("[data-gate=packet_accounting]")).to_have_attribute("data-pass", "false")
        expect(self.page.locator("#amount")).to_have_text("Withheld")
        self.page.locator("#policy").select_option("quarantine")
        run = self.page.get_by_role("button", name="Run incident response")
        run.focus()
        self.page.keyboard.press("Enter")
        expect(self.page.locator("[data-pass=true]")).to_have_count(4)
        expect(self.page.locator("#amount")).to_have_text("$20.95")
        self.page.route("**/api/incident?*", lambda route: route.abort())
        run.click()
        expect(self.page.get_by_role("status")).to_contain_text("The local incident run failed")
        expect(self.page.locator("#totals")).to_be_hidden()

    def test_sql_lab_requires_opt_in_and_checks_both_fixtures(self):
        self.page.goto(self.url + "/sql-lab")
        run = self.page.get_by_role("button", name="Run and check")
        outcome = self.page.get_by_role("status")
        query = self.page.get_by_role("textbox", name="Your SQL query")
        run.click()
        expect(outcome).to_contain_text("--sql-lab")
        self.server.sql_lab = True
        self.addCleanup(setattr, self.server, "sql_lab", False)
        run.click()
        expect(outcome).to_contain_text("did not pass")
        expect(self.page.locator("#observed")).to_contain_text("A | 499")
        query.fill("SELECT 'A' AS transaction_id, 499 AS cents UNION ALL SELECT 'B', 499")
        run.click()
        expect(outcome).to_contain_text("did not pass")
        query.fill("SELECT transaction_id, MIN(cents) AS cents FROM bronze GROUP BY transaction_id")
        run.click()
        expect(outcome).to_have_text("Passed both fixtures.")
        self.page.get_by_label("Exercise", exact=True).select_option("replays")
        expect(self.page.locator("#rows")).to_be_hidden()
        run.click()
        expect(outcome).to_contain_text("did not pass")
        query.fill("SELECT transaction_id, MIN(cents) AS cents FROM bronze GROUP BY transaction_id HAVING COUNT(*) > 1")
        run.click()
        expect(outcome).to_have_text("Passed both fixtures.")
        expect(self.page.locator("#observed")).to_have_text("transaction_id | cents\nA | 499")
        query.fill("DROP TABLE bronze")
        run.click()
        expect(outcome).to_contain_text("single read-only SELECT")
        expect(self.page.locator("#rows")).to_be_hidden()
        for width in (320, 1366):
            self.page.set_viewport_size({"width": width, "height": 900})
            self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)

    def test_python_lab_validates_type_and_boundaries(self):
        self.server.sql_lab = True
        self.addCleanup(setattr, self.server, "sql_lab", False)
        self.page.goto(self.url + "/python-lab")
        run = self.page.get_by_role("button", name="Run and check")
        query = self.page.get_by_role("textbox", name="Your Python expression")
        outcome = self.page.get_by_role("status")
        run.click()
        expect(outcome).to_contain_text("did not pass")
        query.fill("is_integer and 1 <= level <= 999")
        run.click()
        expect(outcome).to_have_text("Passed both fixtures.")
        query.fill("print(level)")
        run.click()
        expect(outcome).to_contain_text("Use only level")

        self.page.get_by_label("Exercise", exact=True).select_option("function")
        query = self.page.get_by_role("textbox", name="Your Python function")
        run.click()
        expect(outcome).to_contain_text("did not pass")
        query.fill("def validate(level, is_integer):\n    if not is_integer:\n        return False\n    return 1 <= level <= 999")
        run.click()
        expect(outcome).to_have_text("Passed both fixtures.")
        self.page.get_by_label("Exercise", exact=True).select_option("predicate")
        expect(self.page.get_by_role("textbox", name="Your Python expression")).to_be_visible()
        expect(self.page.locator("#rows")).to_be_hidden()

    def test_private_python_grade_uses_presenter_key_and_hides_cases(self):
        from web.interview import Interview

        self.server.interview = Interview("private-grade-test")
        self.addCleanup(setattr, self.server, "interview", None)
        self.server.private_python_cases = None
        self.addCleanup(delattr, self.server, "private_python_cases")
        path = self.url + "/api/python-interview"
        headers = {"Origin": self.url}
        good = "def validate(level, is_integer):\n    return is_integer and 1 <= level <= 999"
        overfit = good + " and level != 42"
        self.assertEqual(self.page.request.post(path, headers=headers, data={"source": good}).status, 404)
        self.server.private_python_cases = ((42, True),)
        invite = self.server.interview.handle("invite", "private-grade-test")["invite"]
        self.assertEqual(self.page.request.post(
            path, headers={**headers, "Authorization": "Bearer " + invite}, data={"source": good}
        ).status, 403)

        self.page.set_viewport_size({"width": 320, "height": 850})
        self.page.goto(self.url + "/python-interview")
        self.page.get_by_label("Presenter key").fill("private-grade-test")
        for source, passed in ((overfit, False), (good, True), ("print(42)", False)):
            self.page.get_by_label("Candidate function").fill(source)
            with self.page.expect_response(path) as graded:
                self.page.get_by_role("button", name="Grade privately").click()
            self.assertEqual(graded.value.json(), {"passed": passed})
            expected = "Passed the assessment." if passed else "Did not pass the assessment."
            expect(self.page.get_by_role("status")).to_have_text(expected)
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 320)

    def test_remote_exercises_require_presenter_key(self):
        from unittest.mock import Mock

        from web.interview import Interview

        self.server.interview = Interview("remote-presenter-test")
        self.addCleanup(setattr, self.server, "interview", None)
        self.server.remote_exercises = Mock()
        self.server.remote_exercises.handle.side_effect = [
            {"status": "queued", "url": "https://github.com/arslanmit/data-engineering-studio/actions/runs/1"},
            {"status": "cancellation_requested"},
            {"status": "cancelled", "cleanup": "verified", "complete": True},
        ]
        self.addCleanup(delattr, self.server, "remote_exercises")
        guest = self.server.interview.handle("invite", "remote-presenter-test")["invite"]
        headers = {"Origin": self.url, "Authorization": "Bearer " + guest}
        for action, data in (("start", {"exercise": "scala"}), ("status", {}), ("cancel", {})):
            self.assertEqual(self.page.request.post(
                self.url + "/api/remote-exercises/" + action, headers=headers, data=data
            ).status, 403)
        self.server.remote_exercises.handle.assert_not_called()
        self.page.set_viewport_size({"width": 320, "height": 850})
        self.page.goto(self.url + "/remote-exercises")
        self.page.get_by_label("Presenter key").fill("remote-presenter-test")
        self.page.get_by_label("Exercise", exact=True).select_option("terraform")
        self.page.get_by_role("button", name="Start remote exercise").click()
        expect(self.page.get_by_role("status")).to_have_text("Queued")
        self.page.get_by_role("button", name="Cancel run").click()
        expect(self.page.get_by_role("status")).to_contain_text("Cancellation requested")
        self.page.get_by_role("button", name="Refresh status").click()
        expect(self.page.get_by_role("status")).to_have_text("Cancelled")
        expect(self.page.locator("#runner-cleanup")).to_have_text("Workspace removal verified.")
        self.server.remote_exercises.handle.assert_any_call("start", "terraform")
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 320)

    def test_presenter_routes_timer_and_challenge(self):
        self.assertEqual(self.page.goto(self.url + "/presenter").status, 404)
        self.server.presenter = True
        self.server.sql_lab = True
        self.addCleanup(setattr, self.server, "presenter", False)
        self.addCleanup(setattr, self.server, "sql_lab", False)
        self.page.clock.install()
        self.page.goto(self.url + "/presenter")
        route = self.page.locator("#route a")
        expect(route).to_have_count(1)
        self.page.locator("#duration").select_option("30")
        expect(route).to_have_count(7)
        self.page.locator("#duration").select_option("10")
        expect(route).to_have_count(3)
        self.click("Start timer")
        self.page.clock.run_for(1200)
        expect(self.page.get_by_role("timer")).to_have_text("09:59")
        self.click("Pause timer")
        self.page.clock.run_for(1200)
        expect(self.page.get_by_role("timer")).to_have_text("09:59")
        self.click("Resume timer")
        self.page.clock.run_for(1200)
        expect(self.page.get_by_role("timer")).to_have_text("09:58")
        self.click("Reset timer")
        expect(self.page.get_by_role("timer")).to_have_text("10:00")
        self.page.locator("#challenge").check()
        link = self.page.get_by_role("link", name="SQL Playground")
        expect(link).to_have_attribute("href", "/sql-lab?challenge=1")
        self.page.goto(self.url + link.get_attribute("href"))
        with self.page.expect_response(lambda r: r.url.endswith("/api/sql-lab")) as result:
            self.click("Run and check")
        self.assertNotIn("expected", result.value.json())
        expect(self.page.locator("#observed")).to_be_visible()
        expect(self.page.locator("#expected-panel")).to_be_hidden()
        self.page.goto(self.url + "/sql-lab")
        self.click("Run and check")
        expect(self.page.locator("#expected-panel")).to_be_visible()

    def test_interview_proposal_requires_presenter_approval(self):
        from web.interview import Interview

        self.server.presenter = True
        self.server.interview = Interview("local-browser-test")
        guest_server = self.enterContext(Server(("127.0.0.1", 0), GuestHandler))
        guest_server.interview = self.server.interview
        worker = threading.Thread(target=guest_server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(guest_server.shutdown)
        guest_origin = f"http://127.0.0.1:{guest_server.server_port}"
        self.server.guest_origin = guest_origin
        self.addCleanup(delattr, self.server, "guest_origin")
        self.addCleanup(setattr, self.server, "presenter", False)
        self.addCleanup(setattr, self.server, "interview", None)
        self.page.goto(self.url + "/presenter")
        self.page.locator("#presenter-key").fill("local-browser-test")
        self.click("Create invite")
        link = self.page.locator("#invite-link")
        expect(link).to_be_visible()
        with self.browser.new_context() as context:
            guest = context.new_page()
            invite = link.get_attribute("href")
            self.assertTrue(invite.startswith(guest_origin + "/guest#invite="))
            for path in ("/", "/presenter", "/sql-lab", "/consent", "/fixtures/packets"):
                self.assertEqual(guest.request.get(guest_origin + path).status, 404)
            for path in ("/api/interview/approve", "/api/sql-lab", "/api/consent/grant", "/api/python-interview", "/api/remote-exercises/start"):
                response = guest.request.post(guest_origin + path, headers={"Origin": guest_origin}, data={})
                self.assertEqual(response.status, 404)
            guest.goto(invite)
            guest.locator("#scenario").select_option("sql")
            guest.get_by_role("button", name="Send proposal").click()
            expect(guest.get_by_role("status")).to_contain_text("Proposal pending")
            self.click("Refresh proposal")
            self.click("Approve")
            expect(self.page.locator("#approved-link")).to_have_attribute("href", "/sql-lab?challenge=1")
            guest.get_by_role("button", name="Refresh status").click()
            expect(guest.get_by_role("status")).to_contain_text("Proposal approved")
            self.assertEqual(guest.locator("#approved-link").count(), 0)

    def test_bronze_dashboard_clears_totals_when_range_fails(self):
        from contextlib import closing
        from datetime import datetime, timezone
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from pipeline.bronze import archive
        from pipeline.synthetic import open_stream, produce

        temp = Path(self.enterContext(TemporaryDirectory()))
        source = temp / "events.sqlite3"
        with closing(open_stream(source)) as db:
            produce(db, 6)
            with db:
                db.execute("UPDATE events SET occurred_at='2026-01-06T11:00:00.000+00:00' WHERE sequence<=3")
                db.execute("UPDATE events SET occurred_at='2026-01-06T12:00:00.000+00:00' WHERE sequence>3")
        for hour in (11, 12):
            archive(source, temp, f"2026-01-06T{hour}:00Z", now=datetime(2026, 1, 6, 13, tzinfo=timezone.utc))
        self.server.bronze_root = temp
        self.addCleanup(delattr, self.server, "bronze_root")
        for width in (320, 503, 1366):
            self.page.set_viewport_size({"width": width, "height": 900})
            self.page.goto(self.url + "/bronze")
            expect(self.page.locator("#archive-picker")).to_be_visible()
            self.page.locator("#archive-range").select_option("0")
            expect(self.page.locator("#start-hour")).to_have_value("11:00")
            expect(self.page.locator("#end-hour")).to_have_value("13:00")
            expect(self.page.locator("#totals")).to_be_hidden()
            self.click("Verify and report")
            expect(self.page.locator("#revenue")).to_have_text("$7.98")
            self.page.locator("#start-date").fill("2026-01-06")
            self.page.locator("#end-date").fill("2026-01-06")
            self.page.locator("#start-hour").select_option("11:00")
            for field in ("#start-date", "#end-date", "#start-hour", "#end-hour"):
                self.assertGreater(self.page.locator(field).bounding_box()["width"], 90)
            choices = self.page.locator("#end-hour option")
            expect(choices).to_have_count(25)
            self.assertNotIn("09:41", choices.evaluate_all("options => options.map(option => option.value)"))
            self.page.locator("#end-hour").select_option("11:00")
            self.click("Verify and report")
            expect(self.page.get_by_role("status")).to_contain_text("after the start")
            self.page.locator("#end-hour").select_option("13:00")
            self.click("Verify and report")
            expect(self.page.locator("#events")).to_have_text("6")
            expect(self.page.locator("#revenue")).to_have_text("$7.98")
            with self.page.expect_download() as exported:
                self.page.get_by_role("button", name="Download verified CSV").click()
            export = exported.value
            self.assertEqual(export.suggested_filename, "bronze-kpis.csv")
            self.assertIn(",6,2,2,798", export.path().read_text())
            missing = self.page.request.get(self.url + "/api/bronze.csv?start=2026-01-06T11:00Z&end=2026-01-06T14:00Z")
            self.assertEqual(missing.status, 409)
            self.assertNotIn("revenue_cents", missing.json())
            self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
            self.page.locator("#end-hour").select_option("14:00")
            expect(self.page.locator("#totals")).to_be_hidden()
            self.click("Verify and report")
            expect(self.page.get_by_role("status")).to_contain_text("Missing partition at 2026-01-06T13:00Z")
            expect(self.page.locator("#revenue")).to_have_text("")
            expect(self.page.locator("#totals")).to_be_hidden()

        self.page.locator("#end-hour").select_option("13:00")
        self.click("Verify and report")
        expect(self.page.locator("#totals")).to_be_visible()
        first_hour = sorted(temp.rglob("events.parquet"))[0]
        with first_hour.open("ab") as parquet:
            parquet.write(b"corruption after report verification")
        with self.page.expect_response(
            lambda response: "/api/bronze.csv?" in response.url and response.status == 409
        ):
            self.click("Download verified CSV")
        expect(self.page.get_by_role("status")).to_contain_text(
            "CSV blocked. Parquet checksum mismatch at 2026-01-06T11:00Z"
        )
        expect(self.page.locator("#totals")).to_be_hidden()
        expect(self.page.get_by_role("button", name="Download verified CSV")).to_be_hidden()

    def test_bronze_last_seven_days_uses_closed_utc_hours(self):
        from datetime import datetime, timezone

        context = self.browser.new_context(timezone_id="Europe/Istanbul")
        self.addCleanup(context.close)
        page = context.new_page()
        page.clock.set_fixed_time(datetime(2026, 12, 16, 6, 47, tzinfo=timezone.utc))
        page.goto(self.url + "/bronze")
        expect(page.locator("#start-date")).to_have_value("2026-12-09")
        expect(page.locator("#end-date")).to_have_value("2026-12-16")
        expect(page.locator("#start-hour")).to_have_value("06:00")
        expect(page.locator("#end-hour")).to_have_value("06:00")
        page.locator("#end-hour").select_option("04:00")
        page.clock.set_fixed_time(datetime(2026, 12, 16, 7, 3, tzinfo=timezone.utc))
        page.get_by_role("button", name="Last 7 days").click()
        expect(page.locator("#start-hour")).to_have_value("07:00")
        expect(page.locator("#end-hour")).to_have_value("07:00")
        expect(page.locator("#totals")).to_be_hidden()
