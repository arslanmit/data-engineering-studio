"""Run opt-in local Python scripts in a fresh constrained Docker container."""

import os
import selectors
import subprocess
import tempfile
import time
import uuid

IMAGE = "python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
MAX_SOURCE = 8192
MAX_OUTPUT = 16384
TIMEOUT = 5


def run_script(source):
    if not isinstance(source, str) or not source.strip():
        return {"error": "Enter a Python script."}
    try:
        body = source.encode("utf-8")
    except UnicodeEncodeError:
        return {"error": "Enter valid UTF-8 Python source."}
    if len(body) > MAX_SOURCE:
        return {"error": "Use a script of up to 8192 bytes."}

    name = "studio-python-" + uuid.uuid4().hex
    create = [
        "docker", "create", "--name", name, "--label", "studio.python-playground=true",
        "--pull=never", "--interactive", "--network=none", "--ipc=none", "--read-only",
        "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=8m,mode=1777",
        "--workdir", "/tmp", "--user", "65534:65534", "--cap-drop=ALL",
        "--security-opt", "no-new-privileges=true", "--pids-limit", "32",
        "--memory", "96m", "--memory-swap", "96m", "--cpus", "0.5",
        "--ulimit", "nofile=64:64", "--ulimit", "core=0:0", "--log-driver", "none",
        IMAGE, "python", "-I", "-B", "-u", "-",
    ]
    try:
        subprocess.run(create, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=10, check=True)
        return collect(name, body)
    except (OSError, subprocess.SubprocessError):
        return {"error": "Docker could not start the script runner. Check the local Docker engine and image."}
    finally:
        try:
            subprocess.run(["docker", "rm", "--force", name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired):
            # Keep the unique name and label available for operator cleanup.
            print(f"Check cleanup of container {name}.", flush=True)


def collect(name, body):
    with tempfile.TemporaryFile() as script:
        script.write(body)
        script.seek(0)
        with subprocess.Popen(["docker", "start", "--attach", "--interactive", name],
                              stdin=script, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as process:
            deadline = time.monotonic() + TIMEOUT
            output = bytearray()
            status = "timeout"
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while selector.select(max(0, deadline - time.monotonic())):
                        if time.monotonic() >= deadline:
                            break
                        chunk = os.read(process.stdout.fileno(), MAX_OUTPUT + 1 - len(output))
                        if not chunk:
                            return {"status": "exited", "exit_code": process.wait(timeout=1),
                                    "output": output.decode("utf-8", errors="replace")}
                        output.extend(chunk)
                        if len(output) > MAX_OUTPUT:
                            status = "output_limit"
                            break
            finally:
                if process.poll() is None:
                    process.kill()
            return {"status": status, "output": output[:MAX_OUTPUT].decode("utf-8", errors="replace")}
