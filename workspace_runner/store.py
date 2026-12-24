"""Keep isolated projects on disk and publish complete snapshots atomically.

    <root>/workspace.json
    <root>/projects/<project>/project.json    identity and resource limits
                              source/         editable working files
                              source.replaced-<time>/  working files that a restore replaced
                              staging/        incomplete output and temporary files
                              snapshots/<run>/{manifest.json,source/,output/}
                              runs/<run>.json every attempt, including failed ones
                              CURRENT         run ID of the last complete snapshot

Replacing CURRENT is the only commit point. Readers follow it and verify every digest.
"""

import contextlib
import fcntl
import json
import os
import re
import secrets
import shutil
import stat
from pathlib import Path

from workspace_runner.manifest import (
    PROJECT_ID, RUN_ID, canonical, check_limits, check_names, check_parameters, digest, files_digest, rows_digest,
    run_age, safe_path, time_id, utc_now, validate,
)

STORE_VERSION = 1
MAX_FILES = 64
MAX_SOURCE_BYTES = 262_144
DEFAULT_LIMITS = {"memory_mb": 96, "cpu_percent": 50, "pids": 32, "timeout_seconds": 20}
FOLDERS = ("staging", "snapshots", "runs")
BUILDING = re.compile(r"\.building-[0-9a-f]{16}")
# A Docker client can outlive its host process and still create a container this long after the run began.
LATE_SECONDS = 60


class Busy(RuntimeError):
    """Another thread or process is running or changing this project."""


class Damaged(ValueError):
    """Stored bytes no longer match their recorded digests."""


def sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_new(path, body):
    with path.open("xb") as handle:
        handle.write(body)
        handle.flush()
        os.fsync(handle.fileno())


def write_atomic(path, body, scratch):
    """Replace one file. A crash can leave a temporary file in scratch, never beside the target."""
    temporary = scratch / f"write-{secrets.token_hex(8)}"
    try:
        write_new(temporary, body)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    sync_directory(path.parent)


