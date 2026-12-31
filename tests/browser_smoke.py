"""Browser checks for the six local Data Odyssey missions."""

import re
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from tests.design_smoke import EVERY_STATE, LOOK_AT, STRETCH
from tests.language_support import LANGUAGES, speak, untranslated
from web.server import MISSIONS, PUBLIC, GuestHandler, Handler, Studio

ROUTES = tuple(MISSIONS.values())
VIEWPORTS = (320, 390, 768, 1366)
# The words of the picture now, and those that it has to say about a choice.
SAYS = """async ([scene, state, closed]) => {
  const {scenes} = await import('/scenes-learn.js'), {say} = await import('/studio-state.js'), picture = document.querySelector('.sc-pic');
  const small = picture.viewBox.baseVal.width < 480, view = {open: !closed, answer: null, width: small ? 330 : 640, small, playing: false};
  const {label} = scenes[scene].draw({...scenes[scene].start, ...state}, view);
  return [picture.getAttribute('aria-label'), say(closed && scenes[scene].covered || label)];
}"""


class QuietHandler(Handler):
    def log_message(self, format_string, *args):
        pass


class BrowserSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = Studio(("127.0.0.1", 0), QuietHandler)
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

    def begin(self, route):
        """Open a mission and its picture. The choices open together with it."""
        self.page.emulate_media(reduced_motion="reduce")
        self.open(route)
        self.page.locator(".sc-skip").click()
        expect(self.page.locator("main form")).to_be_visible()

    def choose(self, **choice):
        for name, value in choice.items():
            field = self.page.locator(f"main form [name={name}]")
            if field.count() == 1:
                field.select_option(value)
            else:
                self.page.locator(f"main form [name={name}][value={value}]").check()

    def chosen(self):
        return self.page.locator("main form").evaluate("form => Object.fromEntries(new FormData(form))")

    def assert_only_this_run(self):
        """Besides the moments of its run the picture offers nothing. Another choice needs another run."""
        expect(self.page.locator(".sc-tools button:not(.sc-play)")).to_have_count(0)

    def assert_drawn(self, scene, state, *, closed=False):
        now, meant = self.page.evaluate(SAYS, [scene, state, closed])
        self.assertEqual(now, meant)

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

    def test_six_missions_ask_first_in_each_language_at_four_widths(self):
        """The same rules as for the stops of the public site. The choices and the report wait for the guess as well."""
        page, english = self.page, set()
        page.emulate_media(reduced_motion="reduce")
        for route in ROUTES:
            self.open(route)
            expect(page.locator(".sc-pic")).to_be_visible()
            page.evaluate(STRETCH)
            for state in ("asks", "answered", "asks again"):
                opened = state == "answered"
                if state != "asks":
                    page.locator(".sc-choice" if opened else ".sc-skip").last.click()
                for language in LANGUAGES:
                    speak(page, language)
                    with self.subTest(route=route, state=state, language=language):
                        expect(page.locator("html")).to_have_attribute("lang", language)
                        self.assertEqual(page.locator("[data-copy]").evaluate_all("nodes => nodes.filter(node => !node.textContent.trim()).length"), 0)
                        self.assertEqual(untranslated(page, english), [])
                        for part in ("main form", "main .report", ".st-idea"):
                            self.assertEqual(page.locator(part).is_visible(), opened, part)
                        self.assertEqual(page.locator("#covered").is_visible(), not opened)
                        self.assertEqual(page.locator("[data-report]:visible").count(), 0)
                    for width in VIEWPORTS:
                        page.set_viewport_size({"width": width, "height": 900})
                        page.wait_for_function("""width => innerWidth === width
                          && (document.querySelector('.sc-pic').viewBox.baseVal.width < 480) === (width < 480)""", arg=width)
                        with self.subTest(route=route, state=state, language=language, width=width):
                            self.assertEqual(page.evaluate(LOOK_AT, opened), [])

    def test_a_run_moves_the_picture(self):
        """A new choice takes the picture back to its beginning. Only the run shows what happens, and an answer returns to its question."""
        page, waits = self.page, "Your choice is set. Run it, and the picture shows what happens."
        response = {"workers": "3", "routing": "skewed", "policy": "quarantine", "restore": "optimistic"}
        for route, scene, choice, case, begins, ends, asked in (
            ("/traffic", "traffic", {"workers": "2", "routing": "balanced"}, "2 workers · balanced", {"second": 0}, {"second": 12},
             {"workers": "4", "routing": "skewed"}),
            ("/recovery", "tape", {"restore": "beginning"}, "beginning", {"step": 0}, {"step": 5}, {"restore": "optimistic"}),
            ("/revenue", "drawers", {"archive": "mismatch"}, "mismatch · audit", None, {}, {"archive": "available"}),
            ("/incident", "lamps", response, " · ".join(["3 workers", *list(response.values())[1:]]), {"waits": True}, {"lamp": 4},
             {"workers": "2", "routing": "balanced", "policy": "discard", "restore": "committed"}),
        ):
            with self.subTest(route=route):
                self.begin(route)
                self.assertEqual(self.chosen(), asked)
                self.choose(**choice)
                expect(page.locator(".sc-say")).to_have_text(waits)
                self.assert_drawn(scene, {"case": case, **(begins or {})}, closed=begins is None)
                expect(page.locator(".sc-tools")).to_be_hidden()
                page.locator("main form button").first.click()
                expect(page.locator("[data-report]:visible").first).to_be_visible()
                self.assert_only_this_run()
                self.assert_drawn(scene, {"case": case, **ends})
                expect(page.locator(".sc-say")).not_to_contain_text(waits)
                expect(page.locator(".sc-pic")).to_be_in_viewport(ratio=.95)  # On this phone the button stands far below it.
                page.locator(".sc-choice").first.click()
                self.assertEqual(self.chosen(), asked)
                expect(page.locator("[data-report]:visible")).to_have_count(0)
                page.locator("main form button").first.click()
                expect(page.locator("[data-report]:visible").first).to_be_visible()
                self.choose(**choice)
                expect(page.locator("[data-report]:visible")).to_have_count(0)  # It told about the choice before.
                page.locator(".sc-choice").last.click()
                expect(page.locator(".sc-say")).not_to_contain_text(waits)
                self.assertEqual(self.chosen(), asked)
                # An answer is about the question again. The report of the last run goes away, also if no field changes.
                page.locator("main form button").last.click()
                expect(page.locator("[data-report]:visible").first).to_be_visible()
                page.locator(".sc-choice").last.click()
                expect(page.locator("[data-report]:visible")).to_have_count(0)

    def test_the_picture_shows_what_a_decision_does(self):
        """The picture counts what the learner has ticked, also if that is wrong."""
        page, waits = self.page, "Your choice is set. Run it, and the picture shows what happens."
        self.begin("/")
        self.assert_only_this_run()
        boxes, picture, said = page.get_by_role("checkbox"), page.locator(".sc-pic"), page.locator(".sc-say")
        for ticked, words in (((0, 1, 2), "A counts twice"), ((0, 2), "A counts twice and B is missing"), ((1,), "A is missing"),
                              ((), "No delivery counts"), ((0,), "B is missing"), ((2,), "B is missing"), ((1, 2), "One delivery for each ID"), ((0, 1), "One delivery for each ID")):
            with self.subTest(ticked=ticked):
                for index, box in enumerate(boxes.all()):
                    box.set_checked(index in ticked)
                expect(said).to_have_text(waits)
                expect(picture).to_have_attribute("aria-label", re.compile("0 of 3 deliveries have arrived"))
                expect(page.locator("#totals")).to_be_hidden()
                self.click("Check with SQL")
                expect(page.locator("#totals")).to_be_visible()
                self.assert_only_this_run()
                expect(said).to_contain_text(words)
                names, total = ", ".join("ABA"[index] for index in ticked) or "nothing", page.locator("#selected-value").inner_text()
                expect(picture).to_have_attribute("aria-label", re.compile(re.escape(f"Your choice: {names}. 3 of 3 deliveries have arrived. The report shows {total}.")))
                expect(page.locator("#feedback")).to_have_attribute("data-outcome", "correct" if words.startswith("One") else "retry")
        # The answer to the question stops at its gate. The other gates are the task, and only the run opens them.
        self.begin("/packets")
        gate = page.locator(".sc-tools input")
        expect(gate).to_have_value("2")
        expect(gate).to_have_attribute("max", "2")
        expect(said).to_contain_text("Now you choose")
        for line in ("Line 1", "Line 4"):
            page.get_by_role("checkbox", name=line, exact=True).check()
            expect(said).to_have_text(waits)
            self.assert_drawn("packets", {"gate": 2})
            self.click("Run validation")
            self.assert_only_this_run()
            expect(gate).to_have_value("6")
            expect(page.locator("#decisions li").filter(has_text="Your choice differs")).to_have_count(1 if line == "Line 1" else 0)

    def test_an_answer_brings_the_picture_into_view(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 700})
        page.emulate_media(reduced_motion="reduce")
        for route in ROUTES:
            with self.subTest(route=route):
                self.open(route)
                expect(page.locator(".sc-pic")).to_be_visible()
                page.evaluate("document.querySelector('.sc-skip').scrollIntoView({block: 'end', behavior: 'instant'})")
                expect(page.locator(".sc-pic")).not_to_be_in_viewport(ratio=.5)
                page.locator(".sc-choice").last.click()
                expect(page.locator(".sc-pic")).to_be_in_viewport(ratio=.98)

    def test_an_answer_in_another_tab_keeps_the_question_here(self):
        context = self.browser.new_context()
        self.addCleanup(context.close)
        page, other = context.new_page(), context.new_page()
        for tab in (page, other):
            tab.goto(self.url + "/recovery")
            expect(tab.locator(".sc-pic")).to_be_visible()
        other.locator(".sc-choice").last.click()
        expect(other.locator(".st-idea")).to_be_visible()
        expect(page.locator(".st-count span")).to_have_text("1 / 17")  # The news has arrived.
        expect(page.locator(".st-idea")).to_have_count(0)
        expect(page.locator("main form")).to_be_hidden()

    def test_the_page_stays_where_the_learner_is(self):
        page = self.page
        page.set_viewport_size({"width": 1280, "height": 800})
        self.begin("/traffic")
        top = "document.querySelector('#workers').getBoundingClientRect().top"
        self.click("Run simulation")
        expect(page.locator("#trace")).to_be_visible()
        page.evaluate(f"scrollBy(0, {top} - 60)")
        for workers in ("1", "3"):
            self.choose(workers=workers)
            self.assertAlmostEqual(page.evaluate(top), 60, delta=2)
        self.click("Run simulation")
        expect(page.locator("#trace")).to_be_visible()
        # A picture that ends must not pull the page back to the answer that somebody has clicked.
        page.set_viewport_size({"width": 390, "height": 800})
        page.emulate_media(reduced_motion="no-preference")
        page.clock.install()
        self.open("/recovery")
        page.locator(".sc-skip").click()
        expect(page.locator(".sc-say")).to_have_text("Watch what happens …")
        page.evaluate("document.querySelector('main form').scrollIntoView({behavior: 'instant'})")
        page.clock.run_for(5000)
        expect(page.locator(".sc-say")).to_contain_text("sale 4 is skipped")
        # The sentence above has got longer. Not every browser takes that into account.
        self.assertAlmostEqual(page.evaluate("document.querySelector('main form').getBoundingClientRect().top"), 0, delta=120)

    def test_a_picture_without_a_slider_never_stays_half_done(self):
        page = self.page
        page.clock.install()
        self.open("/incident")
        page.locator(".sc-choice").nth(1).click()
        page.clock.run_for(500)
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Packet count: not checked yet"))
        page.evaluate("Object.defineProperty(document, 'hidden', {value: true}); document.dispatchEvent(new Event('visibilitychange'))")
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Packet count: fails, Replay: passes, Revenue match: passes"))

    def test_a_high_contrast_theme_shows_the_chart(self):
        self.page.emulate_media(forced_colors="active")
        self.begin("/traffic")
        self.click("Run simulation")
        expect(self.page.locator("#trace")).to_be_visible()
        seen = self.page.evaluate("""() => { const look = (part, name) => getComputedStyle(document.querySelector(part))[name];
          return [look('.trace-tick i', 'backgroundColor') !== look('body', 'backgroundColor'), look('.trace [aria-pressed=true]', 'outlineStyle'), look('.trace [aria-pressed=false]', 'outlineStyle')]; }""")
        self.assertEqual(seen, [True, "solid", "none"])

    def test_the_chart_and_the_picture_stand_at_the_same_second(self):
        page = self.page
        page.clock.install()  # The picture plays for four seconds. The test moves the clock itself.
        self.open("/traffic")
        page.locator(".sc-skip").click()
        self.choose(workers="2", routing="balanced")
        self.click("Run simulation")
        expect(page.locator("#trace")).to_be_visible()
        moments = """() => [Number(document.querySelector('.sc-tools input').value), Number(document.querySelector('#trace [aria-pressed=true]').dataset.second),
          document.querySelector('#tick-summary').getAttribute('aria-live')]"""
        for second in range(1, 13):
            self.assertEqual(page.evaluate(moments), [second, second, "polite" if second == 12 else "off"])
            page.clock.run_for(380)
        page.get_by_role("button", name="Second 6: 240 arrived, 180 processed, 360 waiting.").click()
        self.assertEqual(page.evaluate(moments), [6, 6, "polite"])
        page.locator(".sc-tools input").fill("8")
        self.assertEqual(page.evaluate(moments), [8, 8, "polite"])
        expect(page.locator("#tick-summary")).to_have_text("Second 8: 40 arrived, 180 processed, 80 waiting.")

    def test_a_late_or_failed_run_leaves_no_report(self):
        page, held = self.page, []
        self.begin("/traffic")
        page.route("**/api/traffic?*", lambda route: held.append(route))
        for leave in (".sc-skip", ".sc-choice"):  # Somebody asks again, or answers, while the run is on its way.
            self.choose(workers="1")
            self.click("Run simulation")
            expect(page.locator("#feedback")).to_have_text("Running simulation…")
            page.locator(leave).first.click()
            with page.expect_response("**/api/traffic?*"):
                held.pop().continue_()
            page.wait_for_timeout(80)
            if leave == ".sc-skip":
                expect(page.locator("main form")).to_be_hidden()
                page.locator(leave).click()
            self.assertEqual(self.chosen(), {"workers": "4", "routing": "skewed"})
            expect(page.locator("#feedback")).to_have_text("Run the simulation to compare lag and cost.")
            expect(page.locator("#measures")).to_be_hidden()
        page.unroute("**/api/traffic?*")
        page.route("**/api/traffic?*", lambda route: route.fulfill(status=503))
        self.choose(workers="2")
        run = page.get_by_role("button", name="Run simulation")
        run.press("Enter")
        expect(page.locator("#feedback")).to_contain_text("Could not run the simulation")
        expect(page.locator("#feedback")).to_have_attribute("data-outcome", "error")
        expect(run).to_be_focused()
        self.assert_drawn("traffic", {"case": "2 workers · skewed", "second": 0})

    def test_a_mission_works_without_its_picture(self):
        page = self.page
        page.route("**/mission-fixtures.js", lambda route: route.abort())
        self.open("/traffic")
        expect(page.locator(".st-scene")).to_have_text("The picture did not load. The mission works without it.")
        self.choose(workers="2", routing="balanced")
        self.click("Run simulation")
        expect(page.locator("#drain")).to_have_text("9 s")
        page.locator("#trace button").nth(5).click()
        expect(page.locator("#tick-summary")).to_contain_text("360 waiting")
        speak(page, "de")
        expect(page.locator(".st-scene")).to_have_text("Das Bild wurde nicht geladen. Die Mission funktioniert auch ohne.")
        page.route("**/fixtures/packets", lambda route: route.fulfill(status=503))
        self.open("/packets")
        expect(page.locator("#feedback")).to_contain_text("Die Pakete konnten nicht geladen werden")
        expect(page.locator("main form button")).to_be_disabled()

    def test_every_choice_has_room_in_the_picture(self):
        self.page.set_viewport_size({"width": 1280, "height": 1300})
        self.page.emulate_media(reduced_motion="reduce")
        self.open("/incident")
        self.page.evaluate(STRETCH)
        source = Path(__file__).with_name("scene-states.mjs").read_text(encoding="utf-8")
        result = self.page.evaluate(EVERY_STATE, {"source": source, "only": ["traffic", "tape", "drawers", "lamps", "packets", "receipts"], "local": True})
        self.assertGreater(result["drawn"], 700)
        self.assertEqual(result["found"], [])

    def test_the_local_studio_has_a_map_of_its_own(self):
        page = self.page
        page.emulate_media(reduced_motion="reduce")
        for route in ("/", "/streaming", "/operations", "/traffic"):
            with self.subTest(route=route):
                page.goto(self.url + route)
                page.locator(".st-links").get_by_role("link", name="Map", exact=True).click()
                expect(page).to_have_url(self.url + "/map")
                expect(page.locator("#units a.stop")).to_have_count(40)
                expect(page.locator(".st-links [aria-current=page]")).to_have_text("Map")
                # Only the stops of this Studio count here. The browser keeps another progress for the public site.
                expect(page.locator(".st-count span")).to_have_text("0 / 17")
                expect(page.locator("#units a.stop small").filter(has_text="↗")).to_have_count(23)
                expect(page.locator("#start")).to_have_text("Go on: Corrupted Packets →")
        for mission, route in MISSIONS.items():
            page.goto(self.url + "/map")
            page.locator(f'[data-stop="mission-{mission}"]').click()
            expect(page.locator(".mission-nav a[aria-current=page]")).to_have_attribute("href", route)
            expect(page.locator(".st-links [aria-current=page]")).to_have_text("Missions")
        page.goto(self.url + "/traffic")
        page.locator(".sc-choice").first.click()
        page.locator(".st-path").get_by_role("link", name="Move").click()
        expect(page).to_have_url(self.url + "/map#move")
        expect(page.locator('[data-stop="mission-traffic"]')).to_have_attribute("data-state", "done")
        expect(page.locator(".st-count span")).to_have_text("1 / 17")

    def test_purchase_counts_distinct_ids_with_equal_amount(self):
        self.begin("/")
        checks = self.page.get_by_role("checkbox")
        checks.nth(0).check()
        checks.nth(1).check()
        self.click("Check with SQL")
        expect(self.page.locator("#verified-value")).to_have_text("$9.98")
        expect(self.page.locator("#sales-value")).to_have_text("2")

    def test_traffic_gate_rejects_over_budget(self):
        self.begin("/traffic")
        self.page.locator("#routing").select_option("balanced")
        self.page.locator("#workers").select_option("4")
        self.click("Run simulation")
        expect(self.page.get_by_role("status")).to_contain_text("Cost target missed")
        self.page.locator("#workers").select_option("2")
        self.click("Run simulation")
        expect(self.page.locator("#drain")).to_have_text("9 s")
        expect(self.page.get_by_role("status")).to_contain_text("Recovery and cost targets met")

    def test_malformed_packets_reach_quarantine(self):
        self.begin("/packets")
        for line in ("Line 1", "Line 4"):
            self.page.get_by_role("checkbox", name=line, exact=True).check()
        self.click("Run validation")
        expect(self.page.locator("#accepted")).to_have_text("2")
        expect(self.page.locator("#quarantined")).to_have_text("5")
        expect(self.page.locator("#decisions")).to_contain_text("Duplicate field name.")

    def test_checkpoint_gap_blocks_revenue_before_safe_replay(self):
        self.begin("/recovery")
        self.page.locator("input[value=optimistic]").check()
        self.click("Restart and verify")
        expect(self.page.locator("#revenue")).to_have_text("Blocked")
        expect(self.page.locator("[data-missing=true]")).to_contain_text("sale-104")
        self.page.locator("input[value=committed]").check()
        self.click("Restart and verify")
        expect(self.page.locator("#replayed")).to_have_text("1")
        expect(self.page.locator("#revenue")).to_have_text("$20.95")

    def test_source_digest_blocks_an_equal_total_from_altered_rows(self):
        self.begin("/revenue")
        self.page.locator("#archive").select_option("mismatch")
        self.click("Backfill verified rows")
        expect(self.page.locator("#amount")).to_have_text("Blocked")
        expect(self.page.get_by_role("status")).to_contain_text("Archive records differ")
        self.page.locator("#archive").select_option("available")
        self.click("Backfill verified rows")
        expect(self.page.locator("#amount")).to_have_text("$16.96")
        expect(self.page.locator("#restored-count")).to_have_text("2")

    def test_incident_withholds_then_releases_after_all_four_gates(self):
        self.begin("/incident")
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
        guest_server = self.enterContext(Studio(("127.0.0.1", 0), GuestHandler))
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
