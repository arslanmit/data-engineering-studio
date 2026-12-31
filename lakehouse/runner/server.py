"""Serve the built notebook and run cells on an explicitly local Docker engine."""

import argparse
import functools
import importlib
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from lakehouse.runner.programs import (
    LANGUAGES, check_grade, grade_program, session_program, validate_source,
)

IMAGE = "studio-spark-notebook:4.0.3"
# A JSON encoder can use six ASCII characters per source byte.
MAX_REQUEST_BYTES = 450_000
MAX_OUTPUT_BYTES = 24_576
TIMEOUT_SECONDS = 150
SLOT = threading.Lock()
# Exercises that keep projects in the workspace. Each one has a page of its own and answers below /api/<name>.
LABS = {"ingestion": ("ingestion.lab", "IngestionLab"), "warehouse": ("warehouse.lab", "WarehouseLab"),
        "release": ("release.lab", "ReleaseLab"), "metrics": ("metrics.lab", "MetricsLab"),
        "cluster": ("cluster.lab", "ClusterLab"),
        "workspace": ("workspace_runner.lab", "Lab")}
LAB_READS = {f"/api/{name}{path}": (name, action) for name in LABS
             for path, action in (("", "view"), ("/progress", "progress"))}
LAB_ACTIONS = {f"/api/{name}/{action}": (name, action) for name in LABS for action in ("run", "restore", "cancel")}


def require_local_docker():
    endpoint = os.environ.get("DOCKER_HOST")
    if not endpoint or os.environ.get("DOCKER_CONTEXT"):
        endpoint = subprocess.check_output(
            ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
            text=True, timeout=10,
        ).strip()
    if not endpoint.startswith("unix://"):
        raise ValueError("Select a local Unix-socket Docker engine.")


def collect(name, source, *, timeout):
    with tempfile.TemporaryFile() as stdin:
        stdin.write(source)
        stdin.seek(0)
        with subprocess.Popen(
            ["docker", "start", "--attach", "--interactive", name],
            stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        ) as process:
            deadline = time.monotonic() + timeout
            output = bytearray()
            error = "Cell timed out."
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while selector.select(max(0, deadline - time.monotonic())):
                        if time.monotonic() >= deadline:
                            break
                        chunk = os.read(
                            process.stdout.fileno(),
                            min(8192, MAX_OUTPUT_BYTES + 1 - len(output)),
                        )
                        if not chunk:
                            code = process.wait(timeout=2)
                            result = {"output": output.decode(errors="replace"), "exitCode": code}
                            if code != 0:
                                result["error"] = f"Spark exited with status {code}."
                            return result
                        output.extend(chunk)
                        if len(output) > MAX_OUTPUT_BYTES:
                            error = "Cell exceeded the output limit."
                            break
            finally:
                if process.poll() is None:
                    process.kill()
            return {"output": output[:MAX_OUTPUT_BYTES].decode(errors="replace"), "error": error}


def run_cell(language, code, *, timeout=TIMEOUT_SECONDS):
    if not isinstance(language, str) or language not in LANGUAGES:
        raise ValueError("Choose sql, pyspark or scala.")
    return run_program(language, validate_source(code), timeout=timeout)


def run_session(cells):
    language, program = session_program(cells)
    return run_program(language, program)


def grade_spark(language, code):
    program, marker, expected = grade_program(language, code)
    result = run_program(language, program)
    passed = check_grade(result, marker, expected)
    feedback = "All three private checks passed." if passed else (
        "Private checks failed. Review positive-point filtering, duplicates, aliases, and player order."
    )
    if "error" in result:
        return {"passed": False, "output": feedback, "error": result["error"]}
    return {"passed": passed, "output": feedback}


