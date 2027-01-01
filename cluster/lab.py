"""Describe the exercise with the disposable cluster for the local page and the acceptance check."""

import contextlib
import json
from pathlib import Path

from cluster import runner
from cluster.judge import judge
from cluster.machine import Broken, bury
from workspace_runner import runs
from workspace_runner.lab import EXPECTED, Lab
from workspace_runner.manifest import safe_path
from workspace_runner.store import Busy, ignored

PROJECT = Path(__file__).parent / "project"


def project_files():
    """Read the project. Terraform's files have endings that the older exercises do not know."""
    found = {path.relative_to(PROJECT).as_posix(): path.read_bytes() for path in sorted(PROJECT.rglob("*"))
             if path.is_file() and path.suffix in {".tf", ".py", ".json", ".jsonl"} and not ignored(path.name) and "__pycache__" not in path.parts}
    for name in found:
        safe_path(name)
    return found


CHOICES = {name: tuple(options) for name, options in json.loads((PROJECT / "choices.json").read_text(encoding="utf-8")).items()}
# Which decisions belong to an incident. The others stay safe in its story.
BELONGS = {"state": ("state", "slip"), "theft": ("rights",), "restart": ("ledger", "restart"), "teardown": ("teardown",), "day": ()}
SAFE = {"state": "own_state", "slip": False, "rights": "none", "ledger": "volume", "restart": "process", "teardown": "destroy"}


def told(request):
    """Return the request as its story uses it. A decision that does not belong to the incident counts as the safe one."""
    return {**request, **{name: safe for name, safe in SAFE.items() if name not in BELONGS[request["incident"]]}}


class ClusterLab(Lab):
    names, choices, expected, limits = ("rewards-cluster",), CHOICES, EXPECTED, runner.LIMITS
    files = staticmethod(project_files)

    def summary(self, source, datasets):
        """Say what each environment had to show and what it showed. Return None if the project publishes something else."""
        try:
            files = {name: body.decode("utf-8", "replace") for name, body in source.items()}
            return {**judge(told(json.loads(source["parameters.json"])), datasets, files["input/deliveries.jsonl"]), "files": files}
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, RecursionError):
            return None

    def recover(self):
        """Remove the clusters that a killed process has left behind, with their disks and networks."""
        with contextlib.suppress(Broken, ValueError, OSError):
            bury()
        for name in self.names:
            with contextlib.suppress(Busy, ValueError, OSError):
                self._project(name).recover(runner.remove)

    def run(self, request):
        """Do what the older exercises do, but in a cluster. Their way knows only one container."""
        if not isinstance(request, dict) or set(request) != {"project", "cancel_after_rows", *self.choices} or request["cancel_after_rows"] != 0:
            raise ValueError("Send the project and the exercise parameters.")
        # told() replaces what does not belong to the incident, so ask before it does. The rest may also be a value that the user has stored by hand.
        for name in ["incident", *(name for name in self.choices if request["incident"] in self.choices["incident"] and name not in ("incident", *BELONGS[request["incident"]]))]:
            if not any(type(request[name]) is type(option) and request[name] == option for option in self.choices[name]):
                raise ValueError(f"Choose a listed value for {name}.")
        project, cancel = self._project(request["project"]), runs.Cancellation()
        with self.guard:
            if self.closing:
                raise Busy("The server is stopping.")
            if self.active:
                raise Busy("Wait for the active run to finish.")
            active = self.active = {"project": project.id, "progress": None, "cancel": cancel}

        def observe(progress):
            with self.guard:
                active["progress"] = progress

        try:
            with contextlib.suppress(Broken, ValueError, OSError):
                bury()
            project.finish_restore()  # Another process may have stopped in the middle of one.
            project.recover(runner.remove)  # The recovery of a run would leave networks and disks behind.
            if project.unconfirmed():
                raise Busy("Docker cannot remove an older cluster yet. Try again in a minute.")
            self._configure(project, told(request))
            attempt = runs.execute(project, cancel=cancel, observer=observe, runner=runner.run)
            self.last[project.id] = {"attempt": attempt, "progress": active["progress"]}
            return {"project": self.describe(project)}
        finally:
            with self.guard:
                self.active = None
