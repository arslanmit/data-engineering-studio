"""Perform the release project once more in memory, so that every recorded row can be worked out again.

The programs are the real ones, but the computer under them is not. A dictionary stands in for the disk, and an
exception for the end of a process. So the host needs no container, no second process and no real file, and the result
does not depend on it. The acceptance check has the real witnesses. This module only knows what they must have recorded.
"""

import builtins
import contextlib
import functools
import json
import os
import posixpath
import sys
from pathlib import PurePosixPath
from types import SimpleNamespace

from release.lab import project_files

KILL, TOO_LARGE = 9, 25  # SIGKILL and SIGXFSZ, on every system that runs the containers


class Ended(BaseException):
    """The process has ended here, and nothing in it can clean up."""


class Disk:
    """Files and folders by their path. A folder has no bytes. Python's audit hooks hear of each change before it."""

    def __init__(self, files):
        self.entries, self.hooks, self.limit = dict(files), [], None

    def announce(self, event, *arguments):
        for hook in self.hooks:
            hook(event, arguments)

    def read(self, path):
        if str(path) not in self.entries:
            raise FileNotFoundError(path)
        if self.entries[str(path)] is None:
            raise IsADirectoryError(path)
        return self.entries[str(path)]

    @contextlib.contextmanager
    def open(self, path, mode):
        """Open a file for writing. Every program here reads whole files."""
        if mode != "wb":
            raise ValueError(f"The replay cannot open a file with the mode {mode!r}.")
        self.announce("open", str(path), mode, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        self.entries[str(path)] = b""

        def write(body):
            self.entries[str(path)] += body
            if self.limit is not None and len(self.entries[str(path)]) > self.limit:
                self.entries[str(path)] = self.entries[str(path)][:self.limit]
                raise Ended(-TOO_LARGE)

        yield SimpleNamespace(write=write, flush=lambda: None, fileno=lambda: 0)

    def replace(self, old, new):
        self.announce("os.rename", str(old), str(new), -1, -1)
        self.move(str(old), str(new), keep=False)

    def move(self, old, new, keep):
        for path in [path for path in self.entries if path == old or path.startswith(f"{old}/")]:
            self.entries[new + path[len(old):]] = self.entries[path] if keep else self.entries.pop(path)

    @contextlib.contextmanager
    def folder(self):
        name = next(f"/{number}" for number in range(len(self.entries) + 1) if f"/{number}" not in self.entries)
        self.entries[name] = None
        yield name
        for path in [path for path in self.entries if path == name or path.startswith(f"{name}/")]:
            del self.entries[path]


def paths_on(disk):
    """Return a class like pathlib.Path for one disk. It knows only what the project uses."""
    class Path(PurePosixPath):
        def exists(self):
            return str(self) in disk.entries

        def is_file(self):
            return disk.entries.get(str(self)) is not None

        def is_dir(self):
            return self.exists() and not self.is_file()

        def is_symlink(self):
            return False

        def resolve(self):
            return self

        def iterdir(self):
            return [path for path in self.rglob("*") if path.parent == self]

        def rglob(self, _):
            return [Path(path) for path in disk.entries if path.startswith(f"{self}/")]

        def stat(self):
            return SimpleNamespace(st_size=len(disk.entries[str(self)] or b""))

        def read_bytes(self):
            return disk.read(self)

        def read_text(self, encoding):
            return disk.read(self).decode(encoding)

        def write_bytes(self, body):
            with disk.open(self, "wb") as file:
                file.write(body)

        def mkdir(self, exist_ok=False):
            disk.announce("os.mkdir", str(self), 0o777, -1)
            if self.exists() and not exist_ok:
                raise FileExistsError(self)
            disk.entries[str(self)] = None

        def unlink(self, missing_ok=False):
            disk.announce("os.remove", str(self), -1)
            if self.exists() or not missing_ok:
                del disk.entries[str(self)]

        def rmdir(self):
            disk.announce("os.rmdir", str(self), -1)
            del disk.entries[str(self)]

    return Path


def computer(disk, parameters, datasets):
    """Return the modules that the project must not take from the real computer."""
    def end(_, number):
        raise Ended(-number)

    def write_rows(path, rows):
        datasets.setdefault(path.split("/")[0], []).extend(json.loads(json.dumps(row)) for row in rows)

    return {
        "os": SimpleNamespace(
            **{name: getattr(os, name) for name in dir(os) if name.startswith("O_")},
            open=lambda *_: 0, close=lambda _: None, fsync=lambda _: None, replace=disk.replace, fsdecode=os.fsdecode,
            getpid=lambda: 0, kill=end, path=SimpleNamespace(
                isfile=lambda path: disk.entries.get(path) is not None, relpath=posixpath.relpath,
                getsize=lambda path: len(disk.entries[path]))),
        "sys": SimpleNamespace(addaudithook=disk.hooks.append, modules={}, exit=sys.exit),
        "signal": SimpleNamespace(SIGKILL=KILL, SIGXFSZ=TOO_LARGE, SIG_DFL=0, signal=lambda *_: None),
        "resource": SimpleNamespace(RLIMIT_FSIZE=0, getrlimit=lambda _: (None, None),
                                    setrlimit=lambda _, limits: setattr(disk, "limit", limits[0])),
        "shutil": SimpleNamespace(
            copy=None, copytree=lambda old, new, copy_function: disk.move(str(old), str(new), keep=True)),
        "tempfile": SimpleNamespace(TemporaryDirectory=disk.folder),
        "pathlib": SimpleNamespace(Path=paths_on(disk)),
        "multiprocessing": SimpleNamespace(get_context=lambda _: None),
        "workspace_io": SimpleNamespace(
            parameters=parameters, write_rows=write_rows,
            read_rows=lambda path: [json.loads(line) for line in disk.read(path).splitlines()]),
    }


def perform(files, parameters):
    """Run main.py with these parameters, and return the datasets that it publishes."""
    disk, datasets = Disk(files), {}
    modules = computer(disk, parameters, datasets)

    def find(name, *arguments, **options):
        return modules[name] if name in modules else builtins.__import__(name, *arguments, **options)

    def apart(task, *arguments):
        """Run a task to its end, and forget its hooks and limits as the end of a process does."""
        said, status = [], 0
        try:
            task(said.append, *arguments)
        except (SystemExit, Ended) as end:
            status = end.args[0]
        disk.hooks.clear()
        disk.limit = None
        return status, said

    main = {"__name__": "main", "__builtins__": {**vars(builtins), "__import__": find, "open": disk.open}}
    exec(compile(files["main.py"], "main.py", "exec"), main)
    # Everything else in the project stays as it is.
    main.update(apart=apart, reader=lambda: None, ask_reader=lambda *question: apart(main["look"], *question)[1])
    main["main"]()
    return datasets


@functools.cache
def remembered(settings):
    return perform(project_files(), json.loads(settings))


def replay(settings):
    """Return what the project publishes with these settings. Nobody may change the result."""
    return remembered(json.dumps(settings, sort_keys=True))
