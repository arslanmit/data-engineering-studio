"""Drive the metrics page against a real loopback server. The runs replay recorded rows instead of starting dbt."""

import functools
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from lakehouse.runner.server import LocalServer, NotebookHandler
from metrics.lab import REFUNDS, MetricsLab, read_lines
from scripts.build_site import build
from tests.metrics_support import LocalCase, recorded, story_of
from tests.warehouse_support import file_of
from tests.workspace_support import WIDE_TEXT, complete, guest
from workspace_runner import container, runs


class QuietNotebook(NotebookHandler):
    def log_message(self, format_string, *args):
        pass


class MetricsPage(LocalCase):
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
        self.lab = MetricsLab(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.lab.workspace.project("rewards-metrics")
        self.server = LocalServer(
            ("127.0.0.1", 0), functools.partial(QuietNotebook, directory=str(self.site.resolve())))
        self.addCleanup(self.server.server_close)
        self.server.labs = {"metrics": (self.lab, None)}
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
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/metrics.html")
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
        page.uncheck("[name=split_refund]")
        page.select_option("[name=export]", "append")
        page.select_option("[name=prediction]", "right")
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("Build 1 reads loads 1 to 8.")
        expect(page.locator("#step")).to_be_focused()
        page.press("#step", "End")
        expect(page.locator("#verdict")).to_have_text("✗ Only SQL is right. You predicted: both reports are right.")
        expect(page.locator("#totals")).to_contain_text("✗ 12 points12 per player")
        page.select_option("#file", "manifest")
        self.assertEqual(json.loads(page.inner_text("#source"))["parameters"]["export"], "append")
        page.reload()
        expect(page.locator("[name=export]")).to_have_value("append")
        expect(page.locator("[name=split_refund]")).not_to_be_checked()
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ Only SQL is right.")

    def test_the_picture_joins_the_last_run(self):
        """The page brings the choices of the last run back. The picture offers one of them too and must not take it back."""
        page = self.page
        self.open()
        page.locator(".sc-choice").first.click()
        page.select_option("[name=refunds]", "arrival_day")
        self.run_to_the_end()
        for change in ("arrival_day", "drop_award"):
            page.reload()
            expect(page.locator("#told")).to_contain_text("Build 1 reads")
            expect(page.locator(".sc-tools").get_by_role("button", name="on the day it arrives" if change == "arrival_day" else "on the day of its award")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("[name=refunds]")).to_have_value(change)
            page.select_option("[name=refunds]", "drop_award")
            self.run_to_the_end()

    def test_a_cohort_without_its_first_day_is_still_there(self):
        """The job adds only new days. So the file can know a later day of a cohort and not the first one."""
        page = self.page
        self.open()
        page.select_option("[name=refunds]", "drop_award")
        page.select_option("[name=export]", "append")
        self.run_to_the_end()
        row = page.locator("#file-report tr").filter(has=page.locator("th span", has_text="6 January"))
        expect(row.locator("th small")).to_have_text("without day 0")
        expect(row.locator("td b").last).to_have_text("2")

    def test_a_total_that_sql_reports_wrong(self):
        """The days of SQL are right, and its own totals are not. The project says so, and the page as well."""
        def broken(settings):
            datasets = story_of(settings)
            reports = [{**report, "cohort_total": [{**row, "net_points": row["gross_points"]} for row in report["cohort_total"]]} for report in datasets["reports"]]
            return {**datasets, "reports": reports}

        self.open()
        with patch("tests.metrics_support.story_of", broken):
            self.run_to_the_end()
        page = self.page
        expect(page.locator("#verdict")).to_have_text("✗ Only the file is right.")
        expect(page.locator("#totals tr").nth(1)).to_have_text("4 January8 points8 per player✗ 13 points8 per player8 points8 per player")
        expect(page.locator("#cells")).to_contain_text("But SQL reports wrong totals for 2 cohorts.")
        expect(page.locator("#told")).to_contain_text("The file has the same days, but SQL reports other totals for 2 cohorts.")
        expect(page.locator("#answers .bad")).to_have_text("✗ The same on every day, but the totals of 2 cohorts differ")

    def test_a_total_that_sql_reports_twice(self):
        """A changed model can give a cohort two totals. The table shows both, and not only the first one."""
        def twice(settings):
            datasets = story_of(settings)
            reports = [{**report, "cohort_total": [{**report["cohort_total"][0], "net_points": 12}, *report["cohort_total"]]} for report in datasets["reports"]]
            return {**datasets, "reports": reports}

        self.open()
        with patch("tests.metrics_support.story_of", twice):
            self.run_to_the_end()
        expect(self.page.locator("#verdict")).to_have_text("✗ Only the file is right.")
        expect(self.page.locator("#totals tr").nth(1).locator("td").nth(1)).to_have_text("✗ 12 points + 8 pointsin 2 rows")
        # It is still one cohort.
        expect(self.page.locator("#cells")).to_contain_text("But SQL reports wrong totals for 1 cohort.")
        expect(self.page.locator("#answers .bad")).to_have_text("✗ The same on every day, but the totals of 1 cohort differ")

    def test_a_failed_run_keeps_the_last_story(self):
        page = self.page
        self.open()
        self.run_to_the_end()
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_contain_text("No log is available")
        cause = "RuntimeError: Build 4 is not published, because the file and the SQL report differ in 4 numbers."
        self.runner = lambda *_: container.Outcome("exited", 1, log=f"Traceback (most recent call last):\n{cause}\n")
        page.click("#run")
        expect(page.locator("#told")).to_have_text(f"There is no new result. The program exited with status 1. {cause}")
        expect(page.locator("#source")).to_contain_text("Traceback")
        expect(page.locator("#verdict")).to_have_text("✓ Both reports are right.")  # The story is still at its end.
        page.reload()  # The form keeps the failed run, so the page must say whose story it shows.
        expect(page.locator("#told")).to_have_text(
            f"There is no new result. The program exited with status 1. {cause} The story is from the run before it.")
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✓ Both reports are right.")

    def test_a_first_run_that_failed_is_still_told_after_a_reload(self):
        self.runner = lambda *_: container.Outcome("exited", 1, log="RuntimeError: The disk is full.\n")
        self.open()
        failed = "There is no new result. The program exited with status 1. RuntimeError: The disk is full."
        self.page.click("#run")
        expect(self.page.locator("#told")).to_have_text(failed)
        self.page.reload()
        expect(self.page.locator("#told")).to_have_text(failed)

    def held_run(self):
        """Start a run that ends only when the test allows it."""
        go = threading.Event()
        self.addCleanup(go.set)
        self.runner = lambda *arguments: (go.wait(20), recorded(*arguments))[1]
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text("dbt is building in a new container")
        return go

    def test_a_run_keeps_its_prediction_and_its_sign(self):
        page = self.page
        self.open()
        self.run_to_the_end()
        page.select_option("[name=export]", "append")
        page.select_option("[name=prediction]", "right")
        go = self.held_run()
        page.select_option("[name=prediction]", "file")
        page.click("#back")  # The old story stays usable, but it must not hide the active run.
        expect(page.locator("#running")).to_have_text("A run is active. Everything below is from the run before it.")
        expect(page.locator("#run")).to_have_attribute("aria-disabled", "true")
        expect(page.locator("#run")).to_have_text("Running…")
        go.set()
        expect(page.locator("#running")).to_be_hidden(timeout=20_000)
        expect(page.locator("#run")).to_have_text("Run")
        expect(page.locator("#run")).to_have_attribute("aria-disabled", "false")
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ Only SQL is right. You predicted: both reports are right.")

    def test_the_end_of_a_run_leaves_a_visitor_in_the_editor(self):
        page = self.page
        self.open()
        go = self.held_run()
        page.click("#sql")
        page.keyboard.type("x")
        go.set()
        expect(page.locator("#told")).to_contain_text("Build 1 reads", timeout=20_000)
        expect(page.locator("#sql")).to_be_focused()
        expect(page.locator("#sql")).to_be_in_viewport()
        page.keyboard.type("yz")
        self.assertIn("xyz", page.input_value("#sql"))

    def test_a_missing_image_is_named(self):
        def missing(runtime):
            raise ValueError(f"Nobody has built the image {runtime.image} yet. Build it with: {runtime.build}")

        self.open()
        with patch("workspace_runner.container.pin", missing):
            self.page.click("#run")
            expect(self.page.locator("#told")).to_contain_text("docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt")

    def test_a_changed_project_is_compared_but_not_explained(self):
        page, refunds = self.page, read_lines(self.project.read(REFUNDS))
        self.project.write(REFUNDS, file_of([{**refund, "points": 3} if refund["refund_id"] == "R5" else refund for refund in refunds]))
        model = "models/metrics/cohort_day.sql"
        self.project.write(model, self.project.read(model) + b"-- changed by the learner\n")
        self.open()
        self.run_to_the_end()
        # The recorded rows take 4 points back, but this source says 3.
        expect(page.locator("#verdict")).to_have_text("✗ Both are wrong, and they agree.")
        expect(page.locator("#totals")).to_contain_text("9 points9 per player✗ 8 points8 per player")
        expect(page.locator("#changed")).to_be_visible()
        expect(page.locator("#explained")).to_be_hidden()
        page.select_option("#file", "project/" + model)
        expect(page.locator("#source")).to_contain_text("-- changed by the learner")
        self.assertIn("-- changed by the learner", page.input_value("#sql"))

    def test_a_file_that_nobody_can_read(self):
        def broken(settings):
            datasets = story_of(settings)
            return {**datasets, "exports": [{**file, "text": "nothing"} for file in datasets["exports"]]}

        self.open()
        with patch("tests.metrics_support.story_of", broken):
            self.run_to_the_end()
        page = self.page
        expect(page.locator("#verdict")).to_have_text("✗ Only SQL is right.")
        expect(page.locator("#told")).to_contain_text("Nobody can read the file.")
        expect(page.locator("#file-report")).to_have_text("This file cannot be read.")
        expect(page.locator("#answers .bad")).to_have_text("✗ The file cannot be read")
        page.select_option("#file", "csv")
        expect(page.locator("#source")).to_contain_text("# build 4\nnothing")

    def test_a_choice_of_the_learner_stays_selected(self):
        page = self.page
        choices = json.loads(self.project.read("choices.json"))
        choices["refunds"]["mine"] = {"models/metrics/cohort_day.sql": "designs/join_first.sql"}
        self.project.write("choices.json", json.dumps(choices).encode())
        self.project.write("parameters.json", self.project.read("parameters.json").replace(b'"award_day"', b'"mine"'))
        self.open()
        expect(page.locator("[name=refunds] option").last).to_have_text("mine (stored)")
        self.runner = lambda store_id, run_id, payload, *rest: recorded(
            store_id, run_id, payload.replace(b'"refunds": "mine"', b'"refunds": "join_first"'), *rest)
        self.run_to_the_end()
        expect(page.locator("#shown")).to_contain_text("mine (stored)")
        expect(page.locator("#verdict")).to_have_text("✗ Both are wrong, and they agree.")
        page.reload()
        expect(page.locator("[name=refunds]")).to_have_value("mine")

    def test_settings_by_hand_get_a_verdict_and_no_explanation(self):
        """The form does not offer this clock. The page still compares the reports, but the exercise explains nothing about it."""
        page, usual = self.page, self.project.read("parameters.json")
        self.project.write("parameters.json", usual.replace(b'"istanbul"', b'"kolkata"'))
        self.open()
        self.runner = lambda store_id, run_id, payload, *rest: recorded(store_id, run_id, payload.replace(b'"kolkata"', b'"istanbul"'), *rest)
        self.run_to_the_end()
        expect(page.locator("#verdict")).to_have_text("✓ Both reports are right.")
        expect(page.locator("#changed")).to_be_visible()
        expect(page.locator("#explained")).to_be_hidden()

    def test_a_run_of_several_stories_is_named(self):
        """The page shows one story with one file for each build. Another mode publishes more, and gets no verdict."""
        self.project.write("parameters.json", self.project.read("parameters.json").replace(b'"story"', b'"every_clock"'))
        self.open()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_have_text(re.compile("^There is no new result. This run told several stories"))
        expect(self.page.locator("#result")).to_be_hidden()

    def test_a_reload_during_a_run_waits_for_its_result(self):
        page = self.page
        self.open()
        go = self.held_run()
        while not self.lab.view()["active"]:  # The request must reach the server before the page goes away.
            page.wait_for_timeout(50)
        page.reload()
        expect(page.locator("#told")).to_have_text("A run is still active. Its result will appear here.")
        page.press("#run", "Enter")  # It must not start another one.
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
        expect(self.page.locator("#run")).to_be_enabled(timeout=30_000)

    def test_an_unavailable_workspace_is_not_shown_as_a_recording(self):
        self.server.labs = {"metrics": (None, "The local workspace could not be opened.")}
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/metrics.html")
        expect(self.page.locator("#mode")).to_have_text(
            "The local runner is unavailable. The local workspace could not be opened.")
        expect(self.page.locator("#run")).to_be_disabled()
        self.server.labs = {}
        self.open()
        expect(self.page.locator("#mode")).to_contain_text("starts no container")

    def test_wide_text_fits_every_screen(self):
        page = self.page
        self.open()
        page.select_option("[name=day]", "session")
        self.run_to_the_end()
        page.click("#back")
        page.add_style_tag(content=WIDE_TEXT)
        for width in (320, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)


if __name__ == "__main__":
    unittest.main(verbosity=2)
