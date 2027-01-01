"""Own the disposable cluster of one run: a network without the internet, one computer, and a desk for the operator.

Everything carries the labels of the run, so a later recovery finds what a killed host has left behind.
"""

import base64
import contextlib
import hashlib
import io
import itertools
import json
import os
import secrets
import subprocess
import tarfile
import tempfile
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from web.script_runner import IMAGE as WORKER
from workspace_runner.container import RUN_LABEL, STORE_LABEL

NODE = "rancher/k3s:v1.37.4-k3s1@sha256:df13d70f3ae9f8b4fc60516ef6c78d6f7da7367e41016611ed9a7f2e9b804f9a"
PAUSE = "rancher/mirrored-pause:3.6@sha256:74c4244427b7312c5b901fe0f67cbc53683d06f4f24c6faee65d4182bf0fa893"
TOOLS = "studio-cluster-tools:1"
BUILD = f"docker build --tag {TOOLS} cluster/images/tools"
# Read once, so a long-running server works with the program that its records describe.
DESK = Path(__file__).with_name("desk.py").read_text(encoding="utf-8")
WORKER_NAME = "studio.local/worker:1"
IMAGES = {WORKER_NAME: WORKER, "docker.io/rancher/mirrored-pause:3.6": PAUSE}  # What the cluster needs, under the names that it knows.
NODE_MB, DESK_MB = 640, 320
TICK = 0.1
START_SECONDS = 180
LIFETIME = 900  # A cluster ends itself after these seconds, also if nobody is left who could remove it.
BEGAN = "studio.cluster.began"  # Each part of a cluster says when it was made, so anybody can tell a dead one.
AUDIT = {"apiVersion": "audit.k8s.io/v1", "kind": "Policy", "omitStages": ["RequestReceived"], "rules": [
    {"level": "Metadata", "userGroups": ["system:serviceaccounts:state-production", "system:serviceaccounts:state-staging",
                                         "system:serviceaccounts:state-shared", "system:serviceaccounts:rewards-production",
                                         "system:serviceaccounts:rewards-staging"]},
    {"level": "Metadata", "users": ["system:anonymous"]}, {"level": "None"}]}
# A stopped worker starts again after a second, and not after ten. This saves time and changes nothing else. A pod gets 64 processes.
KUBELET = {"apiVersion": "kubelet.config.k8s.io/v1beta1", "kind": "KubeletConfiguration", "podPidsLimit": 64, "crashLoopBackOff": {"maxContainerRestartPeriod": "1s"}}
# Kubernetes wants a default route, and this network has none. The bundled parts that no exercise needs stay off.
START = """
set -e
[ -f /etc/end ] || echo $(($(date +%s) + LIFETIME)) > /etc/end
rest=$(($(cat /etc/end) - $(date +%s)))
(sleep $((rest > 0 ? rest : 0)); kill -TERM 1) &  # The clock may have jumped while the computer slept.
echo "$AUDIT" > /etc/audit.json
mkdir -p /var/lib/rancher/k3s/agent/etc/kubelet.conf.d
echo "$KUBELET" > /var/lib/rancher/k3s/agent/etc/kubelet.conf.d/10-studio.conf
if [ ! -d /sys/class/net/dummy0 ]; then
  ip link add dummy0 type dummy
  ip link set dummy0 up
  ip addr add 203.0.113.254/31 dev dummy0
  ip route add default via 203.0.113.255 dev dummy0 metric 1000
fi
address=$(ip -4 -o addr show dev eth0 | awk '{print $4}' | cut -d/ -f1)
exec /bin/k3s server --node-name cluster --node-ip "$address" --flannel-iface eth0 --tls-san cluster \
  --disable=coredns,servicelb,traefik,local-storage,metrics-server --disable-cloud-controller --disable-helm-controller \
  --disable-network-policy --flannel-backend=host-gw --pause-image rancher/mirrored-pause:3.6 \
  --kube-apiserver-arg=audit-policy-file=/etc/audit.json --kube-apiserver-arg=audit-log-path=/var/log/audit.log \
  '--kubelet-arg=eviction-hard=memory.available<1Mi,nodefs.available<1Mi' \
  --kubelet-arg=image-gc-high-threshold=100 --kubelet-arg=image-gc-low-threshold=99
"""


