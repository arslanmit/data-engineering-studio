"""Drive the warehouse page against a real loopback server. The runs replay recorded rows instead of starting dbt."""

import functools
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from lakehouse.runner.server import NotebookHandler
from scripts.build_site import build
from tests.warehouse_support import LocalCase, file_of, recorded
from tests.workspace_support import WIDE_TEXT, complete, guest
from warehouse.lab import MOVES, WarehouseLab, read_lines
from workspace_runner import container, runs


class QuietNotebook(NotebookHandler):
    def log_message(self, format_string, *args):
        pass


class WarehousePage(LocalCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "site"
        build(cls.site)
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        super().setUp()
        self.runner = recorded
        real = runs.execute
        self.enterContext(patch("workspace_runner.runs.execute", lambda project, **options: real(
            project, runner=lambda *arguments: self.runner(*arguments), **options)))
        self.lab = WarehouseLab(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.lab.workspace.project("rewards-warehouse")
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(QuietNotebook, directory=str(self.site.resolve())))
        self.addCleanup(self.server.server_close)
        self.server.labs = {"warehouse": (self.lab, None)}
        worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.server.shutdown)
        self.page = self.browser.new_page(viewport={"width": 1000, "height": 900})
        self.addCleanup(self.page.close)
        errors = []
        self.page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))

    def open(self):
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/warehouse.html")
        expect(self.page.locator("#run")).to_be_enabled(timeout=30_000)  # A busy disk is slow to create the project.

    def run_to_the_end(self):
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text("Build 1 reads")
        self.page.click("#end")

    def test_a_local_run_is_shown_and_survives_a_reload(self):
        page = self.page
        self.open()
        expect(page.locator("#mode")).to_contain_text("real container")
        expect(page.locator("#told")).to_have_text("Predict the result, then run.")
        page.uncheck("[name=late_award]")
        page.select_option("[name=awards]", "merge")
        page.select_option("[name=prediction]", "right")
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("Build 1 reads loads 1 to 4 into an empty database.")
        expect(page.locator("#step")).to_be_focused()
        page.press("#step", "End")
        expect(page.locator("#verdict")).to_have_text(
            "✗ Only the full refresh is right. You predicted: both builds are right.")
        expect(page.locator("#totals")).to_contain_text("Fox, Jan 5080")
        page.select_option("#file", "manifest")
        self.assertEqual(json.loads(page.inner_text("#source"))["parameters"]["awards"], "merge")
        page.reload()
        expect(page.locator("[name=awards]")).to_have_value("merge")
        expect(page.locator("[name=late_award]")).not_to_be_checked()
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ Only the full refresh is right.")

    def test_a_failed_run_keeps_the_last_story(self):
        page = self.page
        self.open()
        self.run_to_the_end()
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_contain_text("No log is available")
        cause = ("RuntimeError: Build 3 stopped at dim_player. Runtime Error in model dim_player (models/dim_player.sql)\n"
                 '  Parser Error: syntax error at or near "selct"')
        self.runner = lambda *_: container.Outcome("exited", 1, log=f"23:41:55  Failure in model dim_player\n{cause}\n")
        page.click("#run")
        expect(page.locator("#told")).to_have_text(
            f"There is no new result. The program exited with status 1. {cause}".replace("\n ", ""))
        expect(page.locator("#source")).to_contain_text("Failure in model dim_player")
        expect(page.locator("#verdict")).to_have_text("✓ Both builds are right.")  # The story is still at its end.
        page.reload()
        expect(page.locator("#told")).to_contain_text("Build 1 reads")

    def test_a_missing_image_is_named(self):
        def missing(runtime):
            raise ValueError(f"Nobody has built the image {runtime.image} yet. Build it with: {runtime.build}")

        self.open()
        with patch("workspace_runner.container.pin", missing):
            self.page.click("#run")
            expect(self.page.locator("#told")).to_contain_text("docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt")

    def test_a_changed_project_is_compared_but_not_explained(self):
        page, moves = self.page, read_lines(self.project.read(MOVES))
        self.project.write(MOVES, file_of([{**move, "team": "Yak"} if move["move_id"] == "M5" else move for move in moves]))
        self.project.write("models/fct_award.sql", self.project.read("models/fct_award.sql") + b"-- changed by the learner\n")
        self.open()
        self.run_to_the_end()
        # The recorded rows put award A into Elk, but this source says Yak.
        expect(page.locator("#verdict")).to_have_text("✗ Both builds are wrong.")
        expect(page.locator("#totals")).to_contain_text("Yak, Jan 5800")
        expect(page.locator("#told")).to_contain_text("A counts for Elk, but player 7 was in Yak at that moment.")
        expect(page.locator("#changed")).to_be_visible()
        expect(page.locator("#explained")).to_be_hidden()
        page.select_option("#file", "project/models/fct_award.sql")
        expect(page.locator("#source")).to_contain_text("-- changed by the learner")

    def test_a_design_of_the_learner_stays_selected(self):
        page = self.page
        choices = json.loads(self.project.read("choices.json"))
        choices["awards"]["mine"] = {"models/fct_award.sql": "designs/fct_award_merge.sql"}
        self.project.write("choices.json", json.dumps(choices).encode())
        self.project.write("parameters.json", self.project.read("parameters.json").replace(b'"replace_players"', b'"mine"'))
        self.open()
        expect(page.locator("[name=awards] option").last).to_have_text("mine (stored)")

        def mine(store_id, run_id, payload, *rest):
            return recorded(store_id, run_id, payload.replace(b'"awards": "mine"', b'"awards": "merge"'), *rest)

        self.runner = mine
        self.run_to_the_end()
        expect(page.locator("#shown")).to_contain_text("Awards: mine (stored)")
        expect(page.locator("#verdict")).to_have_text("✗ Only the full refresh is right.")
        page.reload()
        expect(page.locator("[name=awards]")).to_have_value("mine")

    def test_a_reload_during_a_run_waits_for_its_result(self):
        page, go = self.page, threading.Event()
        self.addCleanup(go.set)
        self.open()
        self.runner = lambda *arguments: (go.wait(20), recorded(*arguments))[1]
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("dbt is building in a new container")
        page.reload()
        expect(page.locator("#told")).to_have_text("A run is still active. Its result will appear here.")
        page.click("#run")  # It must not start another one.
        expect(page.locator("#told")).to_have_text("A run is still active. Its result will appear here.")
        go.set()
        expect(page.locator("#told")).to_contain_text("Build 1 reads", timeout=20_000)
        self.assertEqual(len(self.project.runs(9)), 1)

    def test_a_runner_that_stops_answering(self):
        self.runner = lambda *arguments: container.Outcome("timed_out")
        self.open()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_have_text("There is no new result. The run exceeded its time limit.")
        self.server.shutdown()
        self.server.server_close()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_have_text("There is no new result. The local runner does not answer.")

    def test_a_program_that_publishes_something_else(self):
        self.runner = guest(complete(rows=[{"team": 1, "total": 2}]))
        self.open()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text("publishes something else")
        self.page.reload()
        expect(self.page.locator("#told")).to_have_text(
            "The last local result cannot be shown. This program publishes something else.")
        expect(self.page.locator("#run")).to_be_enabled(timeout=30_000)  # A busy disk is slow to create the project.

    def test_an_unavailable_workspace_is_not_shown_as_a_recording(self):
        self.server.labs = {"warehouse": (None, "The local workspace could not be opened.")}
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/warehouse.html")
        expect(self.page.locator("#mode")).to_have_text(
            "The local runner is unavailable. The local workspace could not be opened.")
        expect(self.page.locator("#run")).to_be_disabled()
        self.server.labs = {}
        self.open()
        expect(self.page.locator("#mode")).to_contain_text("starts no container")

    def test_wide_text_fits_every_screen(self):
        page = self.page
        self.open()
        page.select_option("[name=versions]", "close_current")
        self.run_to_the_end()
        page.click("#back")
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)


if __name__ == "__main__":
    unittest.main(verbosity=2)
