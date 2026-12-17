"""Presenter gateway for the public repository's fixed GitHub-hosted exercises."""

import json
import subprocess

REPO = "arslanmit/data-engineering-studio"
API = f"repos/{REPO}/actions"
WORKFLOW = "remote-exercises.yml"
VERSION = ["-H", "X-GitHub-Api-Version: 2026-03-10"]


def request(path, *, body=None, cancel=False):
    command = ["gh", "api", "--hostname", "github.com", *VERSION, f"{API}/{path}"]
    if body is not None or cancel:
        command += ["--method", "POST"]
    if body is not None:
        command += ["--input", "-"]
    proc = subprocess.run(
        command, input=json.dumps(body) if body is not None else "",
        capture_output=True, text=True, timeout=12, check=True,
    )
    return json.loads(proc.stdout) if proc.stdout.strip() else None


class RemoteExercises:
    def __init__(self, api=request):
        self.api = api
        self.run_id = None
        self.exercise = None

    def status(self):
        if self.run_id is None:
            return {"status": "idle"}
        run = self.api(f"runs/{self.run_id}")
        status = run["status"]
        cleanup = "pending"
        if status == "completed":
            status = run["conclusion"]
            jobs = self.api(f"runs/{self.run_id}/jobs")["jobs"]
            steps = {step["name"]: step["conclusion"] for job in jobs for step in job["steps"]}
            if steps.get("Remove and verify disposable workspace") == "success":
                cleanup = "verified"
            elif steps.get("Prepare disposable workspace") in (None, "skipped"):
                cleanup = "workspace_not_created"
            else:
                cleanup = "unconfirmed"
            if steps.get("Record exercise timeout") == "success":
                status = "timed_out"
        return {
            "status": status, "exercise": self.exercise, "cleanup": cleanup,
            "url": f"https://github.com/{REPO}/actions/runs/{self.run_id}",
            "complete": run["status"] == "completed",
        }

    def handle(self, action, exercise=None):
        if action == "start":
            if exercise not in ("scala", "terraform"):
                raise ValueError("Unknown exercise")
            if self.run_id is not None and not self.status()["complete"]:
                return {"error": "A remote exercise is already active."}
            data = self.api(f"workflows/{WORKFLOW}/dispatches", body={
                "ref": "main", "inputs": {"exercise": exercise, "verification": "normal"},
            })
            run_id = data["workflow_run_id"]
            if type(run_id) is not int or run_id <= 0:
                raise ValueError("Invalid run ID")
            self.run_id, self.exercise = run_id, exercise
            return {"status": "queued", "url": f"https://github.com/{REPO}/actions/runs/{run_id}"}
        if action == "cancel" and self.run_id is not None and not self.status()["complete"]:
            self.api(f"runs/{self.run_id}/cancel", cancel=True)
            return {"status": "cancellation_requested"}
        return self.status()
