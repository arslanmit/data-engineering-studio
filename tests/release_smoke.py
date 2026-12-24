"""Drive the release page against a real loopback server. The runs start a local process instead of a container."""

import functools
import json
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from lakehouse.runner.server import NotebookHandler
from release.lab import ReleaseLab
from scripts.build_site import build
from tests.release_support import LocalCase, local
from tests.workspace_support import WIDE_TEXT, complete, guest
from workspace_runner import container, runs

WAIT = 30_000  # Milliseconds for a first answer. A busy computer needs them.
START = "The source closes window 1"
MARKUP = "<img src=x onerror=alert(1)>" + "x" * 200


class QuietNotebook(NotebookHandler):
    def log_message(self, format_string, *args):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # The browser opens many connections at once.


class ReleasePage(LocalCase):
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
        self.lab = ReleaseLab(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.lab.workspace.project("rewards-release")
        self.server = Server(("127.0.0.1", 0), functools.partial(QuietNotebook, directory=str(self.site.resolve())))
        self.addCleanup(self.server.server_close)
        self.server.labs = {"release": (self.lab, None)}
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
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/release.html")
        expect(self.page.locator("#run")).to_be_enabled(timeout=WAIT)

    def run_to_the_end(self):
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text(START, timeout=WAIT)
        self.page.click("#end")

    def test_a_local_run_is_shown_and_survives_a_reload(self):
        page = self.page
        self.open()
        expect(page.locator("#mode")).to_contain_text("real container")
        expect(page.locator("#told")).to_have_text("Predict the result, then run.")
        page.uncheck("[name=missing_loads]")
        page.uncheck("[name=changed_artifact]")
        page.select_option("[name=switch]", "copy")
        page.select_option("[name=prediction]", "right")
        page.click("#run")
        expect(page.locator("#told")).to_contain_text(START, timeout=WAIT)
        expect(page.locator("#step")).to_be_focused()
        page.press("#step", "End")
        expect(page.locator("#verdict")).to_have_text(
            "✗ Readers saw a mixture of two releases. You predicted: readers always see one whole, right release.")
        expect(page.locator("#changed")).to_be_hidden()
        expect(page.locator("#map .now")).to_have_text("✗ a mixture of two releases")
        page.select_option("#file", "manifest")
        self.assertEqual(json.loads(page.inner_text("#source"))["parameters"]["switch"], "copy")
        page.reload()
        expect(page.locator("#told")).to_contain_text(START, timeout=WAIT)
        expect(page.locator("[name=switch]")).to_have_value("copy")
        expect(page.locator("[name=missing_loads]")).not_to_be_checked()
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ Readers saw a mixture of two releases.")

    def test_a_fault_beyond_the_combinations_is_not_compared(self):
        page, project = self.page, self.project
        project.write("parameters.json", json.dumps(
            {**json.loads(project.read("parameters.json")), "changed_previous": True}).encode())
        self.open()
        self.run_to_the_end()
        expect(page.locator("#verdict")).to_contain_text("refused to go back to the changed artifact")
        expect(page.locator("#shown")).to_have_text(re.compile("^Faults: .* and changed_previous · "))
        expect(page.locator("#changed")).to_contain_text("no recorded combination has changed_previous")
        expect(page.locator("#explained")).to_be_hidden()
        page.click("[data-fault=changed_load]")
        expect(page.locator("#shown")).to_contain_text("Recorded story · Faults: changed_load · ")

    def test_a_failed_run_keeps_the_last_story(self):
        page = self.page
        self.open()
        self.run_to_the_end()
        cause = "RuntimeError: The disk is full."
        self.runner = lambda *_: container.Outcome("exited", 1, log=f"Something before\n{cause}\n")
        page.click("#run")
        expect(page.locator("#told")).to_have_text(
            f"There is no new result. The program exited with status 1. {cause}", timeout=WAIT)
        expect(page.locator("#verdict")).to_contain_text("✓ Readers saw only whole windows")
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_contain_text("Something before")
        page.reload()  # The form keeps the failed run, so the page must say whose story it shows.
        expect(page.locator("#told")).to_have_text(
            f"There is no new result. The program exited with status 1. {cause} The story is from the run before it.",
            timeout=WAIT)
        page.click("#end")
        expect(page.locator("#verdict")).to_contain_text("✓ Readers saw only whole windows")

    def test_a_first_run_that_failed_is_still_told_after_a_reload(self):
        self.runner = lambda *_: container.Outcome("exited", 1, log="RuntimeError: The disk is full.\n")
        self.open()
        failed = "There is no new result. The program exited with status 1. RuntimeError: The disk is full."
        self.page.click("#run")
        expect(self.page.locator("#told")).to_have_text(failed, timeout=WAIT)
        self.page.reload()
        expect(self.page.locator("#told")).to_have_text(failed, timeout=WAIT)

    def held_run(self):
        """Start a run that ends only when the test allows it."""
        go = threading.Event()
        self.addCleanup(go.set)
        self.runner = lambda *arguments: (go.wait(300), local(*arguments))[1]
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text("running in a new container", timeout=WAIT)
        return go

    def test_a_run_keeps_its_prediction_and_its_sign(self):
        page = self.page
        self.open()
        self.run_to_the_end()
        page.select_option("[name=switch]", "copy")
        page.select_option("[name=prediction]", "right")
        go = self.held_run()
        page.select_option("[name=prediction]", "wrong")
        page.click("#back")  # The old story stays usable, but it must not hide the active run.
        expect(page.locator("#running")).to_have_text("A run is active. Everything below is from the run before it.")
        expect(page.locator("#run")).to_have_attribute("aria-disabled", "true")
        expect(page.locator("#run")).to_have_text("Running…")
        go.set()
        expect(page.locator("#running")).to_be_hidden(timeout=WAIT)
        expect(page.locator("#run")).to_have_text("Run")
        expect(page.locator("#run")).to_have_attribute("aria-disabled", "false")
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text(
            "✗ Readers saw a mixture of two releases. You predicted: readers always see one whole, right release.")

    def test_the_end_of_a_run_leaves_a_visitor_in_the_editor(self):
        page = self.page
        self.open()
        go = self.held_run()
        page.click("#edited")
        page.keyboard.type("x")
        go.set()
        expect(page.locator("#told")).to_contain_text(START, timeout=WAIT)
        expect(page.locator("#edited")).to_be_focused()
        expect(page.locator("#edited")).to_be_in_viewport()
        page.keyboard.type("yz")
        self.assertIn("xyz", page.input_value("#edited"))

    def test_an_edited_project_with_unusual_output(self):
        page, project = self.page, self.project
        program, tables = project.read("release.py"), project.read("input/tables.jsonl")
        self.assertEqual(program.count(b"is incomplete. Missing"), 1)
        project.write("release.py", program.replace(
            b"is incomplete. Missing", f"{MARKUP} is incomplete. Missing".encode()))
        self.assertIn(b'"event_id":"D"', tables)
        project.write("input/tables.jsonl", tables.replace(b'"event_id":"D"', f'"event_id":"{MARKUP}"'.encode()))
        self.open()
        page.uncheck("[name=changed_artifact]")  # It would look for award D.
        self.run_to_the_end()
        expect(page.locator("#verdict")).to_have_text("✗ Readers saw something that fits no release.")
        expect(page.locator("#changed")).to_be_visible()
        expect(page.locator("#explained")).to_be_hidden()
        page.select_option("#file", "project/release.py")
        expect(page.locator("#source")).to_contain_text(MARKUP)
        refusal, reader = 0, 0
        for _ in range(int(page.get_attribute("#step", "max")) - 1):
            refusal += "refuses" in page.inner_text("#told") and MARKUP in page.inner_text("#told")
            reader += MARKUP in page.inner_text("#reader")
            for width in (320, 1366):
                page.set_viewport_size({"width": width, "height": 900})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
            page.click("#back")
        self.assertGreater(refusal, 0)
        self.assertGreater(reader, 0)
        expect(page.locator("#story img")).to_have_count(0)  # It stays text.

    def test_a_program_that_publishes_something_else(self):
        self.runner = guest(complete(rows=[{"team": 1, "total": 2}]))
        self.open()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text("publishes something else", timeout=WAIT)
        self.page.reload()
        expect(self.page.locator("#told")).to_have_text(
            "The last local result cannot be shown. This program publishes something else.", timeout=WAIT)
        expect(self.page.locator("#run")).to_be_enabled(timeout=WAIT)

    def test_a_reload_during_a_run_waits_for_its_result(self):
        page, go = self.page, threading.Event()
        self.addCleanup(go.set)
        self.open()
        self.runner = lambda *arguments: (go.wait(300), local(*arguments))[1]
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("running in a new container", timeout=WAIT)
        while not self.lab.view()["active"]:  # The request must reach the server before the page goes away.
            page.wait_for_timeout(50)
        page.reload()
        waiting = "A run is still active. Its result will appear here."
        expect(page.locator("#told")).to_have_text(waiting, timeout=WAIT)
        page.press("#run", "Enter")  # It must not start another one.
        expect(page.locator("#told")).to_have_text(waiting)
        go.set()
        expect(page.locator("#told")).to_contain_text(START, timeout=WAIT)
        self.assertEqual(len(self.project.runs(9)), 1)

    def test_a_runner_that_stops_answering(self):
        self.runner = lambda *arguments: container.Outcome("timed_out")
        self.open()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_have_text(
            "There is no new result. The run exceeded its time limit.", timeout=WAIT)
        self.server.shutdown()
        self.server.server_close()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_have_text(
            "There is no new result. The local runner does not answer.", timeout=WAIT)

    def test_an_unavailable_workspace_is_not_shown_as_a_recording(self):
        self.server.labs = {"release": (None, "The local workspace could not be opened.")}
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/release.html")
        expect(self.page.locator("#mode")).to_have_text(
            "The local runner is unavailable. The local workspace could not be opened.", timeout=WAIT)
        expect(self.page.locator("#run")).to_be_disabled()
        self.server.labs = {}
        self.open()
        expect(self.page.locator("#mode")).to_contain_text("starts no container")

    def test_wide_text_fits_every_screen(self):
        page = self.page
        self.open()
        page.select_option("[name=restore]", "repeat_build")
        self.run_to_the_end()
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)


if __name__ == "__main__":
    unittest.main(verbosity=2)