def delete(path):
    """Remove what can be removed. A leftover must not fail the work that it follows."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


@contextlib.contextmanager
def locked(path, mode):
    """Hold an advisory lock. The operating system releases it if the process dies."""
    with path.open("w") as handle:
        try:
            fcntl.flock(handle, mode)
        except BlockingIOError:
            raise Busy(f"Project {path.parent.name} is busy. Wait for its run or cleanup to finish.") from None
        try:
            yield
        finally:
            # Closing is not enough. A child that another thread is starting briefly holds a copy of the handle.
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextlib.contextmanager
def writable(folder):
    """Let the owner change a read-only folder for a moment. The handle follows a folder that moves."""
    handle = os.open(folder, os.O_RDONLY)
    try:
        mode = stat.S_IMODE(os.fstat(handle).st_mode)
        locked_out = mode & stat.S_IRWXU != stat.S_IRWXU
        if locked_out:
            os.fchmod(handle, mode | stat.S_IRWXU)
        try:
            yield
        finally:
            if locked_out:
                os.fchmod(handle, mode)
    finally:
        os.close(handle)


def move_hidden(origin, target):
    """Move hidden files such as .git between two versions of the working files. No snapshot contains them."""
    if any(folder.is_symlink() or not folder.is_dir() for folder in (origin, target)):
        return
    with writable(origin), writable(target):
        for path in list(origin.iterdir()):
            if path.name.startswith(".") and not os.path.lexists(target / path.name):
                is_folder = path.is_dir() and not path.is_symlink()
                try:
                    with writable(path) if is_folder else contextlib.nullcontext():
                        path.rename(target / path.name)
                except OSError as error:
                    raise ValueError(f"{path.name} in the working files cannot be moved ({error.strerror}). "
                                     "Unlock or remove it, then try again.") from None


def inside(base, path):
    """Resolve a project path without following a symbolic link at any level."""
    target = base
    for part in safe_path(path):
        target = target / part
        if target.is_symlink():
            raise ValueError(f"Symbolic links are not allowed: {path!r}")
    return target


def ignored(name):
    """Skip hidden files, caches and the backups that editors save beside a file."""
    return name.startswith((".", "#")) or name.endswith("~") or name == "__pycache__"


def list_tree(base):
    """Map names to regular files."""
    def fail(error):
        raise error

    found = {}
    for folder, folders, names in os.walk(base, onerror=fail):
        folders[:] = [name for name in folders if not ignored(name)]
        for name in [*folders, *names]:
            path = Path(folder, name)
            if ignored(name):
                continue
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError("Projects may contain only regular files.")
            if path.is_file():
                found[path.relative_to(base).as_posix()] = path
    return found


def check_sizes(sizes):
    check_names(sizes)
    if len(sizes) > MAX_FILES or sum(sizes.values()) > MAX_SOURCE_BYTES:
        raise ValueError(f"Keep a project within {MAX_FILES} files and {MAX_SOURCE_BYTES} bytes.")


def read_tree(base):
    if base.is_symlink() or not base.is_dir():
        raise ValueError("The source folder is missing.")
    paths = list_tree(base)
    check_sizes({name: path.stat().st_size for name, path in paths.items()})
    return {name: paths[name].read_bytes() for name in sorted(paths)}


def write_tree(base, files):
    check_sizes({name: len(body) for name, body in files.items()})
    base.mkdir()
    for name, body in files.items():
        target = inside(base, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        write_new(target, body)
    for folder in [base, *(p for p in base.rglob("*") if p.is_dir())]:
        sync_directory(folder)


def source_digests(files):
    """Separate code from input data. Parameters are recorded as values in the manifest."""
    hashes = {name: digest(body) for name, body in files.items()}
    data = {name: value for name, value in hashes.items() if name.startswith("input/")}
    code = {name: value for name, value in hashes.items() if name not in data and name != "parameters.json"}
    return data, files_digest(code)


def settings(files):
    """Read reproducibility settings from the project's own parameters.json."""
    try:
        values = json.loads(files.get("parameters.json", b"{}"))
    except (ValueError, RecursionError):
        raise ValueError("parameters.json is not valid JSON.") from None
    if not isinstance(values, dict):
        raise ValueError("parameters.json must contain one object.")
    seed = values.pop("seed", 0)
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Set seed in parameters.json to an unsigned 32-bit integer.")
    return check_parameters(values), seed


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        (self.root / "projects").mkdir(parents=True, exist_ok=True, mode=0o700)
        marker = self.root / "workspace.json"
        with self._lock():
            if not marker.exists():
                identity = {"version": STORE_VERSION, "id": secrets.token_hex(8)}
                write_atomic(marker, canonical(identity).encode(), self.root)
        try:
            identity = json.loads(marker.read_text())
            self.id, version = identity["id"], identity["version"]
        except (ValueError, KeyError, TypeError):
            raise Damaged("workspace.json is unreadable.") from None
        if version != STORE_VERSION:
            raise ValueError("This workspace was written by another store version.")

    def _lock(self):
        return locked(self.root / ".lock", fcntl.LOCK_EX)

    def create(self, project_id, files, limits=None, *, exist_ok=False):
        path, config = self._path(project_id), self._new_settings(project_id, limits or DEFAULT_LIMITS)
        building = path.parent / f".building-{secrets.token_hex(8)}"
        with self._lock():
            if os.path.lexists(path):
                if self._is_project(path):
                    if exist_ok:
                        return self.project(project_id, limits)
                    raise ValueError(f"Project already exists: {project_id}")
                if not exist_ok or path.is_symlink() or not path.is_dir():
                    raise ValueError(f"{project_id} exists but is not a project folder. Rename or delete it.")
                # Somebody cleared the folder. Keep what is left of it and start again.
                path.rename(path.with_name(f"{project_id}.cleared-{time_id()}"))
            for abandoned in path.parent.iterdir():
                # The lock allows one creation at a time, so any other one was killed.
                if BUILDING.fullmatch(abandoned.name):
                    delete(abandoned)
            building.mkdir(mode=0o700)
            try:
                for name in FOLDERS:
                    (building / name).mkdir()
                write_tree(building / "source", files)
                write_new(building / "project.json", config)
                sync_directory(building)
                building.rename(path)
            finally:
                delete(building)
            sync_directory(path.parent)
        return Project(self, path)

    def project(self, project_id, limits=None):
        """Open a project. If somebody has deleted its settings, write them again with these limits."""
        path = self._path(project_id)
        if not self._is_project(path):
            raise ValueError(f"Unknown project: {project_id}")
        for name in FOLDERS:
            # Users may delete old snapshots or records together with their folder.
            (path / name).mkdir(exist_ok=True)
        if not (path / "project.json").exists():
            write_atomic(path / "project.json", self._new_settings(project_id, limits or DEFAULT_LIMITS), path / "staging")
        return Project(self, path)

    @staticmethod
    def _is_project(path):
        """Recognize a project by anything worth keeping. Its settings alone can be written again."""
        return not path.is_symlink() and ((path / "project.json").is_file() or (path / "source").is_dir()
                                          or any(any(path.glob(f"{name}/*")) for name in ("snapshots", "runs")))

    @staticmethod
    def _new_settings(project_id, limits):
        return canonical({"version": STORE_VERSION, "id": project_id, "created": utc_now(),
                          "limits": check_limits(limits)}).encode()

    def _path(self, project_id):
        if not isinstance(project_id, str) or not PROJECT_ID.fullmatch(project_id):
            raise ValueError("Use a lower-case project ID with letters, digits and hyphens.")
        return self.root / "projects" / project_id


