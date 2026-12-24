"""Expose the synthetic rewards exercise to the local page and the acceptance check."""

import contextlib
import json
import threading
import time
from pathlib import Path

from workspace_runner import container, runs
from workspace_runner.store import DEFAULT_LIMITS, Busy, Workspace, ignored, settings

FIXTURE = Path(__file__).parent / "fixtures" / "rewards"
PROJECTS = ("rewards-a", "rewards-b")
EXPECTED = {"awards": 3, "players": 2, "points": 25}
DEDUPE_KEYS = ("event_id", "player_points", "none")
PARTITIONS = (1, 2)
SEEDS = (42, 7)
CHOICES = {"seed": SEEDS, "dedupe_key": DEDUPE_KEYS, "partitions": PARTITIONS, "row_delay_ms": (0, 400, 1000)}
HISTORY = 12
SPARE_SECONDS = 2


def fixture_files(folder=FIXTURE):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and p.suffix in {".py", ".sql", ".json", ".jsonl", ".yml"} and not ignored(p.name)}


def parameters_file(seed, **parameters):
    return (json.dumps({"seed": seed, **parameters}, indent=2) + "\n").encode()


def summarize(datasets):
    """Reconcile totals from verified snapshot rows. Return None for output of another exercise."""
    awards = datasets.get("awards", [])
    # Without awards, only quarantined deliveries show that the exercise ran and found none.
    if not datasets.keys() & {"awards", "quarantine"} or not all(
            type(row.get(name)) is int for row in awards for name in ("player", "points")):
        return None
    return {"awards": len(awards), "players": len({row["player"] for row in awards}),
            "points": sum(row["points"] for row in awards)}


class Lab:
    """Run one exercise at a time while the page can still read state and cancel.

    A subclass describes another exercise with the names and methods up to __init__.
    """

    names, choices, expected, limits = PROJECTS, CHOICES, EXPECTED, DEFAULT_LIMITS
    files = staticmethod(fixture_files)

    def summary(self, source, datasets):
        """Reconcile a verified snapshot. The source holds the files that produced it."""
        return summarize(datasets)

    def __init__(self, root):
        runs.identity()  # Read the Git revision now, before a later commit can change it.
        self.workspace = Workspace(root)
        self.guard = threading.Lock()
        self.active = None
        self.closing = False
        self.last = {}  # Each project's latest run in this process, with its log and final progress.
        self.projects()

    def projects(self):
        return [self._project(name) for name in self.names]

    def _project(self, name):
        """Open an exercise project. Create it on first use or after the user deleted its folder."""
        if not isinstance(name, str) or name not in self.names:
            raise ValueError("Choose a listed project.")
        return self.workspace.create(name, self.files(), self.limits, exist_ok=True)

    def recover(self):
        """Settle runs of a stopped process. This can wait for Docker, so the server calls it in the background."""
        for name in self.names:
            # A busy project has a live owner. The page reports other problems when it reads the project.
            with contextlib.suppress(Busy, ValueError, OSError):
                self._project(name).recover(container.remove)

    def progress(self):
        with self.guard:
            return {"active": {key: self.active[key] for key in ("project", "progress")} if self.active else None}

    def view(self):
        return {**self.progress(), "expected": self.expected, "projects": [self.describe(p) for p in self.projects()]}

    def describe(self, project):
        """Read each part separately, so one damaged file cannot hide the rest."""
        errors = {}

        def part(name, read, fallback=None):
            try:
                return read()
            except ValueError as error:
                errors[name] = str(error)
            except OSError:
                errors[name] = "A project file is unavailable."
            return fallback

        def snapshot():
            if project.current() is None:
                return None
            manifest, source, datasets = project.snapshot()
            return {"manifest": manifest, "summary": self.summary(source, datasets), "datasets": datasets}

        parameters, seed = part("files", lambda: settings(project.files()), (None, None))
        limits = part("limits", lambda: project.limits)
        current = part("snapshot", snapshot)
        history = part("history", lambda: project.runs(HISTORY), [])
        shown = [entry["manifest"]["run_id"] for entry in history]
        last = self.last.get(project.id)
        if last and "history" not in errors and shown[:1] != [last["attempt"]["manifest"]["run_id"]]:
            last = None  # Another process has run the project since, or its history was deleted.
        if current and current["manifest"]["run_id"] not in shown:
            history.append({"manifest": current["manifest"], "reason": None, "cleanup": None})
        return {"id": project.id, "seed": seed, "parameters": parameters, "limits": limits, "current": current,
                "runs": history, "last": last, "errors": errors}

    def run(self, request):
        if not isinstance(request, dict) or set(request) != {"project", "cancel_after_rows", *self.choices}:
            raise ValueError("Send the project, exercise parameters and interruption point.")
        project, stop_after = self._project(request["project"]), request["cancel_after_rows"]
        if type(stop_after) is not int or stop_after not in (0, 1, 2):
            raise ValueError("Choose a listed value for cancel_after_rows.")
        cancel = runs.Cancellation()
        with self.guard:
            if self.closing:
                raise Busy("The server is stopping.")
            if self.active:
                raise Busy("Wait for the active run to finish.")
            active = self.active = {"project": project.id, "progress": None, "cancel": cancel}

        def observe(progress):
            with self.guard:
                active["progress"] = progress
            if stop_after and progress["staged_rows"] >= stop_after:
                cancel.set()

        try:
            project.finish_restore()  # Another process may have stopped in the middle of one.
            self._configure(project, request)
            attempt = runs.execute(project, cancel=cancel, observer=observe)
            self.last[project.id] = {"attempt": attempt, "progress": active["progress"]}
            return {"project": self.describe(project)}
        finally:
            with self.guard:
                self.active = None

    def _configure(self, project, request):
        """Save the chosen parameters. Accept a listed value or the one that the user stored by hand."""
        parameters, seed = settings(project.files())
        stored = {"seed": seed, **parameters}
        chosen = {name: request[name] for name in self.choices}
        for name, value in chosen.items():
            allowed = [*self.choices[name], *([stored[name]] if name in stored else [])]
            if not any(type(value) is type(option) and value == option for option in allowed):
                raise ValueError(f"Choose a listed value for {name}.")
        if {**stored, **chosen} != stored:
            project.write("parameters.json", parameters_file(**{**stored, **chosen}))

    def restore(self, request):
        if not isinstance(request, dict) or set(request) != {"project", "run_id"}:
            raise ValueError("Send the project and snapshot.")
        project = self._project(request["project"])
        project.restore(request["run_id"])
        return {"project": self.describe(project)}

    def cancel(self):
        with self.guard:
            if self.active:
                self.active["cancel"].set()
            return {"cancelled": bool(self.active)}

    def close(self):
        """Refuse new runs, cancel the active one and wait until it has settled.

        An earlier exit would strand its container or leave its record open. Every Docker call has a time limit,
        so that part ends. The rest gets a moment and can be left at any point: waiting for a file that another
        process keeps locked, or settling an earlier run, which the next start or run repeats.
        """
        with self.guard:
            self.closing = True
        self.cancel()
        patience = time.monotonic() + SPARE_SECONDS
        while active := self.active:
            if active["cancel"].unsettled:
                patience = time.monotonic() + SPARE_SECONDS
            elif time.monotonic() >= patience:
                break
            time.sleep(0.05)
