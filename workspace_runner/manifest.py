"""Build and validate versioned run manifests. Only listed fields are ever written."""

import datetime
import hashlib
import json
import re
import secrets

MANIFEST_VERSION = 1
STATUSES = {"running", "succeeded", "failed", "cancelled", "timed_out", "interrupted"}
PROJECT_ID = re.compile(r"[a-z][a-z0-9-]{0,39}")
RUN_ID = re.compile(r"run-\d{8}T\d{12}Z-[0-9a-f]{8}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
REVISION = re.compile(r"[0-9a-f]{40,64}")
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z")
SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
PARAMETER = re.compile(r"[a-z][a-z0-9_]{0,39}")
# Refuse auth, oauth and authorization, but not author or authority.
CREDENTIAL = re.compile(r"secret|token|passw|credential|api_?key|private_?key|auth(?!or(?!i[sz]))", re.IGNORECASE)
LIMITS = {
    "memory_mb": (64, 512),
    "cpu_percent": (10, 200),
    "pids": (8, 64),
    "timeout_seconds": (1, 120),
}
FIELDS = {
    "manifest_version", "project_id", "run_id", "status", "code", "input", "seed", "parameters",
    "dependencies", "limits", "timestamps", "output",
}


def canonical(value):
    """Encode equal JSON values as equal bytes."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(body):
    return "sha256:" + hashlib.sha256(body).hexdigest()


def files_digest(hashes):
    """Combine a {path: digest} mapping independently of listing order."""
    return digest(canonical(hashes).encode("ascii"))


def rows_digest(datasets):
    """Hash sorted rows, so partition count and arrival order do not change the result."""
    lines = sorted(f"{name}\t{canonical(row)}\n" for name, rows in datasets.items() for row in rows)
    return digest("".join(lines).encode("ascii"))


def utc_now():
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def time_id():
    """Name something after its creation time, so names sort in that order and never repeat."""
    now = datetime.datetime.now(datetime.UTC)
    return f"{now:%Y%m%dT%H%M%S%f}Z-{secrets.token_hex(4)}"


def new_run_id():
    return "run-" + time_id()


def run_age(run_id):
    """Return how many seconds ago a run began. Its ID carries the time, so an unreadable record does not matter."""
    try:
        began = datetime.datetime.strptime(run_id[4:25], "%Y%m%dT%H%M%S%f").replace(tzinfo=datetime.UTC)
    except ValueError:
        return float("inf")  # Somebody made up this ID.
    return (datetime.datetime.now(datetime.UTC) - began).total_seconds()


def safe_path(path):
    """Accept only relative POSIX paths built from plain names."""
    if not isinstance(path, str):
        raise ValueError("Use a relative path.")
    if len(path) > 200:
        raise ValueError(f"Use at most 200 characters for the whole path: {path[:100]}…")
    parts = path.split("/")
    if len(parts) > 6 or any(len(part) > 128 for part in parts):
        raise ValueError(f"Use at most six levels and 128 characters per name: {path!r}")
    if not all(SEGMENT.fullmatch(part) for part in parts):
        raise ValueError(f"Unsupported file name: {path!r}. Start with a letter or digit, "
                         "then use letters, digits, dots, hyphens and underscores.")
    return parts


def check_names(names):
    """Reject names that collide on a case-insensitive file system or reuse a file as a folder."""
    seen = {}
    for name in names:
        parts = safe_path(name)
        for depth in range(1, len(parts) + 1):
            entry = ("/".join(parts[:depth]), depth == len(parts))
            if seen.setdefault(entry[0].lower(), entry) != entry:
                raise ValueError(f"Two names collide at {entry[0]!r}.")


def _is_int(value, low, high):
    return type(value) is int and low <= value <= high


def check_limits(limits):
    if not isinstance(limits, dict) or set(limits) != set(LIMITS):
        raise ValueError(f"Set exactly these resource limits: {', '.join(LIMITS)}.")
    for name, (low, high) in LIMITS.items():
        if not _is_int(limits[name], low, high):
            raise ValueError(f"Set the resource limit {name} to a whole number between {low} and {high}.")
    return dict(limits)


def check_parameters(parameters):
    if not isinstance(parameters, dict) or len(parameters) > 20:
        raise ValueError("Parameters must be a small object.")
    for name, value in parameters.items():
        if not isinstance(name, str) or not PARAMETER.fullmatch(name):
            raise ValueError("Use lower-case parameter names.")
        if CREDENTIAL.search(name):
            raise ValueError("Keep credentials outside project parameters and manifests.")
        if type(value) is str:
            if not SEGMENT.fullmatch(value):
                raise ValueError(f"Parameter {name} must be a short plain word.")
        elif type(value) is not bool and not _is_int(value, -10**9, 10**9):
            raise ValueError(f"Parameter {name} must be an integer, boolean or short word.")
    return dict(parameters)


def _require(condition, field):
    if not condition:
        raise ValueError(f"Invalid manifest field: {field}")


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def validate(manifest):
    _require(isinstance(manifest, dict) and set(manifest) == FIELDS, "fields")
    _require(manifest["manifest_version"] == MANIFEST_VERSION, "manifest_version")
    _require(_matches(PROJECT_ID, manifest["project_id"]), "project_id")
    _require(_matches(RUN_ID, manifest["run_id"]), "run_id")
    status = manifest["status"]
    _require(isinstance(status, str) and status in STATUSES, "status")

    code = manifest["code"]
    _require(isinstance(code, dict) and set(code) == {"revision", "dirty", "runner_digest", "digest"}, "code")
    if code["revision"] is None:
        _require(code["dirty"] is None, "code.dirty")
    else:
        _require(_matches(REVISION, code["revision"]) and type(code["dirty"]) is bool, "code.revision")
    _require(_matches(DIGEST, code["runner_digest"]) and _matches(DIGEST, code["digest"]), "code.digest")

    source = manifest["input"]
    _require(isinstance(source, dict) and set(source) == {"digest", "files"}, "input")
    _require(isinstance(source["files"], dict), "input.files")
    for path, value in source["files"].items():
        safe_path(path)
        _require(_matches(DIGEST, value), "input.files")
    _require(source["digest"] == files_digest(source["files"]), "input.digest")
    _require(_is_int(manifest["seed"], 0, 2**32 - 1), "seed")
    check_parameters(manifest["parameters"])
    check_limits(manifest["limits"])

    needs = manifest["dependencies"]
    _require(isinstance(needs, dict) and set(needs) == {"image", "python", "machine", "packages"}, "dependencies")
    _require(isinstance(needs["image"], str) and "@sha256:" in needs["image"], "dependencies.image")
    _require(isinstance(needs["packages"], dict), "dependencies.packages")
    versions = [needs["python"], needs["machine"], *needs["packages"].values()]
    _require(all(v is None or isinstance(v, str) and len(v) <= 64 for v in versions), "dependencies.versions")

    times = manifest["timestamps"]
    _require(isinstance(times, dict) and set(times) == {"created", "started", "finished"}, "timestamps")
    _require(_matches(TIMESTAMP, times["created"]), "timestamps.created")
    for name in ("started", "finished"):
        _require(times[name] is None or _matches(TIMESTAMP, times[name]), f"timestamps.{name}")
    _require((times["finished"] is None) == (status == "running"), "timestamps.finished")

    output = manifest["output"]
    _require((output is not None) == (status == "succeeded"), "output")
    if output is not None:
        _require(isinstance(output, dict) and set(output) == {"digest", "files"}, "output")
        _require(_matches(DIGEST, output["digest"]) and isinstance(output["files"], dict), "output.digest")
        for path, value in output["files"].items():
            safe_path(path)
            _require(isinstance(value, dict) and set(value) == {"sha256", "rows"}, "output.files")
            _require(_matches(DIGEST, value["sha256"]) and _is_int(value["rows"], 0, 10**9), "output.files")
        _require(needs["python"] is not None, "dependencies.python")
    return manifest
