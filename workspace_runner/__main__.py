"""Manage local projects from the command line."""

import argparse
import json
import sys
from pathlib import Path

from workspace_runner import container, runs
from workspace_runner.lab import Lab, fixture_files, summarize
from workspace_runner.store import Busy, Workspace

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / ".workspaces"
COMMANDS = {
    "create": "Create a project from the rewards fixture",
    "run": "Run the working files. Press Ctrl+C to cancel",
    "show": "Verify and print the current snapshot",
    "runs": "List every attempt",
    "restore": "Replace the working files with a snapshot",
    "recover": "Clean up after a killed host process",
}


def limits_of(name):
    """Return the limits of the exercise that owns a project, because they can be higher than the defaults."""
    from ingestion.lab import IngestionLab
    from warehouse.lab import WarehouseLab
    return next((lab.limits for lab in (Lab, IngestionLab, WarehouseLab) if name in lab.names), None)


def perform(arguments):
    workspace = Workspace(arguments.root)
    if arguments.command == "create":
        workspace.create(arguments.project, fixture_files())
        return {"created": arguments.project}
    project = workspace.project(arguments.project, limits_of(arguments.project))
    if arguments.command == "run":
        cancel = runs.Cancellation()
        runs.on_stop(lambda _: cancel.set())
        return runs.execute(project, cancel=cancel,
                            observer=lambda progress: runs.announce(json.dumps(progress), sys.stderr))
    if arguments.command == "show":
        manifest, _, datasets = project.snapshot()
        return {"manifest": manifest, "summary": summarize(datasets), "datasets": datasets}
    if arguments.command == "runs":
        return project.runs()
    if arguments.command == "restore":
        return {"restored": arguments.run_id, "replaced_files": project.restore(arguments.run_id)}
    settled = project.recover(container.remove)
    return {"settled": settled, "removal_not_confirmed": project.unconfirmed()}


def main():
    parser = argparse.ArgumentParser(prog="workspace_runner", description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="Workspace directory")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in COMMANDS.items():
        command = commands.add_parser(name, help=text)
        command.add_argument("project")
        if name == "restore":
            command.add_argument("run_id")
    arguments = parser.parse_args()
    try:
        result = perform(arguments)
    except (ValueError, OSError, Busy) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, indent=2))
    if arguments.command == "run" and result["manifest"]["status"] != "succeeded":
        sys.exit(1)


if __name__ == "__main__":
    main()