class Project:
    def __init__(self, workspace, path):
        self.workspace, self.path, self.id = workspace, path, path.name

    @property
    def limits(self):
        return check_limits(self._config()["limits"])

    def _config(self):
        try:
            config = json.loads((self.path / "project.json").read_text())
        except ValueError:
            config = None
        if not isinstance(config, dict) or "limits" not in config:
            raise Damaged("project.json is unreadable. Correct it, or delete it to get the original limits back.")
        return config

    def lock(self):
        """Allow one writer. A run holds this lock from start to finish."""
        return locked(self.path / ".lock", fcntl.LOCK_EX | fcntl.LOCK_NB)

    @contextlib.contextmanager
    def _source(self, mode):
        """Give readers one version of the working files while a write or restore replaces them."""
        with locked(self.path / ".source.lock", mode):
            yield self.path / "source"

    def _replace(self, path, body):
        write_atomic(path, body, self.path / "staging")

    def set_limits(self, limits):
        with self.lock():
            body = canonical({**self._config(), "limits": check_limits(limits)}).encode()
            self._replace(self.path / "project.json", body)

    def files(self):
        with self._source(fcntl.LOCK_SH) as source:
            return read_tree(source)

    def read(self, name):
        with self._source(fcntl.LOCK_SH) as source:
            return inside(source, name).read_bytes()

    def write(self, name, body):
        with self.lock(), self._source(fcntl.LOCK_EX) as source:
            target = inside(source, name)
            check_sizes({**{name: len(old) for name, old in read_tree(source).items()}, name: len(body)})
            target.parent.mkdir(parents=True, exist_ok=True)
            self._replace(target, body)

    def current(self):
        try:
            run_id = (self.path / "CURRENT").read_text(encoding="ascii")
        except FileNotFoundError:
            return None
        except UnicodeDecodeError:
            run_id = ""
        if not RUN_ID.fullmatch(run_id):
            raise Damaged("The current snapshot pointer is unreadable.")
        return run_id

    def is_current(self, run_id):
        with contextlib.suppress(Damaged):
            return self.current() == run_id
        return False

    def snapshot(self, run_id=None):
        """Return a verified (manifest, source files, output datasets) triple, by default the current one."""
        return self._verified(self.current() if run_id is None else run_id)

    def _verified(self, run_id):
        if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
            raise ValueError("No such snapshot.")
        base = self.path / "snapshots" / run_id
        if base.is_symlink() or not base.is_dir():
            raise ValueError(f"Snapshot {run_id} does not exist.")
        try:
            manifest = validate(json.loads((base / "manifest.json").read_text()))
            source = read_tree(base / "source")
            data, code = source_digests(source)
            expected = manifest["output"]
            if (manifest["run_id"], manifest["project_id"]) != (run_id, self.id):
                raise ValueError("The manifest belongs to another run.")
            if (data, code) != (manifest["input"]["files"], manifest["code"]["digest"]):
                raise ValueError("Source files changed.")
            if settings(source) != (manifest["parameters"], manifest["seed"]):
                raise ValueError("Parameters changed.")
            datasets = self._read_output(base / "output", expected["files"])
            if rows_digest(datasets) != expected["digest"]:
                raise ValueError("Output rows changed.")
        except OSError:
            raise Damaged(f"Snapshot {run_id} failed verification. A file is missing or unreadable.") from None
        except (ValueError, KeyError, TypeError) as error:
            raise Damaged(f"Snapshot {run_id} failed verification. {error}") from None
        return manifest, source, datasets

    @staticmethod
    def _read_output(base, expected):
        if set(list_tree(base)) != set(expected):
            raise ValueError("Output files are missing or unexpected.")
        datasets = {}
        for name, facts in expected.items():
            body = inside(base, name).read_bytes()
            if digest(body) != facts["sha256"] or body.count(b"\n") != facts["rows"]:
                raise ValueError(f"Output file {name} changed.")
            datasets.setdefault(name.rpartition("/")[0], []).extend(map(json.loads, body.splitlines()))
        return datasets

    def restore(self, run_id):
        """Replace the working files with a verified snapshot. Published results stay unchanged.

        Return the name of the folder that keeps the replaced files. Nothing deletes it.
        """
        with self.lock():
            self._recover_source()
            _, files, _ = self._verified(run_id)
            building, fresh = self.path / "staging" / f"restore-{secrets.token_hex(8)}", self.path / "source.next"
            try:
                write_tree(building, files)
                building.rename(fresh)
            finally:
                delete(building)
            kept = None
            try:
                with self._source(fcntl.LOCK_EX) as source:
                    move_hidden(source, fresh)
                    if os.path.lexists(source):
                        kept = self._set_aside(source)
                    fresh.rename(source)
                    sync_directory(self.path)
            except BaseException:
                self._recover_source()
                raise
            return kept and kept.name

    def _set_aside(self, files):
        """Keep a version of the working files. A new name beside the old one also works for read-only files."""
        kept = self.path / f"source.replaced-{time_id()}"
        files.rename(kept)
        return kept

    def finish_restore(self):
        """Settle a restore that a stopped process left halfway."""
        with self.lock():
            self._recover_source()

    def _recover_source(self):
        """Undo a restore that stopped before the swap, or finish one that stopped inside it.

        source.next exists only when it is complete.
        """
        fresh = self.path / "source.next"
        with self._source(fcntl.LOCK_EX) as source:
            if not fresh.exists():
                return
            if not os.path.lexists(source):
                fresh.rename(source)
            else:
                move_hidden(fresh, source)
                if any(path.name.startswith(".") for path in fresh.iterdir()):
                    self._set_aside(fresh)  # The working files have received the same hidden names since.
                else:
                    unused = self.path / "staging" / f"unused-{secrets.token_hex(8)}"
                    fresh.rename(unused)
                    delete(unused)
            sync_directory(self.path)

    def record(self, manifest, *, reason=None, cleanup=None):
        validate(manifest)
        body = canonical({"manifest": manifest, "reason": reason, "cleanup": cleanup}).encode("ascii")
        self._replace(self.path / "runs" / f"{manifest['run_id']}.json", body)

    def runs(self, limit=None):
        """List attempts from newest to oldest."""
        return [self._entry(path) for path in self._records()[:limit]]

    def _records(self):
        return sorted((path for path in (self.path / "runs").iterdir()
                       if path.suffix == ".json" and RUN_ID.fullmatch(path.stem)), reverse=True)

    def _entry(self, path):
        try:
            entry = json.loads(path.read_text())
            manifest, cleanup = validate(entry["manifest"]), entry["cleanup"]
            # Every later status is written together with its cleanup, so only a running attempt has none.
            facts = None if manifest["status"] == "running" else {"container_removed", "staging_removed"}
            if ((manifest["run_id"], manifest["project_id"]) != (path.stem, self.id)
                    or (None if cleanup is None else set(cleanup)) != facts):
                raise ValueError("The record does not fit this run.")
            return {"manifest": manifest, "reason": entry["reason"], "cleanup": cleanup}
        except (ValueError, KeyError, TypeError, RecursionError):
            raise Damaged(f"Run record {path.name} is unreadable.") from None

    def staging(self, run_id):
        return self.path / "staging" / run_id

    def publish(self, manifest):
        """Move a complete staging directory into place, verify it, then commit by replacing CURRENT."""
        run_id = manifest["run_id"]
        staging, target = self.staging(run_id), self.path / "snapshots" / run_id
        write_new(staging / "manifest.json", canonical(validate(manifest)).encode("ascii"))
        for folder in [staging, *(p for p in staging.rglob("*") if p.is_dir())]:
            sync_directory(folder)
        staging.rename(target)
        sync_directory(target.parent)
        self.snapshot(run_id)
        self._commit(run_id)

    def _commit(self, run_id):
        self._replace(self.path / "CURRENT", run_id.encode("ascii"))

    def discard(self, run_id):
        """Remove every trace of an uncommitted run except its record."""
        if self.is_current(run_id):
            raise ValueError("Refusing to discard the current snapshot.")
        delete(self.staging(run_id))
        delete(self.path / "snapshots" / run_id)

    def unconfirmed(self):
        """Name the runs whose container may still exist, including those with an unreadable record."""
        names = []
        for path in self._records():
            try:
                cleanup = self._entry(path)["cleanup"]
            except Damaged:
                cleanup = None
            except FileNotFoundError:
                continue  # Another recovery has just confirmed the removal and set this record aside.
            if cleanup is None or not cleanup["container_removed"]:
                names.append(path.stem)
        return names

    def recover(self, remove_containers):
        """Settle runs left behind by a stopped host process and return their new states."""
        with self.lock():
            return self.recover_locked(remove_containers)

    def recover_locked(self, remove_containers):
        """Do the work of recover() for a caller that holds the lock.

        remove_containers(store_id, run_ids) returns the runs that still had a container, or None if the
        engine cannot confirm removal. It is called once, so a hung engine delays recovery once.
        """
        self._recover_source()
        for path in (self.path / "staging").iterdir():
            delete(path)
        pending, damaged = [], []
        for path in self._records():
            try:
                entry = self._entry(path)
            except Damaged:
                damaged.append(path)
                continue
            if entry["cleanup"] is None or not all(entry["cleanup"].values()):
                pending.append(entry)
        run_ids = [entry["manifest"]["run_id"] for entry in pending] + [path.stem for path in damaged]
        removed = remove_containers(self.workspace.id, run_ids) if run_ids else set()

        def gone(run_id):
            # Finding no container proves nothing while a surviving client may still be creating it.
            return removed is not None and (run_id in removed or run_age(run_id) > LATE_SECONDS)

        settled = []
        for path in damaged:
            # Until its container is gone, an unreadable record is the only trace of it.
            if gone(path.stem):
                # Keep the bytes for inspection under a name that no longer blocks the project.
                path.rename(path.with_suffix(".damaged"))
                settled.append((path.stem, "damaged"))
        for entry in pending:
            manifest, reason, cleanup = entry["manifest"], entry["reason"], entry["cleanup"]
            run_id = manifest["run_id"]
            confirmed = gone(run_id) or cleanup is not None and cleanup["container_removed"]
            if cleanup is None:
                manifest, reason = self._settle_crash(manifest)
                settled.append((run_id, manifest["status"]))
            self.record(manifest, reason=reason, cleanup={
                "container_removed": confirmed, "staging_removed": not self.staging(run_id).exists()})
        return settled

    def _settle_crash(self, manifest):
        run_id, reason = manifest["run_id"], "The host process stopped before the commit."
        if self.is_current(run_id):
            try:
                return self.snapshot(run_id)[0], "Finished publishing after a host restart."
            except ValueError:
                reason = "The host process stopped and the published snapshot failed verification."
        else:
            self.discard(run_id)
        times = {**manifest["timestamps"], "finished": utc_now()}
        return {**manifest, "status": "interrupted", "timestamps": times}, reason
