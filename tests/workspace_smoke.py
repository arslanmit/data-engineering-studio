"""Drive the workspace page against a real loopback server with a scripted guest."""

import functools
import re
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from lakehouse.runner.server import NotebookHandler
from scripts.build_site import build
from tests.workspace_support import WIDE_TEXT, complete, removed
from workspace_runner import container, runs
from workspace_runner.acceptance import CHECKS
from workspace_runner.lab import Lab, parameters_file


class QuietNotebook(NotebookHandler):
    def log_message(self, format_string, *args):
        pass


class WorkspacePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "site"
        build(cls.site)
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.lab = Lab(self.root)
        self.hold_at, self.rows, self.release = None, None, threading.Event()
        real = runs.execute
        self.enterContext(patch("workspace_runner.runs.execute",
                                lambda project, **options: real(project, runner=self.guest, **options)))
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(QuietNotebook, directory=str(self.site.resolve())))
        self.addCleanup(self.server.server_close)
        self.server.labs = {"workspace": (self.lab, None)}
        worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.release.set)
        self.page = self.browser.new_page(viewport={"width": 1000, "height": 900})
        self.addCleanup(self.page.close)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(self.errors, []))

    def guest(self, store_id, run_id, payload, limits, cancel, on_line):
        """Send a complete run, pausing at one message until the test or a cancellation continues."""
        for index, line in enumerate(complete(rows=self.rows) if self.rows else complete()):
            while index == self.hold_at and not cancel.is_set() and not self.release.is_set():
                time.sleep(0.01)
            if cancel.is_set():
                return container.Outcome("cancelled")
            on_line(line)
        return container.Outcome("exited", 0, log="program note\n")

    def open(self):
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/workspace.html")

    def run_once(self):
        self.page.click("#run")
        expect(self.page.locator("#status")).to_contain_text("Published")

    def step(self, name):
        return self.page.locator(f"[data-step={name}]")

    def test_run_compare_restore_and_log(self):
        page = self.page
        self.open()
        expect(page.locator("#mode")).to_contain_text("real container")
        page.click("#present")
        expect(page.locator("#mode")).to_be_visible()
        page.click("#present")
        expect(self.step("reader")).to_contain_text("No snapshot yet")
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_contain_text("No log is available")
        page.select_option("#file", "manifest")
        page.evaluate("document.activeElement.blur()")
        self.assertEqual(page.evaluate("document.activeElement.tagName"), "BODY")
        self.run_once()
        expect(page.locator("#run")).to_be_focused()
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_have_text("program note\n")
        page.select_option("#seed", "7")
        self.run_once()
        expect(page.locator("#compare")).to_contain_text("identical files")
        expect(page.locator("#digests tr").last).to_contain_text("Previous")
        page.locator("#history button").last.click()
        expect(page.locator("#status")).to_contain_text("Restored")
        expect(page.locator("#seed")).to_have_value("42")
        expect(page.locator("#history tr")).to_have_count(3)

    def test_restored_snapshot_is_the_next_baseline(self):
        page, compared, compare = self.page, self.page.locator("#digests tr").last, self.page.locator("#compare")
        self.open()
        self.run_once()
        self.rows = [{"event_id": "C", "player": 5, "points": 9}]
        self.run_once()
        expect(compare).to_contain_text("The sorted digests differ")
        page.locator("#history button").last.click()
        expect(compared).to_contain_text("Restored")
        expect(compare).to_contain_text("Run again to compare")
        self.hold_at = 0
        page.click("#run")
        page.click("#cancel")
        expect(page.locator("#status")).to_contain_text("Cancelled")
        expect(compared).to_contain_text("Restored")
        self.hold_at, self.rows = None, None
        self.run_once()
        expect(compared).to_contain_text("Restored")
        expect(compare).to_contain_text("identical files")
        self.run_once()
        expect(compared).to_contain_text("Previous")

    def test_values_stored_by_hand_stay_selected(self):
        page, project = self.page, self.lab.workspace.project("rewards-a")
        project.write("parameters.json", parameters_file(5, dedupe_key="none", partitions=2, row_delay_ms=250))
        self.open()
        expect(page.locator("#row_delay_ms")).to_have_value("250")
        expect(page.locator("#row_delay_ms option").last).to_have_text("250 (stored)")
        self.run_once()
        self.assertEqual(project.read("parameters.json"),
                         parameters_file(5, dedupe_key="none", partitions=2, row_delay_ms=250))
        expect(self.step("source")).to_contain_text("Choices saved to parameters.json")
        page.click("#projects button:nth-child(2)")
        expect(page.locator("#row_delay_ms option")).to_have_count(3)
        expect(page.locator("#row_delay_ms")).to_have_value("0")
        project.write("parameters.json", b"[")
        page.reload()
        expect(page.locator("#decision")).to_have_text(
            "parameters.json is not valid JSON. Correct the working files or restore a snapshot before the next run.")
        project.write("parameters.json", parameters_file(5, dedupe_key="long_" * 12))
        page.reload()
        expect(page.locator("#dedupe_key")).to_have_value("long_" * 12)
        page.add_style_tag(content=WIDE_TEXT)
        page.set_viewport_size({"width": 320, "height": 900})
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_cancel_before_and_during_a_write(self):
        page = self.page
        self.open()
        self.hold_at = 0
        page.click("#run")
        expect(page.locator("[data-step=staging]")).to_contain_text("Waiting for the first file")
        page.press("#cancel", "Enter")
        expect(page.locator("#status")).to_have_text(
            "Cancelled before the first file opened. No snapshot exists yet, so readers see nothing.")
        expect(page.locator("[data-step=staging]")).to_contain_text("Nothing was staged")
        self.hold_at = None
        self.run_once()
        self.hold_at = 3
        page.click("#run")
        expect(page.locator("[data-step=staging]")).to_contain_text("1 row · awards/part-00000.jsonl is open")
        # A restore during a run would release the form and hide the only way to cancel.
        for button in page.locator("#history button").all():
            expect(button).to_be_disabled()
        page.click("#cancel")
        expect(page.locator("#status")).to_have_text(
            "Cancelled while awards/part-00000.jsonl was open. Readers still see the previous snapshot.")
        expect(page.locator("[data-step=staging]")).to_contain_text("1 row discarded")
        expect(page.locator("#history button").first).to_be_enabled()

    def test_many_rows_fit_the_page(self):
        self.rows = [{"event_id": f"E{number}", "player": number, "points": 1} for number in range(300)]
        self.open()
        self.run_once()
        # Status texts name files, and a name may have 128 characters.
        self.page.evaluate("document.querySelector('#status').textContent += 'long_name_'.repeat(13)")
        expect(self.step("staging")).to_contain_text("300 rows moved to the snapshot")
        expect(self.page.locator("#rows i")).to_have_count(24)
        for width in (1366, 1000, 320):
            self.page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)

    def test_output_of_another_exercise_has_no_totals(self):
        self.rows = [{"team": 1, "total": 2}]
        self.open()
        self.run_once()
        expect(self.page.locator("#verdict")).to_have_text("No exercise totals")
        expect(self.page.locator("#decision")).to_contain_text("no awards dataset with player and points")
        expect(self.page.locator("#totals tr")).to_have_count(0)

    def test_cancel_works_again_if_it_came_before_the_run(self):
        page, answers = self.page, [{"cancelled": False}]
        page.route("**/api/workspace/cancel",
                   lambda route: route.fulfill(json=answers.pop()) if answers else route.continue_())
        self.open()
        self.hold_at = 0
        page.click("#run")
        page.click("#cancel")
        expect(page.locator("#cancel")).to_be_enabled()
        page.click("#cancel")
        expect(page.locator("#status")).to_contain_text("Cancelled")

    def test_lost_progress_answer_does_not_freeze_the_view(self):
        page, lost = self.page, [True]
        page.route("**/api/workspace/progress",
                   lambda route: route.abort() if lost and lost.pop() else route.continue_())
        self.open()
        self.hold_at = 3
        page.click("#run")
        expect(self.step("staging")).to_contain_text("1 row · awards/part-00000.jsonl is open")
        self.assertEqual(lost, [])
        self.release.set()
        expect(page.locator("#status")).to_contain_text("Published")

    def test_reload_follows_the_active_run(self):
        page = self.page
        self.open()
        page.click("#projects button:nth-child(2)")
        self.hold_at = 3
        page.click("#run")
        expect(page.locator("[data-step=staging]")).to_contain_text("is open")
        page.reload()
        # Slow polling, as in a background tab, must not change what the page reports at the end.
        page.evaluate("setTimeout = (later => (run, ms) => later(run, ms === 150 ? 1000 : ms))(setTimeout)")
        expect(page.locator("#projects [aria-pressed=true]")).to_have_text("rewards-b")
        expect(page.locator("[data-step=staging]")).to_contain_text("1 row · awards/part-00000.jsonl is open")
        expect(page.locator("#run")).to_be_disabled()
        expect(page.locator("#cancel")).to_be_enabled()
        self.release.set()
        expect(page.locator("#status")).to_contain_text("Published")
        expect(self.step("staging")).to_contain_text("2 rows moved to the snapshot")
        expect(page.locator("#run")).to_be_enabled()
        self.assertEqual(page.evaluate("document.activeElement.tagName"), "BODY", "Space must keep scrolling the page.")
        expect(page.locator("#history tr")).to_have_count(2)
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_have_text("program note\n")

    def test_damaged_snapshot_is_reported_and_repaired(self):
        page = self.page
        self.open()
        self.run_once()
        path = next(self.root.glob("projects/rewards-a/snapshots/*/output/awards/*.jsonl"))
        path.write_bytes(path.read_bytes() + b" ")
        page.reload()
        expect(page.locator("#mode")).to_contain_text("real container")
        expect(page.locator("#decision")).to_contain_text("failed verification")
        expect(page.locator("#verdict")).to_have_text("Needs attention")
        expect(self.step("reader")).to_contain_text("An error, because the snapshot is unreadable")
        expect(page.locator("#decision")).to_have_text(re.compile("changed\\. Run again to publish a new snapshot\\.$"))
        self.hold_at = 0
        page.click("#run")
        page.click("#cancel")
        expect(page.locator("#status")).to_contain_text("The current snapshot is unreadable, so readers get an error.")
        self.hold_at = None
        page.click("#projects button:nth-child(2)")
        expect(page.locator("#decision")).to_contain_text("Run once")
        page.click("#projects button:nth-child(1)")
        self.run_once()
        expect(page.locator("#decision")).not_to_contain_text("failed verification")

    def test_unavailable_workspace_is_not_shown_as_a_recording(self):
        self.server.labs = {"workspace": (None, "The local workspace could not be opened.")}
        self.open()
        expect(self.page.locator("#mode")).to_contain_text("The local workspace is unavailable")
        expect(self.page.locator("#mode")).to_contain_text("could not be opened")
        expect(self.page.locator("#run")).to_be_disabled()
        expect(self.page.locator("#checklist li")).to_have_count(len(CHECKS))
        self.server.labs = {}
        self.page.reload()
        expect(self.page.locator("#mode")).to_contain_text("starts no container")


if __name__ == "__main__":
    unittest.main(verbosity=2)
