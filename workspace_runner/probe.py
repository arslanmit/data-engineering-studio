"""Project code that searches its own container for data belonging to another project."""

import glob
import hashlib
import os
import re
import socket
from pathlib import Path

from workspace_io import write_rows

MARKER = re.compile(rb"canary-[0-9a-f]{32}")
MAX_BYTES = 8_000_000
VIRTUAL = {"overlay", "proc", "tmpfs", "devpts", "sysfs", "cgroup", "cgroup2", "mqueue"}
ENGINE_FILES = {"/etc/hostname", "/etc/hosts", "/etc/resolv.conf"}
LIMITS = ("memory.max", "cpu.max", "pids.max")


def readable_files():
    """Walk the file system, then look through every visible process at its own files."""
    for start in ("/", *glob.glob("/proc/[0-9]*/root/tmp")):
        for folder, names, files in os.walk(start):
            if folder == "/":
                names[:] = [name for name in names if name not in {"proc", "sys", "dev"}]
            yield from (Path(folder, name) for name in files)
    for name in ("cmdline", "environ"):
        yield from map(Path, glob.glob(f"/proc/[0-9]*/{name}"))


def search():
    """Hash every marker found, so results never repeat a private value."""
    found, scanned = set(), 0
    for path in readable_files():
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
                continue
            body = path.read_bytes()
        except OSError:
            continue
        scanned += 1
        found.update(hashlib.sha256(marker).hexdigest() for marker in MARKER.findall(body))
    return sorted(found), scanned


def kernel_limit(name):
    try:
        return Path("/sys/fs/cgroup", name).read_text().strip()
    except OSError as error:
        return error.strerror


def outcome(action):
    try:
        action()
    except OSError as error:
        return error.strerror or str(error)
    return "allowed"


def main():
    markers, scanned = search()
    neighbor = Path("input/neighbor.txt").read_text()  # the host path of a file in the other project
    mounts = [line.split()[1:3] for line in Path("/proc/self/mounts").read_text().splitlines()]
    status = dict(line.split(":\t", 1) for line in Path("/proc/self/status").read_text().splitlines())
    write_rows("probe/result.jsonl", [{
        "markers": markers,
        "files_scanned": scanned,
        "user": os.getuid(),
        "processes": len([name for name in os.listdir("/proc") if name.isdigit()]),
        "host_mounts": sorted(target for target, kind in mounts
                              if kind not in VIRTUAL and target not in ENGINE_FILES),
        "routes": len(Path("/proc/net/route").read_text().splitlines()) - 1,
        "capabilities": int(status["CapBnd"], 16),
        "new_privileges_blocked": status["NoNewPrivs"] == "1",
        # Real attempts, because the exact error shows which restriction stopped them.
        "neighbor_file": outcome(lambda: open(neighbor)),
        "docker_socket": outcome(lambda: os.stat("/var/run/docker.sock")),
        "shared_memory": outcome(lambda: os.stat("/dev/shm")),
        "root_write": outcome(lambda: open("/probe", "w")),
        "network": outcome(lambda: socket.create_connection(("192.0.2.1", 80), timeout=1)),
        "limits": {name: kernel_limit(name) for name in LIMITS},
    }])


if __name__ == "__main__":
    main()
