"""Reproduce the S1 acceptance check with real containers and write its evidence.

Run from the repository root:
    python -m workspace_runner.acceptance --output workspace-evidence.json
"""

import argparse
import hashlib
import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workspace_runner import container, runs
from workspace_runner.lab import (
    DEDUPE_KEYS, EXPECTED, PARTITIONS, SEEDS, fixture_files, parameters_file, summarize,
)
from workspace_runner.manifest import utc_now, validate
from workspace_runner.store import DEFAULT_LIMITS, Workspace, source_digests

RECORD = "python -m workspace_runner.acceptance --output docs/evidence/workspace.json"
CHECKS = (
    "restore_repeats_result", "layout_changes_result_does_not", "cancel_during_write_keeps_snapshot",
    "project_isolation", "resource_limits", "cleanup_after_success", "cleanup_after_timeout",
    "cleanup_after_cancellation", "recovery_after_host_kill",
)
# Exact answers from a restricted container, which holds the supervisor and the program.
# "Not allowed" would also accept an unrelated failure.
RESTRICTED = {
    "user": 65534, "processes": 2, "host_mounts": [], "routes": 0, "capabilities": 0,
    "new_privileges_blocked": True, "neighbor_file": "No such file or directory",
    "docker_socket": "No such file or directory", "shared_memory": "No such file or directory",
    "root_write": "Read-only file system",
    "network": "Network is unreachable",
}
WAIT_SECONDS = 60
TIDY = {"container_removed": True, "staging_removed": True}


def wait_for(condition, message):
    deadline = time.monotonic() + WAIT_SECONDS
    while not (value := condition()):
        if time.monotonic() > deadline:
            raise RuntimeError(message)
        time.sleep(0.02)
    return value


def configure(project, *, seed=42, dedupe_key="event_id", partitions=2, row_delay_ms=0):
    project.write("parameters.json", parameters_file(
        seed, dedupe_key=dedupe_key, partitions=partitions, row_delay_ms=row_delay_ms))


def require(attempt):
    """Stop with the recorded reason if a run that later steps depend on did not succeed."""
    status = attempt["manifest"]["status"]
    if status != "succeeded":
        raise RuntimeError(f"{attempt['reason'] or 'The run ' + status.replace('_', ' ') + '.'}\n{attempt['log']}")
    return attempt


def brief(attempt):
    """Keep reviewable facts and drop captured program diagnostics."""
    return {"manifest": attempt["manifest"], "reason": attempt["reason"], "cleanup": attempt["cleanup"]}


def clean(project, attempt):
    """Inspect the engine and disk independently of the recorded cleanup flags."""
    run_id = attempt["manifest"]["run_id"]
    return (run_id not in container.containers(project.workspace.id).values()
            and not any((project.path / "staging").iterdir()) and attempt["cleanup"] == TIDY)


def succeed(project, tidy):
    """Run to success and inspect the cleanup at once. The next run would remove whatever this one left."""
    attempt = require(runs.execute(project))
    tidy.append(clean(project, attempt))
    return attempt


def interrupted(project, run_id):
    """Read the stored record again. The answer of recover() does not show that it was written."""
    entry = project.runs(1)[0]
    return ((entry["manifest"]["run_id"], entry["manifest"]["status"]) == (run_id, "interrupted")
            and entry["cleanup"] == TIDY)


def prepare_probe(project, neighbor):
    """Replace the program with the probe and tell it where another project's file lives on the host."""
    project.write("main.py", Path(__file__).with_name("probe.py").read_bytes())
    project.write("input/neighbor.txt", str(neighbor).encode())
    return project


def finds(seen, marker):
    return hashlib.sha256(marker.encode()).hexdigest() in seen["markers"]


def isolated(seen, own, other):
    """Require the probe to find its own marker. Only then does missing the other one mean anything."""
    return (finds(seen, own) and not finds(seen, other)
            and all(seen[name] == value for name, value in RESTRICTED.items()))


def limited(seen, limits):
    """Compare what the kernel enforces inside the container (cgroup version 2) with the recorded limits."""
    return seen["limits"] == {"memory.max": str(limits["memory_mb"] * 1024 * 1024),
                              "cpu.max": f"{limits['cpu_percent'] * 1000} 100000", "pids.max": str(limits["pids"])}


