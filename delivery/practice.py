"""Private practice inputs. Never execute student Terraform or workflow text."""
import json
import secrets

from delivery.rehearse import digest, eligible


def verdict(ok, count):
    return {"passed": ok, "output": f"{count} private checks passed." if ok else
            "Private checks failed. Review the contract and try again."}


def evaluate(language, code):
    if language == "plan":
        from infra.release.api import run
        return run(code)
    if language == "thresholds":
        from infra.release.api import parse
        values = parse(code)
        cases = [(2, 25, True), (1, 100, False), (30, 24, False),
                 (2 + secrets.randbelow(30), 25 + secrets.randbelow(200), True)]
        return verdict(values["environment"] == "staging" and all(
            (players >= values["min_players"] and points >= values["min_points"]) == expected
            for players, points, expected in cases), len(cases))
    if language == "gate":
        spec = json.loads(code)
        keys = {"trigger", "branch", "requireChecks", "verifyDigest"}
        if not isinstance(spec, dict) or set(spec) != keys or any(
                type(spec[key]) is not bool for key in ("requireChecks", "verifyDigest")):
            raise ValueError("Use trigger, branch and two boolean switches.")
        candidate = secrets.token_bytes(12)
        approval = digest(candidate)
        cases = [("push", "main", True, approval), ("pull_request", "main", True, approval),
                 ("push", "test", True, approval), ("push", "main", False, approval),
                 ("push", "main", True, digest(candidate + b"!"))]
        for event, branch, checks, token in cases:
            actual = (event == spec["trigger"] and branch == spec["branch"]
                      and (checks or not spec["requireChecks"])
                      and (not spec["verifyDigest"] or digest(candidate) == token))
            if actual != eligible(event, branch, checks, candidate, token):
                return verdict(False, len(cases))
        return verdict(True, len(cases))
    raise ValueError("Unknown exercise.")
