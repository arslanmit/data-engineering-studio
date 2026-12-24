"""Describe the release exercise for the local page and the acceptance check."""

from pathlib import Path

from release.project.release import ARTIFACT_CHECKS, RESTORES, SWITCHES, WINDOW_CHECKS
from workspace_runner.lab import EXPECTED, Lab, fixture_files

YES_NO = (True, False)
FAULTS = ("missing_loads", "changed_artifact", "crash")
DESIGNS = {"window_check": WINDOW_CHECKS, "artifact_check": ARTIFACT_CHECKS, "switch": SWITCHES, "restore": RESTORES}
CHOICES = {**dict.fromkeys(FAULTS, YES_NO), **DESIGNS}


def project_files():
    return fixture_files(Path(__file__).parent / "project")


class ReleaseLab(Lab):
    names, choices, expected = ("rewards-release",), CHOICES, EXPECTED
    files = staticmethod(project_files)

    def summary(self, source, datasets):
        """Name what the readers saw at each step, and add the program, because it can be edited.

        A step is wrong if its tables are not those of one whole window, or if its pointer does not fit them.
        Return None if the program publishes something else.
        """
        try:
            import duckdb  # noqa: F401  The warehouse stage needs it.
            from release.reconcile import NOTHING, WINDOW_1, WINDOW_2, contents_of, judge, pointers_fit
        except ImportError:
            raise ValueError("Install requirements.txt to compare a release with its source.") from None
        try:
            views = judge(datasets["seen"], contents_of(datasets))
            steps = [{**{name: step[name] for name in ("step", "phase", "command", "status", "release")}, "view": view,
                      "pointer_fits": fits} for step, view, fits in zip(
                          datasets["seen"], views, pointers_fit(datasets["seen"], views, datasets))]
            wrong = [step["step"] for step in steps
                     if step["view"] not in (NOTHING, WINDOW_1, WINDOW_2) or not step["pointer_fits"]]
            back = [step for step in steps if step["phase"].startswith("restore")]
            restored = bool(back) and steps[-1] is back[-1] and steps[-1]["view"] == WINDOW_1 and all(
                step["pointer_fits"] for step in back)
            files = {name: body.decode("utf-8", "replace") for name, body in source.items()}
            return {"steps": steps, "wrong_steps": wrong, "restored": restored, "files": files}
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            return None
