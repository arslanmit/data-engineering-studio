"""Replay a Terraform release and verify the recorded steps."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

from infra.release.api import Terraform, run


ADDRESS = "module.release.local_file.manifest"


def manifest(workdir, values, artifact):
    terraform = Terraform(workdir, values, artifact)
    terraform.init()
    terraform.plan("release.tfplan", 2)
    plan = terraform.json("show", "-json", "release.tfplan")
    change = next(change for change in plan["resource_changes"] if change["address"] == ADDRESS)
    assert change["change"]["actions"] == ["create"]
    terraform.apply("release.tfplan")
    expected = {**artifact, "environment": values["environment"]}
    assert json.loads((workdir / "release.json").read_text()) == expected
    assert terraform.json("output", "-json", "manifest") == expected
    assert terraform.call("state", "list").splitlines() == [ADDRESS]
    terraform.plan("unchanged.tfplan", 0)
    return terraform


def lifecycle(artifact_file):
    parsed = json.loads(artifact_file.read_text(encoding="utf-8"))
    artifact = {name: parsed[name] for name in ("players", "points")}
    if any(type(value) is not int or value < 0 for value in artifact.values()):
        raise ValueError("The Scala artifact needs non-negative integer metrics.")
    thresholds = {"min_players": 2, "min_points": 25}
    with tempfile.TemporaryDirectory(prefix="studio-release-") as scratch:
        root = Path(scratch)
        development = manifest(root / "development", dict(environment="development", **thresholds), artifact)
        development_state = development.root / "terraform.tfstate"
        previous = development_state.read_bytes()
        development_lineage = json.loads(previous)["lineage"]
        staging = manifest(root / "staging", dict(environment="staging", **thresholds), artifact)
        assert staging.json("state", "pull")["lineage"] != development_lineage
        assert development_state.read_bytes() == previous

        # A simulated operator removes the real provider-managed staging file.
        deploy_file = staging.root / "release.json"
        deploy_file.unlink()
        staging.plan("drift.tfplan", 2, "-refresh-only")
        drift = staging.json("show", "-json", "drift.tfplan")["resource_drift"]
        assert any(item["address"] == ADDRESS and item["change"]["actions"] == ["delete"] for item in drift)
        staging.plan("repair.tfplan", 2)
        staging.apply("repair.tfplan")
        assert json.loads(deploy_file.read_text()) == {**artifact, "environment": "staging"}
        staging.plan("reconciled.tfplan", 0)
        assert development_state.read_bytes() == previous

        gated = Terraform(
            root / "failed-plan", {"environment": "staging", "min_players": artifact["players"] + 1,
                                   "min_points": 25}, artifact,
        )
        gated.init()
        failure = gated.plan("rejected.tfplan", 1)
        assert "below the minimum players or points" in failure
        assert not (gated.root / "release.json").exists()
        graph = development.call("graph")
        assert ADDRESS in graph
        for environment in (staging, development):
            environment.plan("destroy.tfplan", 2, "-destroy")
            environment.apply("destroy.tfplan")
            assert environment.call("state", "list").strip() == ""
            assert not (environment.root / "release.json").exists()

    preview = run('environment = "development"\nmin_players = 2\nmin_points = 25')
    assert "Plan: 1 to add" in preview["output"] and ADDRESS in preview["output"]
    for rejected in ('environment = file("private")', 'min_points = 2\nmin_points = 3',
                     'environment = "production"'):
        try:
            run(rejected)
        except ValueError:
            continue
        raise AssertionError(f"Expected the editor to reject {rejected!r}.")

    return {
        "terraform": json.loads(subprocess.check_output(["terraform", "version", "-json"], text=True))["terraform_version"],
        "artifact": artifact,
        "environments": ["development", "staging"],
        "initial_plan_exit": 2,
        "unchanged_plan_exit": 0,
        "quality_gate_exit": 1,
        "drift_plan_exit": 2,
        "drift": "staging manifest deletion",
        "state_isolated": True,
        "recovered": True,
        "destroyed": True,
        "editor_validated": True,
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run the release checks with assertions enabled.")
    print(json.dumps(lifecycle(Path(sys.argv[1])), sort_keys=True))
