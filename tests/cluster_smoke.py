"""Drive the cluster page against a real loopback server. The runs replay recorded rows instead of building a cluster."""

import copy
import functools
import json
import tempfile
import threading
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from cluster.lab import ClusterLab
from lakehouse.runner.server import LocalServer, NotebookHandler
from scripts.build_site import build
from tests.cluster_page_support import LocalCase, lines_of, recorded, story_of
from tests.workspace_support import WIDE_TEXT, complete, guest
from workspace_runner.container import Outcome

SAFE = {"incident": "state", "state": "own_state", "slip": False, "rights": "none", "ledger": "volume", "restart": "process", "teardown": "destroy"}


class QuietNotebook(NotebookHandler):
    def log_message(self, format_string, *args):
        pass


class ClusterPage(LocalCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "site"
        build(cls.site)
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        super().setUp()
        self.lab = ClusterLab(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.lab.workspace.project("rewards-cluster")
        self.server = LocalServer(
            ("127.0.0.1", 0), functools.partial(QuietNotebook, directory=str(self.site.resolve())))
        self.addCleanup(self.server.server_close)
        self.server.labs = {"cluster": (self.lab, None)}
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
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/cluster.html")
        expect(self.page.locator("#run")).to_be_enabled(timeout=30_000)  # A busy disk is slow to create the project.

    def choose(self, **choices):
        for name, value in choices.items():
            field = self.page.locator(f"[name={name}]")
            field.set_checked(value) if isinstance(value, bool) else field.select_option(value)

    def run_to_the_end(self):
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text("The administrator prepares both environments", timeout=20_000)
        self.page.click("#end")

    def plays(self, edit):
        """Let the runner send recorded rows after somebody has changed them, as a changed project could."""
        def run(store_id, run_id, payload, limits, cancel, on_line):
            datasets = copy.deepcopy(story_of(json.loads(payload)["parameters"]))
            edit(datasets)
            for line in lines_of(datasets):
                on_line(line)
            return Outcome("exited", 0)
        self.runner = run

    def held_run(self, steps=0):
        """Start a run that sends so many steps and then waits until the test lets it go on, or somebody cancels it."""
        go, sent = threading.Event(), threading.Event()
        self.addCleanup(go.set)

        def run(store_id, run_id, payload, limits, cancel, on_line):
            lines = lines_of(story_of(json.loads(payload)["parameters"]))
            for line in lines[:2 + steps]:
                on_line(line)
            sent.set()
            while not go.wait(0.02):
                if cancel.is_set():
                    return Outcome("cancelled")
            for line in lines[2 + steps:]:
                on_line(line)
            return Outcome("exited", 0)
        self.runner = run
        self.page.click("#run")
        self.assertTrue(sent.wait(20))
        return go

    def test_a_local_run_is_shown_and_survives_a_reload(self):
        page, asked = self.page, []
        self.open()
        expect(page.locator("#mode")).to_contain_text("builds a real cluster")
        expect(page.locator("#told")).to_have_text("Predict the result, then run.")
        expect(page.locator("[name=state]")).to_have_value("own_state")  # What the project holds.
        page.on("request", lambda request: request.url.endswith("/run") and asked.append(request.post_data_json))
        self.choose(slip=True, incident="restart", ledger="empty_dir", restart="pod", prediction="kept")
        expect(page.locator("[name=slip]")).to_be_hidden()
        page.click("#run")
        expect(page.locator("#told")).to_contain_text("Terraform adds 18 objects.", timeout=20_000)
        # A decision of another incident goes along with its safe value.
        self.assertEqual(asked, [{"project": "rewards-cluster", "cancel_after_rows": 0, **SAFE, "incident": "restart", "ledger": "empty_dir", "restart": "pod"}])
        expect(page.locator("#step")).to_be_focused()
        page.press("#step", "End")
        expect(page.locator("#verdict")).to_have_text("✗ Staging shows 17 points instead of 25. You predicted: All 25 points stay.")
        expect(page.locator("#part tr").nth(2)).to_have_text("Directly after itnothingnothing")
        expect(page.locator("#explained")).to_be_visible()
        page.select_option("#file", "manifest")
        self.assertEqual(json.loads(page.inner_text("#source"))["parameters"]["ledger"], "empty_dir")
        page.reload()
        expect(page.locator("[name=incident]")).to_have_value("restart")
        expect(page.locator("[name=restart]")).to_have_value("pod")
        expect(page.locator("[name=state]")).to_be_hidden()
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✗ Staging shows 17 points instead of 25.")

    def test_a_run_says_its_step_and_can_be_cancelled(self):
        page = self.page
        self.open()
        self.choose(incident="theft", rights="edit")
        self.run_to_the_end()
        go = self.held_run(3)
        running = page.locator("#running")
        expect(running).to_have_text("3 of 5 steps are finished. Now: A stranger runs code inside the worker of staging and tries the doors of the cluster. "
                                     "Everything below is from the run before it.")
        expect(page.locator("#told")).to_have_text("A real cluster is being built for this run. This takes one to three minutes.")
        expect(page.locator("#run")).to_have_attribute("aria-disabled", "true")
        page.click("#cancel")
        expect(page.locator("#told")).to_have_text("There is no new result. The run was cancelled.", timeout=20_000)
        expect(page.locator("#busy")).to_be_hidden()
        expect(page.locator("#run")).to_be_focused()
        expect(page.locator("#run")).to_have_text("Run")
        expect(page.locator("#verdict")).to_contain_text("Doors of staging have opened")  # The old story stays.
        self.assertFalse(go.is_set())
        page.reload()
        expect(page.locator("#told")).to_have_text("There is no new result. The run was cancelled. The story is from the run before it.")

    def test_a_reload_during_a_run_waits_for_its_result(self):
        page = self.page
        self.open()
        go = self.held_run(1)
        page.reload()
        expect(page.locator("#told")).to_have_text("A run is still active. Its result will appear here.", timeout=20_000)
        expect(page.locator("#running")).to_have_text("1 of 4 steps is finished. Now: Somebody builds production from its own folder.")
        page.press("#run", "Enter")  # It must not start another one.
        expect(page.locator("#told")).to_have_text("A run is still active. Its result will appear here.")
        go.set()
        expect(page.locator("#told")).to_contain_text("The administrator prepares", timeout=20_000)
        self.assertEqual(len(self.project.runs(9)), 1)

    def test_a_run_keeps_its_prediction_and_leaves_a_visitor_alone(self):
        page = self.page
        self.open()
        self.choose(prediction="both")
        go = self.held_run(2)
        self.choose(prediction="lost")
        page.focus("#file")
        go.set()
        expect(page.locator("#told")).to_contain_text("The administrator prepares", timeout=20_000)
        expect(page.locator("#file")).to_be_focused()
        page.click("#end")
        expect(page.locator("#verdict")).to_have_text("✓ Both environments run side by side. You predicted this.")

    def test_a_failed_run_names_its_reason(self):
        page = self.page
        self.open()
        self.runner = lambda *_: Outcome("exited", 1, log="$ cd platform && terraform apply\nApply complete!\n\nThe workers did not come to rest.\n")
        page.click("#run")
        failed = "There is no new result. The program exited with status 1. The workers did not come to rest."
        expect(page.locator("#told")).to_have_text(failed)
        page.select_option("#file", "log")
        expect(page.locator("#source")).to_contain_text("$ cd platform && terraform apply")
        page.reload()
        expect(page.locator("#told")).to_have_text(failed)
        # A refusal of the host has nothing to do with the last line of the log.
        problem = "Docker is not running, or an image is missing. Get it with: docker build --tag studio-cluster-tools:1 cluster/images/tools"
        self.runner = lambda *_: Outcome("rejected", error=ValueError(problem), log="Apply complete!\n")
        page.click("#run")
        expect(page.locator("#told")).to_have_text("There is no new result. " + problem)
        self.runner = lambda *_: Outcome("timed_out")
        page.click("#run")
        expect(page.locator("#told")).to_have_text("There is no new result. The run exceeded its time limit.")
        self.server.shutdown()
        self.server.server_close()
        page.click("#run")
        expect(page.locator("#told")).to_have_text("There is no new result. The local runner does not answer.")

    def test_a_changed_project_is_shown_but_not_explained(self):
        page = self.page
        self.project.write("rewards/main.tf", self.project.read("rewards/main.tf") + b"# changed by the learner\n")

        def edit(datasets):
            """Another worker writes one more award, and the project has one more object in each room and no state."""
            for row in datasets["seen"]:
                row["objects"].append(["Job", "<b>report</b>", 1])
                if row["worker"] and row["step"] == 5:
                    row["awards"].append({"event_id": "<i>D</i>", "player": 1, "points": 3})
            del datasets["states"]

        self.plays(edit)
        self.open()
        self.choose(incident="restart")
        self.run_to_the_end()
        # judge() wants exactly the awards of the source, so production is not as it was.
        expect(page.locator("#verdict")).to_have_text("✗ The story ended in another way than the exercise knows.")
        expect(page.locator("#report .bad").first).to_have_text("✗ 4 awards, 28 points, not as before")
        expect(page.locator(".room").first.locator(".things")).to_contain_text("<b>report</b>")
        expect(page.locator(".beads").first).to_contain_text("<i>D</i>")
        expect(page.locator("#states")).to_be_empty()
        expect(page.locator("#changed")).to_be_visible()
        expect(page.locator("#explained")).to_be_hidden()
        page.select_option("#file", "project/rewards/main.tf")
        expect(page.locator("#source")).to_contain_text("# changed by the learner")

    def test_a_story_with_fewer_steps(self):
        """The page takes the steps as they come, and says nothing about one that is not there."""
        def edit(datasets):
            for name in ("steps", "seen", "states"):
                datasets[name] = [row for row in datasets[name] if row["step"] in (1, 2, 3)]

        self.plays(edit)
        self.open()
        self.run_to_the_end()
        expect(self.page.locator("#position")).to_have_text("3 / 3")
        expect(self.page.locator("#verdict")).to_have_text("✗ The story ended in another way than the exercise knows.")

    def test_a_project_that_publishes_something_else(self):
        self.runner = guest(complete(rows=[{"team": 1, "total": 2}]))
        self.open()
        self.page.click("#run")
        expect(self.page.locator("#told")).to_contain_text("This project publishes something else.")
        self.page.reload()
        expect(self.page.locator("#told")).to_have_text("The last local result cannot be shown. This project publishes something else.")
        expect(self.page.locator("#run")).to_be_enabled(timeout=30_000)

    def test_a_choice_by_hand_stays_selected(self):
        page = self.page
        self.project.write("parameters.json", self.project.read("parameters.json").replace(b'"volume"', b'"mine"').replace(b'"incident": "state"', b'"incident": "restart"'))
        self.open()
        expect(page.locator("[name=ledger] option").last).to_have_text("mine (stored)")
        expect(page.locator("[name=ledger]")).to_have_value("mine")
        self.runner = lambda store_id, run_id, payload, *rest: recorded(store_id, run_id, payload.replace(b'"ledger": "mine"', b'"ledger": "volume"'), *rest)
        self.run_to_the_end()
        expect(page.locator("#shown")).to_contain_text("mine (stored)")
        expect(page.locator("#verdict")).to_have_text("✓ All awards are there: 25 points.")
        expect(page.locator("#explained")).to_be_hidden()  # The exercise knows nothing about this design.

    def test_the_picture_joins_the_last_run(self):
        page = self.page
        self.open()
        page.locator(".sc-choice").nth(1).click()
        one, each = (page.locator(".sc-tools").get_by_role("button", name=name) for name in ("one for both", "one for each"))
        expect(one).to_have_attribute("aria-pressed", "true", timeout=5_000)
        expect(page.locator("[name=state]")).to_have_value("own_state")  # An answer keeps what the project holds.
        self.choose(state="workspaces")
        expect(one).to_have_attribute("aria-pressed", "true")  # The picture cannot draw this one.
        self.choose(state="own_state")
        expect(each).to_have_attribute("aria-pressed", "true")
        self.run_to_the_end()
        page.reload()
        expect(each).to_have_attribute("aria-pressed", "true")
        expect(page.locator("[name=state]")).to_have_value("own_state")

    def test_an_unavailable_workspace_is_not_shown_as_a_recording(self):
        self.server.labs = {"cluster": (None, "The local workspace could not be opened.")}
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/cluster.html")
        expect(self.page.locator("#mode")).to_have_text("The local runner is unavailable. The local workspace could not be opened.")
        expect(self.page.locator("#run")).to_be_disabled()
        self.server.labs = {}
        self.open()
        expect(self.page.locator("#mode")).to_contain_text("builds no cluster")

    def test_wide_text_fits_every_screen(self):
        page = self.page
        self.open()
        self.choose(incident="theft", rights="cluster_admin")
        self.run_to_the_end()
        page.add_style_tag(content=WIDE_TEXT)
        for step in ("#end", "#back"):
            if page.locator(step).is_enabled():
                page.click(step)
            for width in (320, 390, 768, 1366):
                page.set_viewport_size({"width": width, "height": 900})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)


if __name__ == "__main__":
    unittest.main(verbosity=2)