class Stopped(Exception):
    """The run was cancelled or came to its deadline."""


class Broken(RuntimeError):
    """Docker or the cluster did not do what every run needs."""


def docker(*arguments, timeout=60, text=None):
    """Run one client command in its own session, out of reach of a terminal interrupt."""
    try:
        done = subprocess.run(["docker", *arguments], capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
                              input=text, stdin=subprocess.DEVNULL if text is None else None, start_new_session=True)
    except subprocess.TimeoutExpired:
        raise Broken(f"Docker did not answer in time: docker {arguments[0]}") from None
    if done.returncode:
        raise Broken(f"docker {arguments[0]} failed: {done.stderr.strip()[-400:]}")
    return done.stdout


def scratch():
    """Return a folder of this user that outlives the process, so the next one does not have to read the images again."""
    place = Path(tempfile.gettempdir()) / f"studio-cluster-{os.getuid()}"
    place.mkdir(mode=0o700, exist_ok=True)
    if place.is_symlink() or place.stat().st_uid != os.getuid():
        raise Broken(f"{place} belongs to somebody else.")
    return place


saving = threading.Lock()


def archive():
    """Put the images into one file, each under its name. A cluster without the internet reads it when it starts."""
    with saving:
        name = hashlib.sha256(json.dumps(IMAGES).encode()).hexdigest()[:12]
        place, own, index = scratch() / f"images-{name}.tar", scratch() / f"images-{name}.{os.getpid()}", []
        for draft in scratch().glob("images-*.*.*"):  # What a killed process has begun.
            if draft.stat().st_mtime < time.time() - 3600:
                draft.unlink(missing_ok=True)
        if place.exists():
            return place
        try:
            with tarfile.open(f"{own}.part", "w") as whole:
                known = set()
                for name, image in IMAGES.items():
                    docker("save", "--output", f"{own}.one", image, timeout=120)
                    with tarfile.open(f"{own}.one") as one:
                        for member in one:
                            if member.name.startswith("blobs/") and member.isfile() and member.name not in known:
                                whole.addfile(member, one.extractfile(member))
                                known.add(member.name)
                        entry = json.load(one.extractfile("index.json"))["manifests"][0]
                    index.append({**entry, "annotations": {"io.containerd.image.name": name}})
                for name, content in (("oci-layout", {"imageLayoutVersion": "1.0.0"}), ("index.json", {"schemaVersion": 2, "manifests": index})):
                    body = json.dumps(content).encode()
                    about = tarfile.TarInfo(name)
                    about.size = len(body)
                    whole.addfile(about, io.BytesIO(body))
            Path(f"{own}.part").rename(place)
        finally:
            for draft in ("one", "part"):
                Path(f"{own}.{draft}").unlink(missing_ok=True)
    return place


def sweep(store_id, run_ids=None):
    """Remove the clusters of one workspace, or only those of some runs. Return the runs that still had one, or None if Docker cannot confirm it."""
    found = set()
    try:
        for kind, remove in (("container", ("rm", "--force", "--volumes")), ("network", ("network", "rm"))):
            listing = ("ps", "--all", "--no-trunc") if kind == "container" else ("network", "ls", "--no-trunc")
            rows = [line.split() for line in docker(*listing, "--filter", f"label={STORE_LABEL}={store_id}", "--filter", "name=studio-cluster-",
                                                    "--format", f'{{{{.ID}}}} {{{{.Label "{RUN_LABEL}"}}}}').splitlines()]
            wanted = [(key, run) for key, run in rows if run_ids is None or run in run_ids]
            if wanted:
                docker(*remove, *(key for key, _ in wanted), timeout=120)
                found.update(run for _, run in wanted)
    except (Broken, ValueError):
        return None
    return found


