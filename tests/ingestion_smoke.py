"""Drive the ingestion page against a real loopback server. The runs use local processes instead of containers."""

import functools
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from ingestion.lab import IngestionLab
from lakehouse.runner.server import NotebookHandler
from scripts.build_site import build
from tests.ingestion_support import LocalCase, local
from tests.workspace_support import complete, guest
from workspace_runner import runs


class QuietNotebook(NotebookHandler):
    def log_message(self, format_string, *args):
        pass


class IngestionPage(LocalCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "site"
        build(cls.site)
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        super().setUp()
        self.runner = local
        real = runs.execute
        self.enterContext(patch("workspace_runner.runs.execute", lambda project, **options: real(
            project, runner=lambda *arguments: self.runner(*arguments), **options)))
        self.lab = IngestionLab(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(QuietNotebook, directory=str(self.site.resolve())))
        self.addCleanup(self.server.server_close)
        self.server.labs = {"ingestion": (self.lab, None)}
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
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/ingestion.html")
        expect(self.page.locator("#run")).to_be_enabled()

    def test_a_local_run_is_shown_and_survives_a_reload(self):
        page = self.page
        self.open()
        expect(page.locator("#mode")).to_contain_text("real container")
        expect(page.locator("#told")).to_have_text("Predict the result, then run.")
        page.uncheck("[name=rate_limit]")
        page.select_option("[name=save_cursor]", "before_data")
        page.select_option("[name=prediction]", "exact")
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("Worker 1 starts")
        expect(page.locator("#step")).to_be_focused()
        page.press("#step", "End")
        expect(page.locator("#verdict")).to_have_text("✗ An award is missing. You predicted: every award exactly once.")
        expect(page.locator("#totals")).to_contain_text("C (never saved)")
        page.select_option("#file", "manifest")
        self.assertEqual(json.loads(page.inner_text("#source"))["parameters"]["save_cursor"], "before_data")
        page.reload()
        expect(page.locator("[name=save_cursor]")).to_have_value("before_data")
        expect(page.locator("[name=rate_limit]")).not_to_be_checked()
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ An award is missing.")

    def test_a_failed_run_keeps_the_last_story(self):
        page = self.page
        self.open()
        page.uncheck("[name=rate_limit]")
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("Worker 1 starts")
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_contain_text("No log is available")
        project = self.lab.workspace.project("rewards-ingestion")
        project.write("increment.sql", project.read("increment.sql").replace(b"INSERT INTO award", b"INSRT INTO award"))
        page.click("#run")
        expect(page.locator("#told")).to_have_text('There is no new result. The program exited with status 1. '
                                                   'sqlite3.OperationalError: near "INSRT": syntax error')
        expect(page.locator("#source")).to_contain_text("Worker 1 ended with status 1 before")
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✓ Every award exactly once.")
        page.reload()
        expect(page.locator("#told")).to_contain_text("Worker 1 starts")

    def test_a_changed_program_is_compared_but_not_explained(self):
        page, project = self.page, self.lab.workspace.project("rewards-ingestion")
        project.write("increment.sql", project.read("increment.sql").replace(
            b"WHEN 'event_id' THEN event_id", b"WHEN 'event_id' THEN load || ':' || position"))
        self.open()
        page.uncheck("[name=rate_limit]")
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("Worker 1 starts")
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ An award counts more than once.")
        expect(page.locator("#changed")).to_be_visible()
        expect(page.locator("#explained")).to_be_hidden()

    def test_a_key_of_the_learner_stays_selected(self):
        page, project = self.page, self.lab.workspace.project("rewards-ingestion")
        project.write("worker.py", project.read("worker.py").replace(
            b'"player_points", "none")', b'"player_points", "none", "mine")'))
        project.write("parameters.json", project.read("parameters.json").replace(
            b'"event_id"', b'"mine"').replace(b'"rate_limit": true', b'"rate_limit": false'))
        self.open()
        expect(page.locator("[name=dedupe_key] option").last).to_have_text("mine (stored)")
        page.click("#run")
        expect(page.locator("#shown")).to_contain_text("Key: mine (stored)")
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ An award counts more than once.")
        page.reload()
        expect(page.locator("[name=dedupe_key]")).to_have_value("mine")

    def test_the_order_of_the_names_in_a_delivery_means_nothing(self):
        page, project = self.page, self.lab.workspace.project("rewards-ingestion")
        rows = [json.loads(line) for line in project.read("input/deliveries.jsonl").splitlines()]
        rows[2] = dict(reversed(rows[2].items()))  # The retry of A says the same in another order.
        project.write("input/deliveries.jsonl", "".join(json.dumps(row) + "\n" for row in rows).encode())
        self.open()
        page.uncheck("[name=rate_limit]")
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("Worker 1 starts")
        page.click("#merge")
        expect(page.locator("#merged")).to_have_text("✓ 4 pages gave A, B and C, each once.", timeout=30_000)
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✓ Every award exactly once.")

    def test_a_runner_that_stops_answering(self):
        self.open()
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
        expect(self.page.locator("#run")).to_be_enabled()

    def test_an_unavailable_workspace_is_not_shown_as_a_recording(self):
        self.server.labs = {"ingestion": (None, "The local workspace could not be opened.")}
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/ingestion.html")
        expect(self.page.locator("#mode")).to_have_text(
            "The local runner is unavailable. The local workspace could not be opened.")
        expect(self.page.locator("#run")).to_be_disabled()
        self.server.labs = {}
        self.open()
        expect(self.page.locator("#mode")).to_contain_text("starts no container")


if __name__ == "__main__":
    unittest.main(verbosity=2)
