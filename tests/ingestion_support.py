"""Run the ingestion project without containers, and script the answers of its service."""

import contextlib
import json
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from ingestion import acceptance
from ingestion.lab import project_files, read_feed
from tests.workspace_support import removed
from workspace_runner import container

FEED = read_feed(project_files())


def local(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for container.run with a local process. The guest program is the real one."""
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder).resolve() / "project"
        source = container.GUEST.replace('Path("/tmp/project")', f"Path({str(target)!r})")
        assert source != container.GUEST
        result = subprocess.run([sys.executable, "-I", "-B", "-u", "-c", source], input=payload,
                                capture_output=True, timeout=limits["timeout_seconds"] + 5)
    for line in result.stdout.splitlines():
        on_line(line)
    return container.Outcome("exited", result.returncode, log=result.stderr.decode()[-container.MAX_LOG:])


class LocalCase(unittest.TestCase):
    """Never ask Docker about containers that these tests do not create."""

    def setUp(self):
        self.enterContext(patch("workspace_runner.container.remove", removed))

    def record(self, plan, files=None):
        """Perform a part of the acceptance plan, optionally with other project files."""
        with tempfile.TemporaryDirectory() as root:
            return acceptance.record(root, local, plan, files)


def answer(status=200, body=b"", **headers):
    lines = [f"HTTP/1.1 {status} Scripted", f"Content-Length: {len(body)}", "Connection: close",
             *(f"{name.replace('_', '-')}: {value}" for name, value in headers.items())]
    return "\r\n".join(lines).encode() + b"\r\n\r\n" + body


def page(deliveries, next_cursor, has_more):
    return answer(body=json.dumps({"deliveries": deliveries, "next_cursor": next_cursor, "has_more": has_more}).encode())


@contextlib.contextmanager
def serving(answers):
    """Send scripted bytes, one answer for each connection. Yield the port and the list of requested paths."""
    asked, script = [], iter(answers)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            request = self.rfile.readline()
            while self.rfile.readline().strip():
                pass  # Read the headers.
            asked.append(request.split()[1].decode())
            self.wfile.write(next(script))

    with socketserver.TCPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield server.server_address[1], asked
        finally:
            server.shutdown()
            thread.join()
