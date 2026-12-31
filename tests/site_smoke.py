"""Exercise the public site under its project path, with and without a network."""

import re
import tempfile
import threading
import time
import unittest
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from cluster.acceptance import CHECKS as CLUSTER_CHECKS
from ingestion.acceptance import CHECKS as INGESTION_CHECKS
from release.acceptance import CHECKS as RELEASE_CHECKS
from scripts.build_site import build
from scripts.site_look import LOOK
from tests.language_support import speak, untranslated
from tests.workspace_support import ROOT, WIDE_TEXT
from metrics.acceptance import CHECKS as METRICS_CHECKS
from warehouse.acceptance import CHECKS as WAREHOUSE_CHECKS
from warehouse.lab import questions
from workspace_runner.acceptance import CHECKS

SLUG = "data-engineering-studio"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format_string, *args):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # The browser opens many connections at once. A short queue resets some of them.


class SiteSmoke(unittest.TestCase):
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
        cls.url = f"http://127.0.0.1:{server.server_port}/{SLUG}/"
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def leave(self, page, stop):
        """Go from the map on the homepage to a stop, as a learner does."""
        page.locator(f'#units a[data-stop="{stop}"]').click()

    def test_interview_center(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + "interview.html")
        expect(page.locator("#topics input")).to_have_count(13)
        expect(page.locator("#times button")).to_have_count(5)
        page.click('#times button[value="90"]')
        page.select_option("#format", "talk")
        page.click("#start")
        expect(page.locator("#position")).to_contain_text("of 13")
        page.fill("#answer", "First I check the failure because recovery matters.")
        page.click("#probe")
        expect(page.locator("#follow")).to_be_visible()
        page.fill("#response", "Verify by replay.")
        page.click("#draw")
        expect(page.frame_locator("#frames iframe").locator("body")).to_be_visible()
        page.click("#hideLab")
        page.click("#next")
        page.click("#back")
        expect(page.locator("#response")).to_have_value("Verify by replay.")
        page.on("dialog", lambda d: d.accept())
        page.click("#finish")
        expect(page.locator(".scores > div")).to_have_count(7)
        page.reload()
        page.click("#trend button")
        expect(page.locator("#results")).to_contain_text("Day 7")
        page.click("#again")
        page.click("#focus")
        for topic in ("Scala", "Terraform", "CI/CD", "SQL"):
            page.locator(f'#topics input[value="{topic}"]').click()
        page.click("#start")
        page.fill("#code", "SELECT player, SUM(points) AS total FROM events "
                  "WHERE points > 0 GROUP BY player ORDER BY player")
        page.click("#execute")
        expect(page.locator("#output")).to_contain_text("sample passed", timeout=30000)
        page.click("#next")
        expect(page.locator("#results")).to_contain_text("DuckDB WASM")
        page.click("#clear")
        expect(page.locator("#trend button")).to_have_count(0)
        page.clock.install()
        page.click('#times button[value="15"]')
        page.click("#start")
        page.clock.fast_forward(901000)
        expect(page.locator("#results")).to_contain_text("Time expired")
        self.assertEqual(errors, [])

    def test_delivery_studio(self):
        page = self.browser.new_page(viewport={"width": 375, "height": 800})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + "delivery.html")
        expect(page.locator("#execute")).to_be_disabled()
        page.select_option("#level", "Advanced")
        expect(page.locator("#code")).to_have_value(re.compile("Future"))
        page.click('[data-mode="tf"]')
        page.fill("#points", "31")
        page.click("#generate")
        expect(page.locator("#code")).to_have_value(re.compile("min_points = 31"))
        page.locator("#states button").nth(2).click()
        expect(page.locator("#state")).to_contain_text("deletion")
        page.select_option("#problem", "gate")
        page.click("#start")
        expect(page.locator("#submit")).to_be_disabled()
        page.select_option("#release-trigger", "pr")
        for _ in range(3):
            page.click("#release-step")
        expect(page.locator("#release-status")).to_contain_text("Pull request checks passed")
        page.click("#release-reset")
        page.select_option("#release-trigger", "main")
        page.select_option("#release-outcome", "fail")
        for _ in range(4):
            page.click("#release-step")
        page.click("#release-approve")
        for _ in range(2):
            page.click("#release-step")
        page.click("#release-rollback")
        expect(page.locator("#release-status")).to_contain_text("Recovery verified")
        expect(page.locator("#listing")).to_contain_text("rolled back")
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        page.click("#present")
        expect(page.locator("#present")).to_have_attribute("aria-pressed", "true")
        self.assertEqual(errors, [])

    def test_notebook_io(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.on('dialog', lambda d: d.accept())
        page.goto(self.url + 'notebook.html')
        page.click('#demo')
        expect(page.locator('.include:checked')).to_have_count(3)
        page.click('#save')
        page.locator('.remove').last.click()
        page.click('#open')
        expect(page.locator('#cells article')).to_have_count(7)
        with page.expect_download() as saving:
            page.click('#export')
        path = saving.value.path()
        page.click('#add')
        page.set_input_files('#file', path)
        expect(page.locator('#cells article')).to_have_count(7)
        expect(page.locator('#cells select').last).to_have_value('sql')
        expect(page.locator('#cells textarea').last).to_have_value('SELECT sum(id) AS total FROM players')
        page.set_input_files('#file', {'name':'bad.ipynb', 'mimeType':'application/json', 'buffer':b'{}'})
        expect(page.locator('#notice')).to_contain_text('Expected a v4')
        expect(page.locator('#cells article')).to_have_count(7)
        page.select_option('#language', 'scala')
        page.click('#begin')
        expect(page.locator('#remaining')).to_contain_text(' s')
        expect(page.locator('#check')).to_be_disabled()
        expect(page.locator('#correct')).to_contain_text('def awards')

    def test_workspace_replay(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + "workspace.html")
        expect(page.locator("#mode")).to_contain_text("starts no container")
        expect(page.locator("#checklist li")).to_have_count(len(CHECKS))
        for control in page.locator(".local").all():
            expect(control).to_be_hidden()
        page.click("#present")
        expect(page.locator("#mode")).to_be_visible()
        page.click("#present")
        reader = page.locator("[data-step=reader]")
        page.check("#interrupt")
        page.click("#run")
        expect(page.locator("#status")).to_contain_text("No snapshot exists yet")
        expect(reader).to_contain_text("No snapshot yet")
        page.uncheck("#interrupt")
        for key, points in (("none", 33), ("player_points", 17), ("event_id", 25)):
            page.select_option("#dedupe_key", key)
            page.press("#run", "Enter")
            expect(page.locator("#totals tr").last).to_contain_text(str(points))
            expect(page.locator("#verdict")).to_contain_text("✓" if points == 25 else "✗")
        page.select_option("#seed", "7")
        page.select_option("#partitions", "1")
        page.click("#run")
        expect(page.locator("#compare")).to_contain_text("The sorted digest matches")
        # Cancelling a run with another policy must leave the published result alone.
        page.select_option("#dedupe_key", "none")
        page.check("#interrupt")
        page.click("#run")
        expect(page.locator("#status")).to_contain_text("Readers still see the previous snapshot")
        expect(page.locator("[data-step=commit]")).to_have_attribute("data-state", "stopped")
        expect(reader).to_contain_text("25 points")
        expect(page.locator("#verdict")).to_contain_text("✓")
        expect(page.locator("#source")).to_contain_text('"cancelled"')
        page.select_option("#file", "fixtures/rewards/main.py")
        expect(page.locator("#source")).to_contain_text("def compact")
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
        self.assertEqual(errors, [])

    def test_ingestion_replay(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + "ingestion.html")
        expect(page.locator("#mode")).to_contain_text("starts no container")
        expect(page.locator("#checklist li")).to_have_count(len(INGESTION_CHECKS))
        expect(page.locator("#merge")).to_be_disabled()
        page.select_option("[name=prediction]", "exact")
        page.press("#run", "Enter")
        told, step = page.locator("#told"), page.locator("#step")
        expect(told).to_contain_text("Worker 1 starts")
        expect(step).to_be_focused()
        for key in ("ArrowRight", "ArrowRight", "ArrowLeft"):
            page.keyboard.press(key)
        expect(told).to_contain_text("HTTP 429 and asks the worker to wait 1 s")
        page.evaluate("document.activeElement.blur()")
        while "What if the worker dies now?" not in told.inner_text():
            page.keyboard.press("ArrowRight")
        expect(page.locator("#result")).to_be_hidden()
        page.click("#next")
        expect(told).to_contain_text("The worker is killed. The page stays saved")
        expect(page.locator("#feed .stored")).to_have_count(4)
        page.click("#end")
        expect(step).to_be_focused()
        expect(page.locator("#verdict")).to_have_text("✓ Every award exactly once. You predicted this.")
        expect(page.locator("#map .now")).to_contain_text("killed here")
        expect(page.locator("#changed")).to_be_hidden()
        for order, key, verdict in (("before_data", "event_id", "An award is missing"),
                                    ("after_data", "player_points", "An award is missing"),
                                    ("after_data", "none", "An award counts more than once"),
                                    ("before_data", "none", "One award is missing and another counts")):
            page.select_option("[name=save_cursor]", order)
            page.select_option("[name=dedupe_key]", key)
            page.click("#run")
            page.click("#end")
            expect(page.locator("#verdict")).to_contain_text("✗ " + verdict)
        expect(page.locator("#feed .missing")).to_have_count(1)
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
        self.assertEqual(errors, [])

    def test_interview_tells_wrong_sql_from_a_missing_engine(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url + "interview.html")
        assess = """sql => import('./interview-code.js').then(({assess}) => assess('SQL', sql, false))"""
        wrong = page.evaluate(assess, "SELECT player,\n  important\nFROM events")
        self.assertIs(wrong["passed"], False)  # The name of the column holds the word import.
        self.assertIn('"important" not found', wrong["output"])
        self.assertIn("LINE 2:", wrong["output"])
        crash = """async () => {
            const start = Worker.prototype.postMessage;
            Worker.prototype.postMessage = function (...message) {
                // The engine has loaded. Its worker dies with the query, as it does without memory.
                if (JSON.stringify(message[0].data ?? '').includes('LIMIT 1001')) this.onerror(new ErrorEvent('error'));
                else start.apply(this, message);
            };
            const answer = await import('./interview-code.js').then(({assess}) => assess('SQL', 'SELECT 1', false));
            Worker.prototype.postMessage = start;
            return answer;
        }"""
        crashed = page.evaluate(crash)
        self.assertEqual((crashed["passed"], crashed["output"]), (False, "DuckDB stopped unexpectedly."))
        page.clock.install()
        page.route("**/duckdb-eh.wasm", lambda route: route.abort())
        with page.expect_event("requestfailed"):
            page.evaluate(f"window.answer = ({assess})('SELECT 1'); 0")
        page.clock.fast_forward(31_000)
        missing = page.evaluate("window.answer")
        self.assertEqual((missing["passed"], missing["output"][:22]), (None, "DuckDB failed to load."))

    def test_a_slow_download_of_the_engine_is_no_failure(self):
        go, copy = threading.Semaphore(0), QuietHandler.copyfile
        third = (ROOT / "site/vendor/duckdb-eh.wasm").stat().st_size // 3 + 1

        def slowly(handler, source, target):
            if not handler.path.endswith("duckdb-eh.wasm"):
                return copy(handler, source, target)
            content = source.read()
            for start in range(0, len(content), third):
                go.acquire(timeout=30)
                time.sleep(0.05)  # DuckDB reports a part only if it comes at least 20 ms after the one before.
                target.write(content[start:start + third])

        self.enterContext(patch.object(QuietHandler, "copyfile", slowly))
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.add_init_script("""{
            const Original = Worker;
            window.loaded = 0;
            window.Worker = class extends Original {
                constructor(...options) {
                    super(...options);
                    this.addEventListener('message', ({data}) => { window.loaded = data.data?.bytesLoaded ?? loaded; });
                }
            };
        }""")
        page.clock.install()
        page.goto(self.url + "ingestion.html")
        page.click("#run")
        with page.expect_request("**/duckdb-eh.wasm"):
            page.click("#merge")
        for start in range(0, 3 * third, third):  # One minute in all, but never 30 seconds without a new part.
            page.clock.fast_forward(20_000)
            go.release()
            # A late message about the part before does not count, or the clock would jump twice for one part.
            page.wait_for_function("start => loaded > start", arg=start, timeout=10_000)
        expect(page.locator("#merged")).to_have_text("✓ 4 pages gave A, B and C, each once.", timeout=30_000)

    def test_ingestion_merge_runs_in_the_browser(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url + "ingestion.html")
        page.click("#run")
        merge, merged = page.locator("#merge"), page.locator("#merged")
        merge.focus()
        page.keyboard.press("Enter")
        expect(merged).to_have_text("✓ 4 pages gave A, B and C, each once.", timeout=30_000)
        expect(merge).to_be_focused()
        sql = page.input_value("#sql")
        for old, new, answer in (
                ("WHEN 'event_id' THEN event_id", "WHEN 'event_id' THEN load || ':' || position",
                 "✗ 4 pages gave A ×4, B ×2 and C ×2. The feed holds A, B and C."),
                ("ON CONFLICT (award_key) DO NOTHING\n", "", "violates primary key constraint"),
                ("INSERT INTO award", "INSERT INTO awards", "awards does not exist"),
                ("WHERE load = $load AND", "WHERE load = $loads AND", "Expected 1 parameters, but none were supplied"),
                ("event_id, player, points, event", "event_id, player, points * 2, event",
                 "✗ 4 pages gave A, B and C, but with other values for A, B and C than the feed."),
                ("count(*), sum(points)", "count(*), max(points)",
                 "✗ 4 pages gave A, B and C, each once, but the player totals do not fit.")):
            self.assertEqual(sql.count(old), 1)
            edited = sql.replace(old, new)
            for text in (edited, re.sub(r"--.*|\s+", " ", edited)):  # The second one is a single line.
                page.fill("#sql", text)
                merge.click()
                expect(merged).to_contain_text(answer, timeout=30_000)
        page.click("#reset")
        self.assertEqual(page.input_value("#sql"), sql)
        merge.click()
        page.uncheck("[name=repeated_page]")
        page.click("#run")
        expect(merged).to_have_text("The run above kept 3 pages.")
        page.wait_for_timeout(1500)  # The answer for the earlier pages must not appear here.
        expect(merged).to_have_text("The run above kept 3 pages.")

    def test_warehouse_replay(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + "warehouse.html")
        expect(page.locator("#mode")).to_contain_text("starts no container")
        expect(page.locator("#checklist li")).to_have_count(len(WAREHOUSE_CHECKS))
        expect(page.locator("#ask")).to_be_disabled()
        page.select_option("[name=prediction]", "right")
        page.press("#run", "Enter")
        told, step = page.locator("#told"), page.locator("#step")
        expect(told).to_contain_text("Build 1 reads loads 1 to 4")
        expect(step).to_be_focused()
        for key in ("ArrowRight", "ArrowRight", "ArrowLeft"):
            page.keyboard.press(key)
        expect(told).to_contain_text("The scheduler has skipped loads 5 to 7.")
        expect(page.locator("#loads .skipped")).to_have_count(3)
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("ArrowRight")
        expect(told).to_contain_text("A now counts for Elk, not for Fox.")
        expect(page.locator("#picture .fresh")).to_have_count(3)  # A, B and D. Player 2 is left alone.
        expect(page.locator("#result")).to_be_hidden()
        page.click("#end")
        expect(step).to_be_focused()
        expect(page.locator("#verdict")).to_have_text("✓ Both builds are right. You predicted this.")
        expect(page.locator("#totals tr").last).to_have_text("All teams262626")
        expect(page.locator("#changed")).to_be_hidden()
        expect(page.locator("#source")).to_contain_text("incremental_strategy='replace_players'")
        for awards, versions, verdict, seen in (
                ("merge", "rebuild", "Only the full refresh is right", "C 9"), ("newer", "rebuild", "Only the full refresh is right", "D 4"),
                ("replace_players", "close_current", "Only the full refresh is right", "A 8"),
                ("replace_players", "end_included", "Both builds are wrong", "B 8")):
            page.select_option("[name=awards]", awards)
            page.select_option("[name=versions]", versions)
            page.click("#run")
            expect(page.locator("#source")).to_contain_text("BETWEEN" if versions == "end_included" else "{{", ignore_case=True)
            page.click("#end")
            expect(page.locator("#verdict")).to_contain_text("✗ " + verdict)
            page.click("#back")
            expect(page.locator("#picture .wrong", has_text=seen).first).to_be_visible()
            page.click("#next")
        # Both builds agree, and both are wrong.
        expect(page.locator("#answers tr").nth(1)).to_contain_text("✓ the same rows")
        expect(page.locator("#answers .bad")).to_have_count(6)
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
        self.assertEqual(errors, [])

    def test_warehouse_questions_run_in_the_browser(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url + "warehouse.html")
        page.click("#run")
        ask, answered, found = page.locator("#ask"), page.locator("#answered"), page.locator("#found")
        names = list(questions())

        def answers():
            told = []
            for name in names:
                page.select_option("#question", name)
                ask.click()
                expect(answered).to_have_text(re.compile(r"^(No row|\d+ rows?)\.$"), timeout=30_000)
                told.append(answered.inner_text())
            return told

        self.assertEqual(answers(), ["No row."] * 5 + ["2 rows."])
        expect(found).to_contain_text("ElkOwl8")
        page.select_option("[name=awards]", "merge")
        page.click("#run")
        expect(answered).to_have_text("The tables of the run above are ready.")
        self.assertEqual(answers(), ["3 rows.", "No row.", "No row.", "1 row.", "1 row.", "2 rows."])
        page.select_option("[name=versions]", "close_current")
        page.click("#run")
        page.select_option("#question", names[1])
        ask.focus()
        page.keyboard.press("Enter")
        expect(answered).to_have_text("3 rows.", timeout=30_000)
        expect(ask).to_be_focused()
        expect(found).to_contain_text("2026-01-05 10:01:00")
        page.select_option("#question", names[2])
        expect(found).to_be_empty()
        expect(answered).to_have_text("The tables of the run above are ready.")
        ask.click()
        expect(answered).to_have_text("2 rows.", timeout=30_000)  # Both moves of that day are lost.
        page.select_option("#question", names[1])
        for query, answer in (("-- mine\nSELECT team FROM backfill.dim_player WHERE player = 5;", "2 rows."),
                              ("/* mine */ SELECT ';' AS sign; -- done", "1 row."),
                              ("SELECT nothing FROM refresh.fct_award", 'Referenced column "nothing" not found'),
                              ("/* mine */\nSELECT points,\n  nothing\nFROM refresh.fct_award", "LINE 3:"),
                              ("DROP TABLE refresh.fct_award", "Use one SELECT or WITH statement."),
                              ("SELECT 1; SELECT 2", "Use one SELECT or WITH statement.")):
            page.fill("#sql", query)
            ask.click()
            expect(answered).to_contain_text(answer, timeout=30_000)
        page.click("#reset")
        self.assertEqual(page.input_value("#sql"), questions()[names[1]])
        # The answer for the earlier run must not appear below another one.
        ask.click()
        page.uncheck("[name=late_move]")
        page.click("#run")
        expect(answered).to_have_text("The tables of the run above are ready.")
        page.wait_for_timeout(1500)
        expect(answered).to_have_text("The tables of the run above are ready.")
        expect(found.locator("tr")).to_have_count(0)

    def test_metrics_replay(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + "metrics.html")
        expect(page.locator("#mode")).to_contain_text("starts no container")
        expect(page.locator("#checklist li")).to_have_count(len(METRICS_CHECKS))
        expect(page.locator("#ask")).to_be_disabled()
        page.select_option("[name=prediction]", "right")
        page.press("#run", "Enter")
        told, step = page.locator("#told"), page.locator("#step")
        expect(told).to_contain_text("Build 1 reads loads 1 to 8.")
        expect(step).to_be_focused()
        expect(page.locator("#arrived li")).to_have_count(4)
        for key in ("ArrowRight", "ArrowRight", "ArrowLeft"):
            page.keyboard.press(key)
        expect(told).to_contain_text("In SQL, only new days are added.")
        expect(page.locator("#arrived .refund-in")).to_have_text("Refund R1takes 1 point back from award F")
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowRight")
        expect(told).to_contain_text("the cohort of 4 January has 0 instead of 4 points left from 4 January")
        expect(page.locator("#verdict")).to_have_text("✓ Both reports are right. You predicted this.")
        expect(page.locator("#totals tr").nth(1)).to_have_text("4 January" + "8 points8 per player" * 3)
        expect(page.locator("#sql-report .fresh i")).to_have_text(["new", "new"])  # A colour alone would not say it.
        expect(page.locator("#reports .differs, #reports .wrong")).to_have_count(0)
        expect(page.locator("#changed")).to_be_hidden()
        for day, refunds, export, verdict, sql, file, shown in (
                ("session", "award_day", "replace", "Only SQL is right", 0, 6, "designs/session_day.sql"),
                ("utc", "award_day", "append", "Only SQL is right", 0, 1, "models/metrics/cohort_day.sql"),
                ("utc", "arrival_day", "append", "Both are wrong, and they agree", 2, 2, "designs/arrival_day.sql"),
                ("utc", "join_first", "replace", "Both are wrong, and they agree", 1, 1, "designs/join_first.sql"),
                ("utc", "drop_award", "append", "Both are wrong, and they differ", 5, 3, "designs/drop_award.sql")):
            page.select_option("[name=day]", day)
            page.select_option("[name=refunds]", refunds)
            page.select_option("[name=export]", export)
            page.click("#run")
            expect(page.locator("#file")).to_have_value("project/" + shown)
            page.click("#end")
            expect(page.locator("#verdict")).to_contain_text("✗ " + verdict)
            expect(page.locator("#sql-report .wrong")).to_have_count(sql)
            expect(page.locator("#file-report .wrong")).to_have_count(file)
            expect(page.locator("#answers .bad").first).to_be_visible()
            expect(page.locator("#map .now")).to_have_count(1)
            for _, truth, *reports in (row.locator("th, td").all_text_contents() for row in page.locator("#totals tr").all()[1:]):
                self.assertNotIn("not there" if truth != "not there" else "✗ not there", reports)
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
        self.assertEqual(errors, [])

    def test_cluster_replay(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + "cluster.html")
        expect(page.locator("#mode")).to_contain_text("builds no cluster")
        expect(page.locator("#checklist li")).to_have_count(len(CLUSTER_CHECKS))
        expect(page.locator("#rights .good")).to_have_count(22)
        expect(page.locator("#exact")).to_contain_text("These are 22 rights")
        page.click("#roles [value=admin]")
        expect(page.locator("#role")).to_contain_text("may do everything in every room")
        page.select_option("[name=prediction]", "both")
        page.press("#run", "Enter")
        told, step, verdict = page.locator("#told"), page.locator("#step"), page.locator("#verdict")
        expect(told).to_contain_text("The administrator prepares both environments")
        expect(step).to_be_focused()
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowRight")
        expect(told).to_contain_text("The list held production, but the code says staging. Terraform adds 4 objects and removes 4.")
        expect(page.locator("#command")).to_contain_text("terraform apply -auto-approve")
        expect(page.locator("#said")).to_have_text("Apply complete! Resources: 4 added, 0 changed, 4 destroyed.")
        production = page.locator(".room").first
        expect(production.locator(".things .gone")).to_have_count(5)
        expect(production.locator(".things .gone i").first).to_have_text("✗ gone")  # A colour alone would not say it.
        expect(production.locator(".beads .gone")).to_have_count(2)
        expect(page.locator(".sheet .new")).to_have_count(4)
        page.keyboard.press("ArrowRight")
        expect(verdict).to_have_text("✗ Production is gone. You predicted: Both run.")
        expect(page.locator("#changed")).to_be_hidden()
        for incident, choices, answers, found, shown in (
                ("state", {"state": "own_state"}, 4, "✓ Both environments run side by side", "environments/staging/main.tf"),
                ("theft", {"rights": "edit"}, 4, "✗ Doors of staging have opened", "designs/edit.tf"),
                ("restart", {"ledger": "container", "restart": "computer"}, 3, "✗ Staging shows 17 points instead of 25", "rewards/main.tf"),
                ("teardown", {"teardown": "empty_state"}, 4, "✗ The worker of staging still runs", "designs/local_state.tf")):
            page.select_option("[name=incident]", incident)
            expect(page.locator("[data-decision]:visible")).to_have_count(2 if incident in ("state", "restart") else 1)
            expect(page.locator("[name=prediction] option")).to_have_count(answers)
            for name, value in choices.items():
                page.select_option(f"[name={name}]", value)
            page.click("#run")
            expect(page.locator("#file")).to_have_value("project/" + shown)
            expect(page.locator("#file option").first).to_have_attribute("value", "project/" + shown)
            page.click("#end")
            expect(verdict).to_contain_text(found)
            expect(page.locator("#map .now")).to_have_count(1)
        expect(page.locator("#quote")).to_have_text("Destroy complete! Resources: 0 destroyed.")
        expect(page.locator("#part tr")).to_have_count(6)
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
        self.assertEqual(errors, [])

    def test_an_own_definition_runs_in_the_browser(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url + "metrics.html")
        page.select_option("[name=refunds]", "join_first")
        page.click("#run")
        ask, answered, found = page.locator("#ask"), page.locator("#answered"), page.locator("#found")
        ask.click()
        expect(answered).to_have_text("✗ 1 row is not right yet.", timeout=30_000)
        expect(found.locator("tr")).to_have_count(8)
        # The learner adds the parts up before the join.
        definition = page.input_value("#sql").replace("select event_id, points\n    from refund\n    where state = 'counts'\n)",
                                                      "select event_id, sum(points) as points from refund where state = 'counts' group by event_id)")
        page.fill("#sql", definition + ";")
        ask.focus()
        page.keyboard.press("Enter")
        expect(answered).to_have_text("✓ Every one of the 7 rows is right.", timeout=30_000)
        expect(ask).to_be_focused()
        # Another run gives the box its own tables, but it keeps what somebody has written.
        page.uncheck("[name=late_refund]")
        page.select_option("[name=day]", "session")
        page.click("#run")
        expect(answered).to_have_text("The tables of the run above are ready.")
        expect(found.locator("tr")).to_have_count(0)
        self.assertEqual(page.input_value("#sql"), definition + ";")
        ask.click()
        expect(answered).to_have_text("✓ Every one of the 7 rows is right.", timeout=30_000)
        for query, answer in (("-- mine\nSELECT cohort_day FROM cohort", 'Table with name cohort does not exist'),
                              ("SELECT 1 AS cohort_day, 0 AS day_number", "✗ These columns are missing: players, awards, gross_points, refunded_points, net_points."),
                              ("DROP TABLE refund", "DuckDB stopped")):
            page.fill("#sql", query)
            ask.click()
            expect(answered).to_contain_text(answer, timeout=30_000)
        page.click("#reset")
        self.assertIn("select event_id, points\n", page.input_value("#sql"))
        self.assertNotIn("time zone", page.input_value("#sql"))
        expect(page.locator("#zones")).to_be_visible()

    def release_page(self, width):
        page = self.browser.new_page(viewport={"width": width, "height": 844})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto(self.url + "release.html")
        expect(page.locator("#run")).to_be_enabled(timeout=30_000)
        return page

    def test_release_replay(self):
        page = self.release_page(390)
        expect(page.locator("#mode")).to_contain_text("starts no container")
        expect(page.locator("#checklist li")).to_have_count(len(RELEASE_CHECKS))
        page.select_option("[name=prediction]", "right")
        page.press("#run", "Enter")
        told, step, verdict = page.locator("#told"), page.locator("#step"), page.locator("#verdict")
        expect(told).to_contain_text("The source closes window 1", timeout=30_000)
        expect(step).to_be_focused()
        for key in ("ArrowRight",) * 6 + ("ArrowLeft",):
            page.keyboard.press(key)
        expect(told).to_contain_text("Missing loads: 5, 6, 7.")
        expect(page.locator("#loads .missing")).to_have_count(3)
        expect(page.locator("#work .now")).to_have_text("⊘ refused")
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("ArrowRight")
        expect(told).to_contain_text("The late loads arrive")
        for _ in range(3):
            page.press("#next", "Enter")
        expect(told).to_contain_text("fct_award.jsonl, manifest.json")
        expect(page.locator("#artifacts")).to_contain_text("award D now has 5 points")
        expect(page.locator("#result")).to_be_hidden()
        page.click("#end")
        expect(step).to_be_focused()
        expect(verdict).to_have_text("✓ Readers saw only whole windows: window 1, then window 2, and window 1 again "
                                     "after the restore. You predicted this.")
        expect(page.locator("#map .exact")).to_have_count(1)
        expect(page.locator("#pointer")).to_contain_text("withdrew release 2")
        expect(page.locator("#map")).to_contain_text("Replace one pointer (pointer)")
        shown = page.locator("#shown")
        expect(shown).to_contain_text("Faults: missing_loads, changed_artifact and crash · ")
        for name, choice, seen, told_by in (
                ("window_check", "last_load", "window 2 with gaps", "last_load asked only for load 8"),
                ("artifact_check", "own_manifest", "changed points", "somebody changed both"),
                ("switch", "copy", "a mixture of two releases", "copy replaces one table after another"),
                ("restore", "repeat_build", "window 2 although it was withdrawn", "still holds the later rows")):
            safe = page.input_value(f"[name={name}]")
            page.select_option(f"[name={name}]", choice)
            page.click("#run")
            page.click("#end")
            expect(verdict).to_have_text(
                f"✗ Readers saw {seen}. You predicted: readers always see one whole, right release.")
            for _ in range(int(page.get_attribute("#step", "max")) - 1):
                if told_by in page.inner_text("#told"):
                    break
                page.click("#back")
            expect(told).to_contain_text(told_by)
            expect(page.locator("#shelf .wrong")).to_contain_text("✗")
            page.select_option(f"[name={name}]", safe)
        # The header names the faults of the story. The form may already hold the next ones.
        for name in ("missing_loads", "changed_artifact", "crash"):
            page.uncheck(f"[name={name}]")
        expect(shown).to_contain_text("Faults: missing_loads, changed_artifact and crash · ")
        page.click("#run")
        page.click("#end")
        expect(shown).to_contain_text("Faults: none · ")
        expect(page.locator("#lesson")).to_contain_text("They only had luck")
        # The stories beyond the combinations have no comparison. They do not use the prediction of the form.
        for fault, seen in (("changed_load", "and window 1 again after the restore."),
                            ("changed_previous", "and the program refused to go back to the changed artifact.")):
            page.click(f"[data-fault={fault}]")
            expect(shown).to_contain_text(f"Faults: {fault} · ")
            page.click("#end")
            expect(verdict).to_have_text(re.compile(f"^✓ .*{re.escape(seen)}$"))
            expect(page.locator("#changed")).to_have_text(
                f"The comparison of the designs is left out, because no recorded combination has {fault}.")
            expect(page.locator("#explained")).to_be_hidden()
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)

    def test_release_crash_map(self):
        page = self.release_page(1366)
        pointer, copy = page.locator(".lane").first, page.locator(".lane").last
        kill = page.locator("#kill")
        self.assertNotIn("mix", pointer.inner_text().split("Release window 1")[1])
        self.assertGreater(copy.locator("button.wrong").count(), 10)
        # The first example is a real mixture. Before the first release there is only a part of one.
        expect(kill).to_contain_text("Copied tables, Release window 2: publish")
        expect(kill.locator("tr").nth(1)).to_have_text("the kill✗ a mixture of two releasesrelease 1")
        unfinished = re.compile("only a part of the first release, no release number")
        expect(copy.locator("button.wrong").first).to_have_attribute("aria-label", unfinished)
        parts, mixtures = (copy.locator("button.wrong", has_text=name).count() for name in ("part", "mix"))
        expect(copy).to_contain_text(f"After {parts} of them, readers saw only a part of the first release.")
        expect(copy).to_contain_text(f"After {mixtures}, they saw a mixture of two releases.")
        for lane in (pointer, copy):
            expect(lane).to_contain_text("The successor always finished the command")
        # Every cell says in words what its symbol and its color say.
        for cell in page.locator("button.cell").all():
            self.assertRegex(cell.inner_text(), r"^[○●◐✗]\s+(none|W1|W2|mix|part|cut|other)\s+(–|r\d)$")
        # One stop for each map. The arrow keys move inside, and the story does not move.
        expect(page.locator("#lanes [tabindex='0']")).to_have_count(2)
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("The source closes window 1", timeout=30_000)
        cells = pointer.locator("button.cell")
        cells.first.focus()
        page.keyboard.press("ArrowRight")
        expect(cells.nth(1)).to_be_focused()
        expect(cells.nth(1)).to_have_attribute("aria-pressed", "true")
        expect(page.locator("button.cell[aria-pressed=true]")).to_have_count(1)
        expect(kill).to_contain_text("One pointer, Release window 1: prepare")
        page.keyboard.press("End")
        expect(cells.last).to_be_focused()
        expect(kill).to_contain_text("Withdraw release 5: restore")
        expect(kill).to_contain_text("release 6")
        expect(page.locator("#position")).to_have_text("1 / 16")
        # Whole tables under an old release number are no mixture, but the page does not hide them.
        copy.locator("button.late").last.click()
        expect(kill.locator("tr").nth(1)).to_have_text("the kill◐ window 2release 5")
        late = "The tables are whole, but the pointer does not name their release yet."
        expect(kill).to_contain_text(late)
        expect(copy.locator("button.late").first).to_have_attribute("aria-label", re.compile(late))
        # A repair starts from changed files, so the kill is not to blame.
        pointer.locator("button.wrong").first.click()
        expect(kill).to_contain_text("The kill did not cause what readers saw.")

    def test_release_kill_stays_in_sight(self):
        page = self.release_page(390)
        box = page.get_by_role("region", name="Details of the chosen kill")
        for width, height in ((320, 700), (320, 844), (390, 664), (844, 390), (1366, 650)):
            page.set_viewport_size({"width": width, "height": height})
            for lane in page.locator(".lane").all():
                cells = lane.locator("button.cell").all()
                cells[0].click()
                walk = [("ArrowRight", cell) for cell in cells[1:]] + [("ArrowLeft", cell) for cell in cells[-2::-1]]
                for key, cell in [(None, cells[0]), *walk]:
                    if key:
                        page.keyboard.press(key)
                    chosen, told = cell.bounding_box(), box.bounding_box()
                    where = f"{width}x{height} {key} {cell.get_attribute('title')} {chosen} {told}"
                    self.assertGreaterEqual(chosen["y"], 0, where)
                    self.assertLessEqual(chosen["y"] + chosen["height"], told["y"] + 1, where)
                    self.assertLessEqual(told["y"] + told["height"], height, where)

    def test_release_digests_are_computed_in_the_browser(self):
        page = self.release_page(390)
        judged, digests, edited = page.locator("#judged"), page.locator("#digests"), page.locator("#edited")
        own, ledger = (page.locator("#judges tr").nth(row) for row in (1, 2))
        unchanged = "Nothing has changed. Both checks accept the artifact."
        expect(judged).to_have_text(unchanged, timeout=30_000)
        rows = edited.input_value()
        self.assertEqual(len(rows.splitlines()), 4)
        expect(page.get_by_role("region", name="Answers of both checks")).to_contain_text("own_manifest")
        page.click("#tamper")  # The change of the story comes with a fitting manifest.
        expect(page.locator("#fitting")).to_be_checked()
        expect(judged).to_contain_text("own_manifest would release your change")
        page.press("#fitting", "Space")
        expect(judged).to_contain_text("Both checks refuse.")
        expect(own).to_contain_text("⊘ refuses")
        expect(own).to_contain_text("has changed: fct_award.jsonl.")
        page.press("#fitting", "Space")
        expect(judged).to_contain_text("own_manifest would release your change")
        expect(own).to_contain_text("✓ accepts")
        expect(ledger).to_contain_text("has changed: fct_award.jsonl, manifest.json.")
        expect(digests.locator(".bad")).to_have_count(2)
        expect(digests).to_contain_text(sha256(edited.input_value().encode()).hexdigest())
        edited.fill(rows + " ü <b>\n")  # Any text has a digest, and one more space is a change.
        expect(digests).to_contain_text(sha256((rows + " ü <b>\n").encode()).hexdigest())
        edited.fill(rows)
        expect(judged).to_have_text(unchanged)
        edited.fill("")
        expect(ledger).to_contain_text("fct_award.jsonl")
        page.click("#undo")
        expect(judged).to_have_text(unchanged)
        expect(page.locator("#fitting")).not_to_be_checked()

    def test_spark_explorer(self):
        page = self.browser.new_page(viewport={"width":390,"height":844})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + 'execution.html')
        expect(page.locator('#experiments button')).to_have_count(6)
        for button in page.locator('#experiments button').all():
            button.click()
            page.select_option('#run','1')
            for side in ['baseline','optimized']:
                page.select_option('#side',side)
                expect(page.locator('#parity')).to_have_text('Results matched')
                page.locator('#stages button').last.click()
                page.locator('#tasks button').first.click()
                expect(page.locator('#details')).to_contain_text('executor')
                expect(page.locator('#plan')).not_to_be_empty()
        page.locator('#cases button').last.click()
        expect(page.locator('#steps li')).to_have_count(3)
        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        self.assertEqual(errors, [])

    def test_spark_notebook(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        page.goto(self.url + 'notebook.html')
        expect(page.locator('#cells article')).to_have_count(4)
        expect(page.locator('.execute').nth(1)).to_be_disabled()
        page.click('#add')
        expect(page.locator('#cells article')).to_have_count(5)
        page.locator('.remove').last.click()
        page.locator('.execute').first.click()
        expect(page.locator('article pre').first).to_contain_text('DuckDB', timeout=35000)
        page.click('#start')
        page.fill('#answer', 'select player, sum(points) as total from events where points>0 group by player order by player')
        page.click('#submit')
        expect(page.locator('#grade')).to_contain_text('Public sample passed', timeout=35000)
        page.select_option('#question', 'count')
        page.fill('#answer', 'select player, count(*) as awards from events where points>0 group by player order by player')
        page.click('#submit')
        expect(page.locator('#grade')).to_contain_text('Public sample passed', timeout=35000)
        page.click('#spark-step')
        page.click('#spark-step')
        expect(page.locator('.spark-worker li')).to_have_count(5)
        page.select_option('#spark-strategy', 'aqe')
        page.click('#spark-step')
        expect(page.locator('.spark-worker li')).to_have_count(7)
        page.select_option('#trial', '1')
        expect(page.locator('#comparison')).to_contain_text('BroadcastHashJoin')
        page.locator('#versions button').last.click()
        expect(page.locator('#op')).to_contain_text('MERGE')
        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        page.click('#present')
        expect(page.locator('#present')).to_have_attribute('aria-pressed', 'true')

    def test_lakehouse(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        self.addCleanup(page.close)
        page.goto(self.url + 'lakehouse.html')
        expect(page.locator('#gold')).to_contain_text('$8.00')
        page.click('#fail')
        expect(page.locator('#gold')).to_contain_text('$8.00')
        expect(page.locator('#silver')).to_contain_text('3 rows')
        expect(page.locator('#preview')).to_contain_text('channel')
        expect(page.locator('#next')).to_be_disabled()
        page.click('#challenge')
        page.fill('#sql', 'select player_id, sum(cents) as revenue_cents from silver group by player_id order by player_id')
        page.click('#run')
        expect(page.locator('#feedback')).to_contain_text('Correct', timeout=35000)
        page.click('#recover')
        expect(page.locator('#gold')).to_contain_text('$10.50')
        page.click('#next')
        expect(page.locator('#gold')).to_contain_text('$16.50')
        page.select_option('#version', '0')
        expect(page.locator('#gold')).to_contain_text('$8.00')
        expect(page.locator('#preview')).not_to_contain_text('channel')
        expect(page.locator('#next')).to_be_disabled()
        page.click('#tabs button:nth-child(2)')
        expect(page.locator('#source')).to_contain_text('DeltaTable')
        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        page.click('#present')
        expect(page.locator('#code')).to_be_hidden()

    def test_databricks(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url + 'whiteboard.html')
        page.click('#deltaSample')
        page.click('#tick')
        expect(page.locator('[data-flow="true"]')).to_have_count(4)
        page.click('.board-node[data-type="databricks"]')
        page.click('#fail')
        expect(page.locator('[data-flow-status="failed"]')).to_have_count(1)
        page.click('#recover')
        expect(page.locator('#outcome')).to_contain_text('Databricks recovering')
        page.goto(self.url + 'architecture.html')
        page.select_option('#compute', 'Databricks')
        page.locator('#flow button', has_text='Databricks').first.click()
        expect(page.locator('#explain')).to_contain_text('Databricks')
        page.select_option('#compute', 'native')
        expect(page.locator('#flow')).not_to_contain_text('Databricks')

    def test_whiteboard_player(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url + 'whiteboard.html')
        page.click('#run')
        expect(page.locator('#outcome')).to_contain_text('source')
        page.click('#sample')
        page.click('#tick')
        expect(page.locator('[data-flow="true"]')).to_have_count(4)
        page.click('.board-node[data-type="spark"]')
        page.fill('#limit','10000')
        page.click('#apply')
        page.click('#tick')
        expect(page.locator('#outcome')).to_contain_text('Spark bottleneck')
        page.click('#fail')
        expect(page.locator('[data-flow-status="failed"]')).to_have_count(1)
        expect(page.locator('[data-flow="true"]')).to_have_count(2)
        page.select_option('#loadFactor','0')
        page.click('#recover')
        expect(page.locator('#outcome')).to_contain_text('Spark recovering')
        for _ in range(3):
            page.click('#tick')
        expect(page.locator('#outcome')).to_contain_text('0 queued')
        page.select_option('#loadFactor','1')
        page.click('#stop')
        page.click('#run')
        expect(page.locator('#run')).to_have_text('Pause')
        page.click('#run')
        expect(page.locator('#run')).to_have_text('Resume')
        page.click('#clear')
        expect(page.locator('#time')).to_have_text('0 s')
        page.click('#undo')
        page.click('#tick')
        expect(page.locator('#time')).to_have_text('1 s')
        for width in (320, 768, 1366):
            page.set_viewport_size({"width":width, "height":960})
            self.assertFalse(page.evaluate("document.documentElement.scrollWidth>innerWidth"))
        self.assertEqual(errors, [])

    def test_whiteboard(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url)
        self.leave(page, "whiteboard")
        expect(page.locator(".board-node")).to_have_count(0)
        page.fill("#brief", "Retain game events for 60 days")
        page.fill("#days", "60")
        expect(page.locator("#metrics")).to_contain_text("4,200 GB")
        for name in ("source", "kafka", "spark", "lake", "bi"):
            page.click(f'#palette [data-type="{name}"]')
        for i in range(1, 5):
            page.click("#link")
            page.click(f'.board-node[data-id="n{i}"]')
            page.click(f'.board-node[data-id="n{i+1}"]')
        expect(page.locator(".board-edge")).to_have_count(4)
        page.fill("#label", "Daily revenue")
        page.press("#label", "Enter")
        expect(page.locator("#canvas")).to_contain_text("Daily revenue")
        page.locator(".board-node").first.press("Shift+ArrowDown")
        page.click('.board-node[data-id="n2"]')
        page.click("#remove")
        expect(page.locator(".board-edge")).to_have_count(2)
        page.click("#undo")
        expect(page.locator(".board-edge")).to_have_count(4)
        with page.expect_download() as download:
            page.click("#save")
        page.click("#clear")
        page.click("#undo")
        expect(page.locator(".board-node")).to_have_count(5)
        page.click("#redo")
        expect(page.locator(".board-node")).to_have_count(0)
        page.on("dialog", lambda d: d.accept())
        page.set_input_files("#upload", download.value.path())
        expect(page.locator(".board-edge")).to_have_count(4)
        expect(page.locator("#canvas")).to_contain_text("Daily revenue")
        page.set_input_files("#upload", {"name":"bad.json", "mimeType":"application/json", "buffer":b'{}'})
        expect(page.locator("#message")).to_contain_text("Cannot open")
        expect(page.locator(".board-node")).to_have_count(5)
        page.click("#present")
        expect(page.locator("#palette")).to_be_hidden()
        page.keyboard.press("Escape")
        for width in (320, 768, 1366):
            page.set_viewport_size({"width":width, "height":900})
            self.assertFalse(page.evaluate("document.documentElement.scrollWidth>innerWidth"))
        self.assertEqual(errors, [])

    def test_execution_simulator(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(self.url)
        self.leave(page, "simulator")
        expect(page.locator("#title")).to_contain_text("evt-042")
        page.select_option("#speed", "4")
        page.click("#play")
        expect(page.locator("#history li")).to_have_count(2)
        page.click("#play")
        expect(page.locator("#play")).to_have_text("Play")
        page.click("#reset")
        page.evaluate("document.querySelector('#seek').value = 999; document.querySelector('#seek').dispatchEvent(new Event('input'))")
        expect(page.locator("#status")).to_have_text("Complete")
        expect(page.locator("#detail")).to_contain_text("evt-042")
        for name in ("terraform", "scala", "kafka", "spark", "ci"):
            page.click(f'#topics a[href="#{name}"]')
            expect(page.locator(f'#topics a[href="#{name}"]')).to_have_attribute("aria-current", "page")
            for mode in ("normal", "incident"):
                page.select_option("#mode", mode)
                total = int(page.locator("#seek").get_attribute("max")) + 1
                stops = 0
                for index in range(total):
                    if index:
                        self.assertTrue(page.locator("#next").is_enabled(), (name,mode,index,total,errors))
                        page.click("#next")
                    if page.locator("#status").text_content().startswith("Paused"):
                        stops += 1
                    expect(page.locator("#snippet")).not_to_be_empty()
                    if name == "scala":
                        expect(page.locator("#snippet mark")).to_have_count(1)
                self.assertEqual(stops, int(mode == "incident"))
                expect(page.locator("#status")).to_have_text("Complete")
                page.click("#prev")
                self.assertEqual(int(page.locator("#seek").input_value()), total-2)
            page.select_option("#mode", "interview")
            page.click("#play")
            expect(page.locator("#challenge")).to_be_visible(timeout=9000)
            expect(page.locator("#next")).to_be_disabled()
            expect(page.locator("#source")).to_be_hidden()
            for width in (320, 768, 1366):
                page.set_viewport_size({"width": width, "height": 900})
                self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"), name)
            page.click("#reveal")
            expect(page.locator("#source")).to_be_visible()
            page.click("#reset")
        page.click("#present")
        page.keyboard.press("Escape")
        expect(page.locator("#present")).to_have_attribute("aria-pressed", "false")
        page.click("#diagram")
        expect(page.locator("#simulate")).to_have_attribute("href", "./simulator.html#ci")
        self.assertEqual(errors, [])

    def test_technical_diagrams(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.url)
        self.leave(page, "technical")
        root = Path(__file__).resolve().parents[1]
        for topic, count, outcome in [
            ("terraform", 5, "Rejected"), ("scala", 4, "$9.98"),
            ("kafka", 5, "Member 1"), ("spark", 4, "Missing IDs"), ("ci", 5, "Skipped")
        ]:
            page.click(f'#topics a[href="#{topic}"]')
            expect(page.locator(f'#topics a[href="#{topic}"]')).to_have_attribute("aria-current", "page")
            steps = page.locator("#diagram button")
            expect(steps).to_have_count(count)
            steps.first.press("ArrowRight")
            expect(steps.nth(1)).to_have_attribute("aria-pressed", "true")
            for i in range(count):
                steps.nth(i).click()
                expect(steps.nth(i)).to_have_attribute("aria-pressed", "true")
                code = page.locator("#code").text_content()
                self.assertTrue(code.strip())
                self.assertIn(code, (root / page.locator("#file").text_content()).read_text())
                expect(page.locator("#answer")).not_to_have_attribute("open", "")
                page.click("#answer summary")
                expect(page.locator("#action")).to_be_visible()
            proof = page.locator("#proof").get_attribute("href").split("/blob/main/")[1]
            self.assertTrue((root / proof).is_file())
            page.locator("#choices button").last.click()
            expect(page.locator("#state")).to_contain_text(outcome)
            if topic == "kafka":
                page.locator("#choices button").nth(1).click()
                expect(page.locator(".partitions")).to_have_count(2)
                expect(page.locator(".partitions i")).to_have_count(3)
            if topic == "ci":
                page.locator("#choices button").nth(1).click()
                expect(page.locator(".checks li")).to_have_count(7)
                expect(page.locator(".checks")).to_contain_text("dbt warehouse")
                expect(page.locator(".checks")).to_contain_text("Release gate")
                expect(page.locator("#state")).to_contain_text("Blocked")
            for width in (320, 768, 1366):
                page.set_viewport_size({"width": width, "height": 920})
                self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))
        page.click("#present")
        page.keyboard.press("Escape")
        expect(page.locator("#present")).to_have_attribute("aria-pressed", "false")
        self.assertEqual(errors, [])

    def test_visual_portfolio(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url)
        self.leave(page, "atlas")
        for width in (320, 768, 1366):
            page.set_viewport_size({"width": width, "height": 860})
            self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))
        page.click('[data-revenue="raw"]')
        expect(page.locator("#revenue-state")).to_contain_text("$14.97")
        page.click('[data-revenue="verified"]')
        expect(page.locator("#revenue-state")).to_contain_text("$9.98")
        for link in set(page.locator('a[href^="./"]').evaluate_all("links => links.map(a=>a.href)")):
            self.assertEqual(page.request.get(link).status, 200, link)

    def test_browser_duckdb(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 900})
        self.addCleanup(page.close)
        page.goto(self.url + "analytics.html")
        exercises = page.evaluate("async()=> (await (await fetch('./analytics.json')).json()).exercises")
        self.assertGreaterEqual(len(exercises), 11)
        for item in exercises:
            with self.subTest(exercise=item["id"]):
                page.select_option("#exercise", item["id"])
                page.fill("#editor", item["solution"])
                page.click("#run")
                expect(page.locator("#feedback")).to_contain_text("matches the reference", timeout=35000)
                expect(page.locator("#chart")).to_contain_text("Verified query result")
                expect(page.locator("#chart figure figcaption")).to_contain_text("Synthetic")
                if item["id"] in ("retention", "experiment"):
                    ticks = page.locator("#chart .chart-axis [aria-hidden=true] span")
                    self.assertEqual(ticks.all_text_contents(), ["0%", "100%"])
                self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))
                self.assertEqual(page.locator("#results tbody tr").count(), len(item["rows"]))
        page.click("#explain")
        expect(page.locator("#plan-text")).to_contain_text("Total Time", timeout=35000)
        page.fill("#editor", "SELECT 1; SELECT 2")
        page.click("#run")
        expect(page.locator("#feedback")).to_contain_text("one SELECT")
        page.goto(self.url + "modeling.html")
        expect(page.locator(".relationship")).to_have_count(3)
        page.select_option("#join", index=1)
        expect(page.locator("#answer")).to_contain_text("US")
        page.click('[data-file="models/fct_player_event.sql"]')
        expect(page.locator("#source")).to_contain_text("is_incremental()")
        self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))

    def test_project_subpath_responsive_translated_and_operable_offline(self):
        for width in (320, 390, 768, 1366):
            with self.subTest(width=width):
                context = self.browser.new_context(viewport={"width": width, "height": 900})
                try:
                    self.check_page(context, width)
                finally:
                    context.close()

    def test_architecture_walkthrough(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(self.url)
        self.leave(page, "architecture")
        expect(page.locator("#kpis")).to_contain_text("400,000,000")
        expect(page.locator("#cost")).to_contain_text("1,391.25")
        expect(page.locator("#evidence")).to_contain_text("SIGKILL")
        page.click("#pin")
        page.fill("#dau", "0")
        expect(page.locator("#pin")).to_be_disabled()
        expect(page.locator("#output")).to_be_hidden()
        page.fill("#dau", "5000000")
        expect(page.locator("#kpis")).to_contain_text("200,000,000")
        expect(page.locator("#deltas")).to_contain_text("400,000,000 → 200,000,000")
        page.select_option("#preset", "launch")
        expect(page.locator("#flow .schedule")).to_contain_text("Airflow")
        expect(page.locator("#flow .line")).not_to_contain_text("Airflow")
        control = page.locator("#flow .schedule button")
        expect(control).to_have_css("color", "rgb(16, 54, 52)")
        control.click()
        expect(page.locator("#explain")).to_contain_text("UTC")
        expect(page.locator("#flow")).not_to_contain_text("Kafka")
        page.select_option("#preset", "liveops")
        expect(page.locator("#flow .line")).to_have_count(2)
        expect(page.locator("#recovery")).to_contain_text("+10 min")
        page.select_option("#cloud", "GCP")
        page.select_option("#sink", "DuckDB")
        page.locator("#flow button", has_text="Dataproc").first.click()
        expect(page.locator("#explain")).to_contain_text("Spark")
        for width in (320, 390, 768, 1024, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            for mode in ("normal", "present"):
                if mode == "present":
                    page.click("#present")
                    expect(page.locator("aside")).to_be_hidden()
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, mode))
                page.keyboard.press("Escape")
        page.click('[data-view="learn"]')
        expect(page.locator("#lessons details")).to_have_count(10)
        page.locator("#lessons summary").first.click()
        expect(page.locator("#lessons code").first).to_contain_text("fact_purchase")
        page.clock.install()
        page.click('[data-view="quiz"]')
        page.click("#start")
        page.clock.fast_forward(91000)
        expect(page.locator("#feedback")).to_contain_text("Time expired")
        page.click("#next")
        for _ in range(7):
            page.locator("#question button").first.click()
            page.click("#next")
        expect(page.locator("#feedback")).to_contain_text("/ 8")
        self.assertEqual(errors, [])

    def test_resilience_capture(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url)
        with page.expect_response(self.url + "resilience.json") as reply:
            self.leave(page, "resilience")
        self.assertEqual(reply.value.json()["source"], "measured")
        expect(page.locator("#evidence-status")).to_contain_text("Measured on an isolated runner")
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 850})
            for case in ("kafka", "spark", "event-time", "schema", "failover", "benchmark"):
                page.select_option("#lab-case", case)
                page.locator("#case-timeline button").last.click()
                expect(page.locator("#checkpoint")).not_to_be_empty()
                expect(page.locator("#case-code")).not_to_be_empty()
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (case, width))
            expect(page.locator("#benchmark-trials")).to_be_visible()
        page.route("**/resilience.json", lambda route: route.fulfill(status=503))
        page.reload()
        expect(page.locator("#lab-case")).to_be_disabled()

    def test_streaming_measured_comparison(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(self.url)
        with page.expect_response(self.url + "streaming.json") as reply:
            self.leave(page, "streaming")
        self.assertEqual(reply.value.json()["source"], "measured")
        expect(page.locator("#report-status")).to_contain_text("Measured on an isolated runner")
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 850})
            for case in ("baseline", "optimized"):
                page.select_option("#scenario", case)
                expect(page.locator("#partition-chart li")).to_have_count(3)
                expect(page.locator("#stage-latency tbody tr")).to_have_count(4)
                expect(page.locator("#throughput")).to_contain_text("events/s")
                page.locator("#timeline button[data-index]").last.click()
                expect(page.locator("#checkpoint")).not_to_be_empty()
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
        page.locator("#code-source summary").click()
        expect(page.locator("#code-source code").first).to_be_visible()
        page.route("**/streaming.json", lambda route: route.fulfill(status=503))
        page.reload()
        expect(page.locator("#scenario")).to_be_disabled()
        expect(page.locator("#report-status")).to_contain_text("unavailable", ignore_case=True)

    def test_operations_capture_under_project_path(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        page.goto(self.url)
        with page.expect_response(self.url + "operations.json") as reply:
            self.leave(page, "operations")
        self.assertEqual(reply.value.json()["measured"]["source"], "measured")
        expect(page.locator("#measured-p95")).to_be_visible()
        page.locator("#stage-measurements summary").click()
        expect(page.locator("#measured-stages tr")).to_have_count(2)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 850})
            page.select_option("#scenario", "stale_source")
            page.locator("#timeline button[data-index='6']").click()
            expect(page.locator("#pipeline-health")).to_contain_text("critical", ignore_case=True)
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
        self.assertFalse(any("/api/" in url for url in requests))

    def test_reliability_replays_under_project_path(self):
        page = self.browser.new_page(viewport={"width": 320, "height": 800})
        self.addCleanup(page.close)
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        page.goto(self.url)
        self.leave(page, "reliability")
        for case, count in (("corrupt", 6), ("late", 7), ("missing", 6)):
            page.locator(f'[name=scenario][value={case}]').check()
            page.locator("#reliability button[type=submit]").click()
            expect(page.locator("#events-after")).to_have_text(str(count))
            expect(page.locator("#recovery-status")).to_have_text("Verified")
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.assertIn(self.url + "reliability.json", requests)
        self.assertFalse(any("/api/" in url for url in requests))

    def test_public_mission_cases_work_without_a_backend(self):
        context = self.browser.new_context(viewport={"width": 320, "height": 800})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.url)
        self.leave(page, "mission-incident")
        expect(page.locator("#mission")).to_have_value("incident")

        context.set_offline(True)
        status = page.get_by_role("status")
        # The result would give the answer away, so it opens with the picture and shows the same case.
        expect(status).to_have_count(0)
        page.locator(".sc-choice").first.click()
        expect(status).to_contain_text("KPI blocked")
        page.locator("#case").select_option("2 workers · balanced · quarantine · committed")
        expect(status).to_contain_text("KPI released")
        for mission, expected in (
            ("traffic", "Peak lag"),
            ("packets", "packets"),
            ("recovery", "sale-104 is missing"),
            ("revenue", "Report blocked"),
        ):
            page.locator("#mission").select_option(mission)
            expect(status).to_have_count(0)
            page.locator(".sc-choice").first.click()
            expect(status).to_contain_text(expected)
        page.locator("#case").select_option("available · restore")
        expect(status).to_contain_text("Verified sales")
        page.get_by_text("Inspect pipeline output").click()
        expect(page.locator("#result-json")).to_contain_text('"revenue_cents"')
        speak(page, "de")
        expect(page.locator("html")).to_have_attribute("lang", "de")
        expect(page.locator("#case")).to_have_value("available · restore")
        expect(status).to_contain_text("Geprüfte Verkäufe")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 320)
        context.set_offline(False)
        page.get_by_role("link", name="Purchase Replay").click()
        expect(page.locator("html")).to_have_attribute("lang", "de")

    def check_page(self, context, width):
        page = context.new_page()
        errors = []
        requests = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: requests.append(request.url))
        self.assertEqual(page.goto(self.url).status, 200)
        self.assertEqual(page.locator(".missions li").count(), 6)
        # The picture asks first. The form opens with the guess, and nothing gives the answer away before.
        expect(page.get_by_role("checkbox")).to_have_count(0)
        self.assertNotIn("repeats", page.locator("#deliveries").text_content())
        page.locator("#picture .sc-choice").nth(1).click()
        expect(page.locator("#picture .sc-say")).to_contain_text("Good guess", timeout=8000)
        expect(page.get_by_role("checkbox")).to_have_count(3)
        choices = page.get_by_role("checkbox")
        context.set_offline(True)
        for choice in choices.all():
            choice.check()
        page.get_by_role("button", name="Check my decision").click()
        expect(page.get_by_role("status")).to_contain_text("Try again")
        expect(page.locator("#selected")).to_have_text("$14.97")
        choices.nth(2).focus()
        page.keyboard.press("Space")
        expect(page.locator("#metrics")).to_be_hidden()
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
        expect(page.get_by_role("status")).to_contain_text("Correct")
        expect(page.locator("#verified")).to_have_text("$9.98")
        expect(page.locator("#sales")).to_have_text("2")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        english = set()
        untranslated(page, english)
        speak(page, "de")
        expect(page.locator("html")).to_have_attribute("lang", "de")
        expect(page.get_by_role("status")).to_contain_text("Richtig")
        expect(page.locator("#verified")).to_contain_text("9,98")
        self.assertEqual(untranslated(page, english), [])
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        self.assertEqual(errors, [])
        self.assertCountEqual(requests, [self.url, *(self.url + name for name in (
            "site.css", "site.js", "fixture.js", "scenes-home.js", *LOOK))])