def killed_run(project):
    """Kill the host process with SIGKILL while its container is writing."""
    configure(project, row_delay_ms=20_000)
    process = subprocess.Popen(
        [sys.executable, "-m", "workspace_runner", "--root", str(project.workspace.root), "run", project.id],
        cwd=runs.REPOSITORY, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        for line in process.stderr:
            if json.loads(line)["staged_rows"] >= 1:
                break
        else:
            raise RuntimeError("The interrupted run never wrote a row.")
    finally:
        os.kill(process.pid, signal.SIGKILL)
        process.wait()
        process.stderr.close()
    return project.runs(1)[0]["manifest"]["run_id"]


def verify(root):
    checks, facts, tidy = {}, {}, []
    workspace = Workspace(root)
    canaries = {name: f"canary-{secrets.token_hex(16)}" for name in ("rewards-a", "rewards-b")}
    a, b = [workspace.create(name, {**fixture_files(), "input/canary.txt": canaries[name].encode()})
            for name in canaries]

    # Save, damage and restore project A, then repeat the run.
    first = succeed(a, tidy)
    snapshot = first["manifest"]["run_id"]
    original = a.files()
    configure(a, dedupe_key="none")
    changed = succeed(a, tidy)
    a.write("main.py", b"raise SystemExit('damaged working file')\n")
    damaged = runs.execute(a)
    a.restore(snapshot)
    repeated = succeed(a, tidy)
    totals = [summarize(a.snapshot(attempt["manifest"]["run_id"])[2]) for attempt in (first, changed, repeated)]
    checks["restore_repeats_result"] = (
        a.files() == original and totals == [EXPECTED, {"awards": 4, "players": 2, "points": 33}, EXPECTED]
        and damaged["manifest"]["status"] == "failed"
        and repeated["manifest"]["output"]["digest"] == first["manifest"]["output"]["digest"]
        and changed["manifest"]["output"]["digest"] != first["manifest"]["output"]["digest"])
    configure(a, seed=7, partitions=1)
    layout = succeed(a, tidy)
    checks["layout_changes_result_does_not"] = (
        layout["manifest"]["output"]["digest"] == first["manifest"]["output"]["digest"]
        and layout["manifest"]["output"]["files"] != first["manifest"]["output"]["files"])
    facts["restore"] = {"first": brief(first), "changed": brief(changed), "damaged": brief(damaged),
                        "repeated": brief(repeated), "layout": brief(layout), "totals": totals}

    # Hold project B in an open file while project A searches for B's data.
    complete = succeed(b, tidy)
    # Each row outlasts a typical probe, so a slow engine cannot finish B before A has looked.
    b.set_limits({**DEFAULT_LIMITS, "timeout_seconds": 90})
    configure(b, dedupe_key="none", partitions=1, row_delay_ms=20_000)
    cancel, progress = runs.Cancellation(), []
    with ThreadPoolExecutor(1) as background:
        writer = background.submit(runs.execute, b, cancel=cancel, observer=progress.append)
        try:
            wait_for(lambda: writer.done() or progress and progress[-1]["staged_rows"],
                     "Project B never started writing.")
            if writer.done():
                require(writer.result())  # It ended too early. Report the reason.
            probe = succeed(prepare_probe(a, b.path / "source" / "input" / "canary.txt"), tidy)
            partial = [path.read_bytes().count(b"\n") for path in b.path.glob("staging/*/output/awards/*.jsonl")]
            during = b.snapshot()
            overlapped = not writer.done() and progress[-1]["open_file"] is not None
        finally:
            cancel.set()
    stopped, after = writer.result(), b.snapshot()
    checks["cleanup_after_success"] = tidy == [True] * 6
    checks["cancel_during_write_keeps_snapshot"] = (
        overlapped and len(partial) == 1 and partial[0] >= 1 and stopped["manifest"]["status"] == "cancelled"
        and stopped["manifest"]["output"] is None and during == after
        and after[0] == complete["manifest"] and summarize(after[2]) == EXPECTED)
    checks["cleanup_after_cancellation"] = clean(b, stopped)
    facts["cancel"] = {"attempt": brief(stopped), "staged_rows": progress[-1]["staged_rows"],
                       "open_file": progress[-1]["open_file"], "current": after[0]["run_id"],
                       "summary": summarize(after[2])}

    seen = a.snapshot()[2]["probe"][0]
    try:
        a.read("../../rewards-b/source/input/canary.txt")
        host_path = "allowed"
    except ValueError:
        host_path = "rejected"
    checks["project_isolation"] = (
        overlapped and host_path == "rejected" and isolated(seen, canaries["rewards-a"], canaries["rewards-b"]))
    checks["resource_limits"] = limited(seen, probe["manifest"]["limits"])
    facts["isolation"] = {"own_marker_found": finds(seen, canaries["rewards-a"]),
                          "other_marker_found": finds(seen, canaries["rewards-b"]),
                          "neighbor_running": overlapped, "host_path": host_path,
                          **{name: value for name, value in seen.items() if name != "markers"}}
    a.restore(snapshot)

    a.set_limits({**DEFAULT_LIMITS, "timeout_seconds": 3})
    configure(a, partitions=1, row_delay_ms=20_000)
    previous = a.current()
    timeout = runs.execute(a)
    checks["cleanup_after_timeout"] = (
        timeout["manifest"]["status"] == "timed_out" and a.current() == previous and clean(a, timeout))
    facts["timeout"] = {"attempt": brief(timeout), "current_unchanged": a.current() == previous}

    # A killed host cannot clean up. The next recovery must find the live container.
    published = b.current()
    run_id = killed_run(b)
    orphaned = list(container.containers(workspace.id, running=True).values()).count(run_id)
    readable = summarize(b.snapshot()[2])
    settled = b.recover(container.remove)
    checks["recovery_after_host_kill"] = (
        orphaned == 1 and readable == EXPECTED and settled == [(run_id, "interrupted")] and interrupted(b, run_id)
        and b.current() == published and summarize(b.snapshot()[2]) == EXPECTED
        and not container.containers(workspace.id) and not any((b.path / "staging").iterdir()))
    facts["host_kill"] = {"orphaned_containers": orphaned, "attempt": b.runs(1)[0], "summary": readable}
    return {name: bool(checks[name]) for name in CHECKS}, facts


def record_choices(root, seed):
    """Record every choice offered by the page for one seed, complete and interrupted."""
    project = Workspace(root).create("rewards-a", fixture_files())
    records = []
    for dedupe_key in DEDUPE_KEYS:
        for partitions in PARTITIONS:
            configure(project, seed=seed, dedupe_key=dedupe_key, partitions=partitions)
            for stop_after in (0, 1):
                cancel, progress = runs.Cancellation(), []

                def observe(event):
                    progress.append(event)
                    if stop_after and event["staged_rows"] >= stop_after:
                        cancel.set()

                attempt = runs.execute(project, cancel=cancel, observer=observe)
                if not stop_after:
                    require(attempt)
                manifest, _, datasets = project.snapshot()
                records.append({
                    "request": {"seed": seed, "dedupe_key": dedupe_key, "partitions": partitions,
                                "cancel_after_rows": stop_after},
                    "attempt": brief(attempt), "progress": progress,
                    "current": {"manifest": manifest, "summary": summarize(datasets), "datasets": datasets},
                })
    return records


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    if evidence["kind"] != "recorded_local_execution" or set(evidence["checks"]) != set(CHECKS):
        raise ValueError("Incomplete workspace evidence")
    if not all(value is True for value in evidence["checks"].values()):
        raise ValueError("Workspace evidence contains a failed check")
    expected = {(s, d, p, c) for s in SEEDS for d in DEDUPE_KEYS for p in PARTITIONS for c in (0, 1)}
    if len(evidence["matrix"]) != len(expected):
        raise ValueError("Missing recorded workspace choices")
    data, code = source_digests(fixture_files())
    current = {"runner": runs.RUNNER_DIGEST, "image": container.IMAGE, "input": data, "program": code}
    points = {"event_id": 25, "player_points": 17, "none": 33}
    digests = {}
    for record in evidence["matrix"]:
        request, manifest = record["request"], validate(record["attempt"]["manifest"])
        recorded = {"runner": manifest["code"]["runner_digest"], "image": manifest["dependencies"]["image"],
                    "input": manifest["input"]["files"], "program": manifest["code"]["digest"]}
        if recorded != current:
            raise ValueError(f"Workspace evidence describes older code, input or runtime. Record it again: {RECORD}")
        expected.discard(tuple(request[k] for k in ("seed", "dedupe_key", "partitions", "cancel_after_rows")))
        status = "cancelled" if request["cancel_after_rows"] else "succeeded"
        if manifest["status"] != status or record["attempt"]["cleanup"] != TIDY:
            raise ValueError("Unexpected recorded workspace outcome")
        if record["current"]["summary"]["points"] != points[request["dedupe_key"]]:
            raise ValueError("Recorded workspace totals do not reconcile")
        published = validate(record["current"]["manifest"])["output"]
        digests.setdefault(request["dedupe_key"], set()).add(published["digest"])
    if expected or any(len(values) != 1 for values in digests.values()):
        raise ValueError("Recorded workspace results are not reproducible")
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started = time.monotonic()
    runs.identity()
    # Each task owns a separate workspace, so they can share the engine without sharing state.
    with tempfile.TemporaryDirectory(prefix="studio-workspace-") as root, ThreadPoolExecutor() as pool:
        verified = pool.submit(verify, Path(root) / "checks")
        recorded = [pool.submit(record_choices, Path(root) / f"seed-{seed}", seed) for seed in SEEDS]
        try:
            checks, facts = verified.result()
        except RuntimeError as error:
            sys.exit(f"The check could not finish. {error}")
        for name, passed in checks.items():
            print(f"{'PASS' if passed else 'FAIL'}  {name}", flush=True)
        if not all(checks.values()):
            print(json.dumps(facts, indent=2), file=sys.stderr)
            sys.exit(1)
        evidence = validate_evidence({
            "kind": "recorded_local_execution", "generated_utc": utc_now(), "checks": checks,
            "facts": facts, "matrix": [record for task in recorded for record in task.result()],
        })
    print(f"Verified {len(evidence['matrix'])} recorded choices in {time.monotonic() - started:.1f} s.")
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(evidence, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
