"""Serve the built notebook and run cells on an explicitly local Docker engine."""

import argparse
import functools
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
import threading
import time
import uuid

IMAGE = "studio-spark-notebook:4.0.3"
LANGUAGES = {"sql", "pyspark", "scala"}
MAX_CODE_BYTES = 12_288
MAX_REQUEST_BYTES = 80_000
MAX_OUTPUT_BYTES = 24_576
TIMEOUT_SECONDS = 150
SLOT = threading.Lock()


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


def validate_source(code):
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Enter a cell to run.")
    body = code.encode("utf-8")
    if len(body) > MAX_CODE_BYTES:
        raise ValueError(f"Enter at most {MAX_CODE_BYTES} bytes of code.")
    return body


def run_cell(language, code, *, timeout=TIMEOUT_SECONDS):
    if not isinstance(language, str) or language not in LANGUAGES:
        raise ValueError("Choose sql, pyspark or scala.")
    body = validate_source(code)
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
        super().do_GET()

    def do_HEAD(self):
        if self.allowed_host():
            super().do_HEAD()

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
        if self.path not in {"/api/cell", "/api/grade"}:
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
            if not isinstance(envelope, dict) or set(envelope) != {"language", "code"}:
                raise ValueError("Send language and code.")
            language, code = envelope["language"], envelope["code"]
            validate_source(code)
        except (ValueError, TimeoutError) as error:
            self.respond({"output": "", "error": str(error)}, HTTPStatus.BAD_REQUEST)
            return
        if not SLOT.acquire(blocking=False):
            self.respond({"output": "", "error": "Wait for the current cell to finish."}, HTTPStatus.CONFLICT)
            return
        try:
            if self.path == "/api/grade":
                if language not in ("sql", "sql-count"):
                    raise ValueError("Submit SQL for this challenge.")
                from lakehouse.grading import grade
                result = grade(code, "count") if language == "sql-count" else grade(code)
            else:
                result = run_cell(language, code)
            self.respond(result)
        except ValueError as error:
            self.respond({"output": "", "error": str(error)}, HTTPStatus.BAD_REQUEST)
        except (OSError, subprocess.SubprocessError):
            self.respond({"output": "", "error": "Local Docker is unavailable."}, HTTPStatus.SERVICE_UNAVAILABLE)
        finally:
            SLOT.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Output directory from scripts/build_site.py")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    root = args.site.resolve()
    if not (root / "notebook.html").is_file():
        parser.error("Build the notebook site before starting the server.")
    handler = functools.partial(NotebookHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Notebook: http://127.0.0.1:{server.server_port}/notebook.html", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
