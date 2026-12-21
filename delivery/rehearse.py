"""Deploy a synthetic reward report to a disposable local directory."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def eligible(trigger, branch, checks, candidate, approval):
    return (trigger == "push" and branch == "main" and checks is True
            and digest(candidate) == approval)


def install(active, candidate, *, approval, trigger="push", branch="main", checks=True, unhealthy=False):
    if not eligible(trigger, branch, checks, candidate, approval):
        return "blocked"
    previous = active.read_bytes()
    pending = active.with_suffix(".pending")
    pending.write_bytes(candidate)
    os.replace(pending, active)
    try:
        record = json.loads(active.read_bytes())
        if unhealthy or record != {"players": 2, "points": 25}:
            raise ValueError("Unhealthy reward report")
    except (ValueError, OSError):
        pending.write_bytes(previous)
        os.replace(pending, active)
        if active.read_bytes() != previous:
            raise RuntimeError("Rollback mismatch")
        return "rolled back"
    return "published"


def rehearse(path):
    data = path.read_bytes()
    approval = digest(data)
    with tempfile.TemporaryDirectory(prefix="reward-delivery-") as folder:
        active = Path(folder) / "active.json"
        stable = b'{"players":1,"points":9}'
        active.write_bytes(stable)
        trace = {}
        cases = [
            ("pull request", {"trigger": "pull_request"}),
            ("feature branch", {"branch": "feature"}),
            ("failed check", {"checks": False}),
            ("no approval", {"approval": None}),
            ("changed artifact", {"candidate": data + b" "}),
            ("failed health check", {"unhealthy": True}),
            ("recovery", {}),
        ]
        for name, options in cases:
            args = {"approval": approval, "candidate": data, **options}
            result = install(active, **args)
            expected = {"failed health check": "rolled back", "recovery": "published"}.get(name, "blocked")
            if result != expected or active.read_bytes() != (data if name == "recovery" else stable):
                raise RuntimeError(name)
            trace[name] = result
        return {"artifact": json.loads(data), "sha256": approval, "local_checks": trace}


if __name__ == "__main__":
    print(json.dumps(rehearse(Path(sys.argv[1])), indent=2))