def bury():
    """Remove the clusters of anybody that are older than a cluster can live. Their host was killed, and no store may know them any more.

    A part that still runs stays, whatever the clock says, and Docker keeps a network that is in use.
    """
    ended = ("ps", "--all", "--filter", "status=exited", "--filter", "status=created", "--filter", "status=dead")
    for listing, remove in ((ended, ("rm", "--volumes")), (("network", "ls"), ("network", "rm"))):
        rows = [line.split() for line in docker(*listing, "--no-trunc", "--filter", f"label={BEGAN}", "--format", f'{{{{.ID}}}} {{{{.Label "{BEGAN}"}}}}').splitlines()]
        for key in [key for key, began in rows if int(began) + LIFETIME + 60 < time.time()]:
            with contextlib.suppress(Broken):  # Somebody else may be removing it at this moment.
                docker(*remove, key, timeout=120)


class Machine:
    def __init__(self, store_id, run_id, *, stop=lambda: None):
        self.name, self.stop = f"studio-cluster-{run_id}", stop
        self.node, self.desk = f"{self.name}-node", f"{self.name}-desk"
        self.labels = ["--label", f"{STORE_LABEL}={store_id}", "--label", f"{RUN_LABEL}={run_id}", "--label", f"{BEGAN}={int(time.time())}"]
        self.process, self.waiting, self.numbers, self.deaf = None, {}, itertools.count(), False
        self.started = {}
        self.agent = f"studio-director-{secrets.token_hex(8)}"  # Nobody else can call themselves like this.

    # Building it

    def open(self):
        began = time.monotonic()
        docker("network", "create", "--internal", *self.labels, self.name)
        with ThreadPoolExecutor(2) as pool:
            for part in [pool.submit(self._start_node), pool.submit(self._start_desk)]:
                part.result()
        self.wait_for_api()
        self.desk_address = docker("inspect", "--format", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", self.desk).strip()
        self.started["seconds"] = round(time.monotonic() - began, 1)
        return self

    def _start_node(self):
        memory = f"{NODE_MB}m"
        docker("create", "--name", self.node, "--hostname", "cluster", *self.labels, "--pull=never", "--privileged",
               "--network", self.name, "--network-alias", "cluster", "--memory", memory, "--memory-swap", memory, "--cpus", "2",
               "--pids-limit", "2048", "--tmpfs", "/run", "--tmpfs", "/var/run", "--env", f"AUDIT={json.dumps(AUDIT)}",
               "--env", "GOGC=30", "--env", "GOMEMLIMIT=200MiB", "--env", f"KUBELET={json.dumps(KUBELET)}", "--env", f"LIFETIME={LIFETIME}",
               "--entrypoint", "/bin/sh", NODE, "-c", START)
        with tempfile.TemporaryDirectory(dir=scratch()) as folder:
            (Path(folder) / "agent/images").mkdir(parents=True)  # docker cp makes no folders in the container, but it copies them.
            os.link(archive(), Path(folder) / "agent/images/studio.tar")
            docker("cp", "--quiet", f"{folder}/.", f"{self.node}:/var/lib/rancher/k3s", timeout=120)
        docker("start", self.node)

    def _start_desk(self):
        memory = f"{DESK_MB}m"
        docker("create", "--name", self.desk, *self.labels, "--pull=never", "--interactive", "--network", self.name,
               "--read-only", "--cap-drop=ALL", "--security-opt", "no-new-privileges=true", "--user", "65534:65534",
               "--tmpfs", "/work:rw,nosuid,nodev,size=64m,mode=1777", "--workdir", "/work", "--memory", memory, "--memory-swap", memory,
               "--cpus", "2", "--pids-limit", "256", "--log-driver", "none", TOOLS, "python", "-I", "-B", "-u", "-c", DESK)
        self.process = subprocess.Popen(["docker", "start", "--attach", "--interactive", self.desk], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        ready = self.waiting["ready"] = Future()
        self.listener = threading.Thread(target=self._listen, daemon=True)
        self.listener.start()
        self._result(ready, 30)

    def wait_for_api(self):
        """A start takes ten seconds here, and more than a minute on a bad day. If it fails, the cluster itself has to say why."""
        try:
            self.start_talking()
        except Broken as error:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                said = subprocess.run(["docker", "logs", "--tail", "3", self.node], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      encoding="utf-8", errors="replace", timeout=20, start_new_session=True).stdout
                error = f"{error} It said last:\n{said[-1500:]}"
            raise Broken(error) from None

    def start_talking(self):
        config = self.until(lambda: self.sh("cat /etc/rancher/k3s/k3s.yaml", check=False), START_SECONDS, "The cluster wrote no keys.")
        read = {line.split(":")[0].strip(): line.split(":", 1)[1].strip() for line in config.splitlines() if "-data:" in line}
        self.admin = {name: base64.b64decode(read[f"{field}-data"]).decode() for name, field in (
            ("ca", "certificate-authority"), ("cert", "client-certificate"), ("key", "client-key"))}
        self.ask("keys", **self.admin, name=self.agent)
        self.until(lambda: self.api("GET", "/readyz")["status"] in (200, 0) and self.node_is_ready(), START_SECONDS, "The cluster did not get ready.")

    def node_is_ready(self):
        found = self.api("GET", "/api/v1/nodes/cluster")
        return found["status"] == 200 and any(row["type"] == "Ready" and row["status"] == "True" for row in found["body"]["status"].get("conditions", []))

    # Using it

    def until(self, look, seconds, problem):
        deadline = time.monotonic() + seconds
        while not (found := look()):
            self.stop()
            if time.monotonic() > deadline:
                raise Broken(problem)
            time.sleep(TICK)
        return found

    def sh(self, script, *, check=True, timeout=30):
        """Run a command on the computer of the cluster, as its owner could."""
        try:
            return docker("exec", self.node, "sh", "-c", script, timeout=timeout)
        except Broken:
            if check:
                raise
            return ""

    def _listen(self):
        for line in self.process.stdout:
            message = json.loads(line)
            waiting = self.waiting.pop(message.get("id", "ready"), None)
            if waiting is None:
                continue
            if "problem" in message:
                waiting.set_exception(Broken(f"The desk could not do it. {message['problem']}"))
            else:
                waiting.set_result(message.get("answer"))
        self.deaf = True  # Nobody hears the desk any more, so nobody may wait for it.

    def _result(self, future, seconds):
        deadline = time.monotonic() + seconds
        while not future.done():
            self.stop()
            if time.monotonic() > deadline or self.deaf and not future.done():
                raise Broken("The desk did not answer in time." if not self.deaf else "The desk stopped working.")
            time.sleep(TICK / 5)
        return future.result()

    def ask(self, do, *, seconds=110, **question):
        number, future = next(self.numbers), Future()
        self.waiting[number] = future
        try:
            self.process.stdin.write(json.dumps({"id": number, "do": do, **question}) + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError):
            raise Broken("The desk stopped working.") from None
        return self._result(future, seconds)

    def api(self, method, path, body=None, **options):
        return self.ask("api", method=method, path=path, body=body, **options)

    def restart(self):
        """Cut the power of the computer and switch it on again."""
        docker("kill", self.node)
        docker("start", self.node)
        self.wait_for_api()

    # Removing it

    def close(self):
        """Remove everything, and count what Docker still shows of it afterwards."""
        if self.process:
            self.process.kill()
            self.listener.join(5)  # It reads until the end that the kill brings.
            for pipe in (self.process.stdin, self.process.stdout):
                with contextlib.suppress(OSError, ValueError):
                    pipe.close()
            self.process.wait()
        volumes = []
        with contextlib.suppress(Broken):
            volumes = [mount["Name"] for mount in json.loads(docker("inspect", "--format", "{{json .Mounts}}", self.node)) if mount["Type"] == "volume"]
        for _ in range(3):
            with contextlib.suppress(Broken):
                for name in (self.node, self.desk):
                    if docker("ps", "--all", "--quiet", "--filter", f"name=^{name}$").strip():
                        docker("rm", "--force", "--volumes", name, timeout=120)
                if docker("network", "ls", "--quiet", "--filter", f"name=^{self.name}$").strip():
                    docker("network", "rm", self.name)
                break
        run = self.labels[3]
        return {"containers": len(docker("ps", "--all", "--quiet", "--filter", f"label={run}").split()),
                "networks": len(docker("network", "ls", "--quiet", "--filter", f"label={run}").split()),
                "volumes": len(set(volumes) & set(docker("volume", "ls", "--quiet").split())), "volumes_before": len(volumes)}