def run_program(language, body, *, timeout=TIMEOUT_SECONDS):
    require_local_docker()
    name = f"studio-spark-cell-{uuid.uuid4().hex}"
    try:
        subprocess.run([
            "docker", "create", "--name", name, "--label", "studio.spark-notebook=true",
            "--pull=never", "--interactive", "--network=none", "--hostname=localhost", "--ipc=none", "--read-only",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=128m,mode=1777", "--workdir", "/tmp",
            "--user", "65534:65534", "--cap-drop=ALL", "--security-opt", "no-new-privileges=true",
            "--pids-limit", "192", "--memory", "1400m", "--memory-swap", "1400m", "--cpus", "2",
            "--ulimit", "nofile=512:512", "--ulimit", "core=0:0", "--log-driver", "none",
            "--env", "SPARK_LOCAL_IP=127.0.0.1", "--env", "HOME=/tmp", "--env", "SPARK_LOCAL_DIRS=/tmp",
            "--env", "JAVA_TOOL_OPTIONS=-XX:ActiveProcessorCount=2 -XX:TieredStopAtLevel=1 -Djava.io.tmpdir=/tmp",
            IMAGE, language,
        ], capture_output=True, check=True, timeout=30)
        return collect(name, body, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return {"output": "", "error": "Unable to start the Spark container. Check Docker and the local image."}
    finally:
        for _ in range(2):
            try:
                removed = subprocess.run(
                    ["docker", "rm", "--force", name], capture_output=True, text=True, timeout=25,
                )
                if removed.returncode == 0 or "No such container" in removed.stderr:
                    break
            except (OSError, subprocess.SubprocessError):
                continue
        else:
            print(f"Check cleanup of container {name}", flush=True)


class NotebookHandler(SimpleHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    @property
    def local_host(self):
        return f"127.0.0.1:{self.server.server_port}"

    def allowed_host(self):
        if self.headers.get_all("Host") == [self.local_host]:
            return True
        self.send_error(HTTPStatus.FORBIDDEN)
        return False

    def translate_path(self, path):
        target = Path(super().translate_path(path)).resolve()
        root = Path(self.directory)
        if not target.is_relative_to(root):
            return str(root / ".forbidden")
        return str(target)

    def list_directory(self, path):
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_GET(self):
        if not self.allowed_host():
            return
        if self.path == "/api/runtime":
            try:
                require_local_docker()
                local_image = subprocess.run(
                    ["docker", "image", "inspect", IMAGE],
                    capture_output=True, timeout=10,
                ).returncode == 0
            except (OSError, ValueError, subprocess.SubprocessError):
                local_image = False
            self.respond({"spark": local_image})
            return
        if self.path in LAB_READS:
            self.respond(*self.ask(*LAB_READS[self.path]))
            return
        super().do_GET()

    def do_HEAD(self):
        if self.allowed_host():
            super().do_HEAD()

    def ask(self, name, action, *arguments):
        """Ask one exercise, if this server opened it. Return an answer and its status."""
        lab, problem = getattr(self.server, "labs", {}).get(name, (None, None))
        if lab is None:
            if problem:
                return {"error": problem}, HTTPStatus.SERVICE_UNAVAILABLE
            return {"error": "This server has no workspace."}, HTTPStatus.NOT_FOUND
        from workspace_runner.store import Busy
        try:
            return getattr(lab, action)(*arguments), HTTPStatus.OK
        except Busy as error:
            return {"error": str(error)}, HTTPStatus.CONFLICT
        except ValueError as error:
            return {"error": str(error)}, HTTPStatus.BAD_REQUEST
        except OSError:
            return {"error": "Local workspace storage is unavailable."}, HTTPStatus.SERVICE_UNAVAILABLE

    def respond(self, result, status=HTTPStatus.OK):
        body = json.dumps(result).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self.allowed_host():
            return
        if self.path not in {"/api/cell", "/api/session", "/api/grade", "/api/delivery", "/api/interview",
                             *LAB_ACTIONS}:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if (self.headers.get_all("Origin") != [f"http://{self.local_host}"]
                or self.headers.get_content_type() != "application/json"):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not 1 <= int(lengths[0]) <= MAX_REQUEST_BYTES:
                raise ValueError("Request body is missing or exceeds the notebook limit.")
            envelope = json.loads(self.rfile.read(int(lengths[0])))
            if self.path in LAB_ACTIONS:
                pass  # The exercise validates its own request fields.
            elif self.path == "/api/session":
                if not isinstance(envelope, dict) or set(envelope) != {"cells"}:
                    raise ValueError("Send cells in execution order.")
            else:
                if not isinstance(envelope, dict) or set(envelope) != {"language", "code"}:
                    raise ValueError("Send language and code.")
                language, code = envelope["language"], envelope["code"]
                validate_source(code)
        except (ValueError, RecursionError, TimeoutError) as error:
            self.respond({"output": "", "error": str(error)}, HTTPStatus.BAD_REQUEST)
            return
        lab, action = LAB_ACTIONS.get(self.path, (None, None))
        if action == "cancel":
            # Cancellation must reach a run that already holds the execution slot.
            self.respond(*self.ask(lab, action))
            return
        if not SLOT.acquire(blocking=False):
            self.respond({"output": "", "error": "Wait for the active cell or workspace run to finish."},
                         HTTPStatus.CONFLICT)
            return
        status = HTTPStatus.OK
        try:
            if lab:
                result, status = self.ask(lab, action, envelope)
            elif self.path == "/api/session":
                result = run_session(envelope["cells"])
            elif self.path == "/api/interview":
                if language != "python":
                    raise ValueError("Expected a Python solution.")
                from interview_runner.python import grade
                result = grade(code)
            elif self.path == "/api/delivery":
                from delivery.practice import evaluate
                result = evaluate(language, code)
            elif self.path == "/api/grade":
                if language in ("pyspark", "scala"):
                    result = grade_spark(language, code)
                elif language in ("sql", "sql-count"):
                    from lakehouse.grading import grade
                    result = grade(code, "count") if language == "sql-count" else grade(code)
                else:
                    raise ValueError("Choose sql, sql-count, pyspark or scala.")
            else:
                result = run_cell(language, code)
        except ValueError as error:
            result, status = {"output": "", "error": str(error)}, HTTPStatus.BAD_REQUEST
        except (OSError, subprocess.SubprocessError):
            result, status = {"output": "", "error": "Local Docker is unavailable."}, HTTPStatus.SERVICE_UNAVAILABLE
        finally:
            SLOT.release()
        # Answer after the release, because a client may send its next request at once.
        self.respond(result, status)


def open_lab(path, name="workspace"):
    """Return (lab, problem). Whatever is wrong with the workspace, the notebook stays available."""
    try:
        module, exercise = LABS[name]
        return getattr(importlib.import_module(module), exercise)(path), None
    except Exception as error:
        print(f"{name.title()} unavailable: {type(error).__name__}: {error}", flush=True)
        return None, "The local workspace could not be opened. Check the runner's terminal output."


class LocalServer(ThreadingHTTPServer):
    request_queue_size = 64  # A page opens many connections at once. A short queue resets some of them.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Output directory from scripts/build_site.py")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[2] / ".workspaces",
                        help="Directory for persistent local projects")
    args = parser.parse_args()
    root = args.site.resolve()
    if not (root / "notebook.html").is_file():
        parser.error("Build the notebook site before starting the server.")
    labs = {name: open_lab(args.workspace, name) for name in LABS}
    opened = {name: lab for name, (lab, _) in labs.items() if lab}
    stopped = []
    handler = functools.partial(NotebookHandler, directory=str(root))
    with LocalServer(("127.0.0.1", args.port), handler) as server:
        server.labs = labs
        # Print before handling stop signals, because a terminal that nobody reads can hold up these lines.
        print(f"Notebook: http://127.0.0.1:{server.server_port}/notebook.html", flush=True)
        for name in opened:
            print(f"{name.title()}: http://127.0.0.1:{server.server_port}/{name}.html", flush=True)
        try:
            if opened:
                from workspace_runner.runs import announce, on_stop
                # Leave the loop at a safe point, so that the active run is cancelled and its container removed.
                on_stop(stopped.append)
                server.service_actions = lambda: stopped and sys.exit(128 + stopped[0])
                # Cleaning up after a crash can wait for Docker. The notebook must not.
                for lab in opened.values():
                    threading.Thread(target=lab.recover, daemon=True).start()
            server.serve_forever(poll_interval=0.1)
        finally:
            if opened:
                active = any([lab.cancel()["cancelled"] for lab in opened.values()])
                if active:
                    # Print from the side, because a paused or full terminal would hold up the cleanup.
                    threading.Thread(target=announce, daemon=True, args=(
                        "Waiting for the active workspace run to stop.", sys.stdout)).start()
                for lab in opened.values():
                    lab.close()
                time.sleep(0.2 if active else 0)  # The page usually still gets its answer.
            if stopped:
                # Python's own exit would wait for any thread that is writing to such a terminal.
                os._exit(128 + stopped[0])


if __name__ == "__main__":
    main()
