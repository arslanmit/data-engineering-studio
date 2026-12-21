"""Capture measured incident evidence with the existing offline Spark image."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import uuid


IMAGE = "studio-spark-notebook:4.0.3"


def capture(scope):
    name = f"studio-spark-incidents-{uuid.uuid4().hex}"
    script = Path(__file__).with_name("scenarios.py").read_text()
    bootstrap = (
        "import sys, pathlib, subprocess; "
        "payload = pathlib.Path('/tmp/studio-scenarios.py'); "
        "payload.write_text(sys.stdin.read()); "
        "raise SystemExit(subprocess.call([sys.executable, '-IBu', str(payload), sys.argv[1]]))"
    )
    command = [
        "docker", "run", "--rm", "--name", name, "--pull=never", "--interactive",
        "--network=none", "--hostname=localhost", "--ipc=none", "--read-only",
        "--tmpfs", "/usr/local/lib/python3.12/site-packages/pyspark/work:rw,nosuid,nodev,size=32m,mode=1777",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=128m,mode=1777", "--workdir", "/tmp",
        "--user", "65534:65534", "--cap-drop=ALL", "--security-opt", "no-new-privileges=true",
        "--pids-limit=192", "--memory=1g", "--memory-swap=1g", "--cpus=2",
        "--ulimit", "core=0:0", "--log-driver", "none",
        "--env", "SPARK_LOCAL_IP=127.0.0.1", "--env", "HOME=/tmp",
        "--env", "SPARK_WORKER_DIR=/tmp/spark-worker",
        "--env", "SPARK_MASTER_OPTS=-Dspark.master.rest.enabled=false",
        "--env", "JAVA_TOOL_OPTIONS=-XX:ActiveProcessorCount=2 -XX:TieredStopAtLevel=1 -Djava.io.tmpdir=/tmp",
        "--entrypoint", "python", IMAGE, "-IBu", "-c", bootstrap, scope,
    ]
    try:
        result = subprocess.run(command, input=script, text=True, capture_output=True, timeout=255)
        if result.returncode:
            raise RuntimeError(result.stderr[-6000:])
        matches = [line.removeprefix("INCIDENTS_EVIDENCE ") for line in result.stdout.splitlines()
                   if line.startswith("INCIDENTS_EVIDENCE ")]
        if len(matches) != 1:
            raise RuntimeError("Container did not emit verifiable incident evidence")
        return json.loads(matches[0])
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scope", choices=("all", "local", "checkpoint", "executor"), default="all")
    args = parser.parse_args()
    scopes = ("local", "checkpoint", "executor") if args.scope == "all" else (args.scope,)
    results = [capture(scope) for scope in scopes]
    data = dict(execution="isolated_local_spark", generated_utc=datetime.now(timezone.utc).isoformat(),
                spark=results[0]["spark"], cases=[case for result in results for case in result["cases"]])
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    print(args.output)


if __name__ == "__main__":
    main()
