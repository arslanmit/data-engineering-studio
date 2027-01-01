"""Work at the desk of the operator, a container beside the cluster and without any other network.

The host sends one JSON object per line on standard input, and each answer carries the number of its question. The desk
runs Terraform, asks the API of the cluster as anybody whose token it gets, and plays the source of the deliveries.
Nothing here decides or judges. The host does both.
"""

import base64
import gzip
import http.client
import json
import os
import platform
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import metadata
from pathlib import Path

WORK, API, PORT = Path("/work"), "https://cluster:6443", 8080
agent = ["studio-director"]  # The audit log tells the questions of the host from those of Terraform and of the workers by this name.
speaking = threading.Lock()


def say(message):
    with speaking:
        sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
        sys.stdout.flush()


class Source:
    """Hand out the deliveries of one environment in their order. What the worker has confirmed never comes again."""

    def __init__(self, password, deliveries, pause_after):
        self.password, self.waiting, self.open_until = password, list(enumerate(deliveries)), pause_after
        self.log, self.asked, self.guard = [], 0, threading.Lock()

    def hear(self):
        """Count a question. One with a wrong password counts as well, because it shows that a program runs."""
        with self.guard:
            self.asked += 1

    def next(self):
        with self.guard:
            if not self.waiting:
                return {"empty": True}
            number, delivery = self.waiting[0]
            if number >= self.open_until:
                return {"later": True}
            self.log.append(["sent", number])
            return {"number": number, "delivery": delivery}

    def confirm(self, number):
        with self.guard:
            if self.waiting and self.waiting[0][0] == number:
                self.waiting.pop(0)
                self.log.append(["confirmed", number])


sources = {}


class Counter(BaseHTTPRequestHandler):
    """Serve the source over HTTP. The path names the environment, and its password opens it."""

    def log_message(self, *_):
        pass

    def answer(self, status, body=None):
        body = json.dumps(body or {}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def source(self):
        found = sources.get(self.path.strip("/"))
        if found:
            found.hear()
        if found and self.headers.get("Authorization") == f"Bearer {found.password}":
            return found
        if found:
            found.log.append(["refused", None])
        self.answer(403)
        return None

    def do_GET(self):
        if found := self.source():
            self.answer(200, found.next())

    def do_POST(self):
        if found := self.source():
            found.confirm(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["number"])
            self.answer(200)


class Shop(ThreadingHTTPServer):
    daemon_threads, request_queue_size = True, 64


def context_for(files):
    """Trust only the certificate of this cluster. The administrator proves who they are with a certificate, too."""
    context = ssl.create_default_context(cadata=files["ca"])
    # The certificate of a small cluster lacks an extension that newer versions of Python insist on.
    context.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    if "cert" in files:
        for name in ("cert", "key"):
            (WORK / f"admin.{name}").write_text(files[name])
        context.load_cert_chain(WORK / "admin.cert", WORK / "admin.key")
    return context


contexts = {}


def keys(ca, cert, key, name):
    agent[0] = name
    contexts["admin"], contexts["others"] = context_for({"ca": ca, "cert": cert, "key": key}), context_for({"ca": ca})
    return {}


def api(method, path, body=None, token=None, kind="application/json", timeout=20):
    headers = {"Accept": "application/json", "User-Agent": agent[0], **({"Content-Type": kind} if body is not None else {}),
               **({"Authorization": f"Bearer {token}"} if token else {})}
    request = urllib.request.Request(API + path, method=method, headers=headers, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=contexts["others" if token is not None else "admin"]) as answer:
            return {"status": answer.status, "body": json.loads(answer.read() or b"null")}
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8", "replace")
        return {"status": error.code, "body": json.loads(text) if text.startswith("{") else text}
    except (OSError, ValueError) as error:
        return {"status": 0, "body": f"{type(error).__name__}: {error}"}


def everything():
    """List each object of the whole cluster, whatever its kind, with only its name, its number and its owner."""
    line = http.client.HTTPSConnection("cluster", 6443, timeout=20, context=contexts["admin"])

    def get(path, accept="application/json"):
        for _ in range(60):
            line.request("GET", path, headers={"Accept": accept, "User-Agent": agent[0]})
            answer = line.getresponse()
            body = answer.read()
            if answer.status == 200:
                return json.loads(body)
            if answer.status not in (404, 429, 503):
                break
            time.sleep(0.5)  # A young cluster still prepares some of its lists and asks for a moment.
        raise ValueError(f"{path} answered {answer.status}")

    groups = ["/api/v1", *(f"/apis/{group['preferredVersion']['groupVersion']}" for group in get("/apis")["groups"])]
    found = []
    for group in groups:
        for kind in get(group)["resources"]:
            if "/" in kind["name"] or "list" not in kind["verbs"]:
                continue
            for item in get(f"{group}/{kind['name']}", "application/json;as=PartialObjectMetadataList;g=meta.k8s.io;v=v1")["items"] or []:
                about = item["metadata"]
                if "uid" not in about:
                    continue  # The API makes such an answer up for each question. It is no object.
                found.append({"kind": kind["kind"], "room": about.get("namespace", ""), "name": about["name"], "uid": about["uid"],
                              "owned": bool(about.get("ownerReferences")), "leaving": "deletionTimestamp" in about,
                              "environment": about.get("labels", {}).get("environment")})
    line.close()
    return found


def states():
    """Read each state that Terraform keeps in the cluster: the number of its version, its line of versions, and the objects in it."""
    found = []
    for secret in api("GET", "/api/v1/secrets?labelSelector=tfstate%3Dtrue")["body"]["items"] or []:
        state = json.loads(gzip.decompress(base64.b64decode(secret["data"]["tfstate"])))
        found.append({"room": secret["metadata"]["namespace"], "name": secret["metadata"]["name"], "serial": state["serial"], "lineage": state["lineage"],
                      "holds": sorted(instance["attributes"]["id"] + " " + resource["type"] for resource in state["resources"]
                                      if resource["mode"] == "managed" for instance in resource["instances"]),
                      "text": json.dumps(state)})
    return found


def about():
    return {"python": platform.python_version(), "machine": platform.machine(),
            "packages": {package.metadata["Name"]: package.version for package in metadata.distributions()},
            "terraform": json.loads(subprocess.check_output(["terraform", "version", "-json"], text=True))["terraform_version"],
            "provider": next(Path("/mirror").glob("*/*/kubernetes/*")).name}


def write(folder, files):
    base = WORK / folder
    shutil.rmtree(base, ignore_errors=True)
    for name, body in files.items():
        (base / name).parent.mkdir(parents=True, exist_ok=True)
        (base / name).write_bytes(base64.b64decode(body))
    return {}


def replace(place, by):
    shutil.copyfile(WORK / by, WORK / place)
    return {}


running = {}


def terraform(folder, arguments, variables, name=None, timeout=100):
    """Run one command to its end, or keep it at its question if it has a name. Then answer() finishes it."""
    environment = {"PATH": os.environ["PATH"], "HOME": "/work", "TMPDIR": "/work", "GOGC": "40", **{
        key: value for key, value in os.environ.items() if key.startswith("TF_")}, **variables}
    process = subprocess.Popen(["terraform", *arguments], cwd=WORK / folder, env=environment, text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if name:
        running[name] = process
        return {}
    return finish(process, "", timeout)


def finish(process, text, timeout=100):
    began = time.monotonic()
    try:
        out, _ = process.communicate(text, timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        out, _ = process.communicate()
        out += "\nThe desk ended this command, because it took too long."
    return {"code": process.returncode, "out": out, "seconds": round(time.monotonic() - began, 2)}


def answer(name, text):
    return finish(running.pop(name), text)


def open_source(name, password, deliveries, pause_after):
    sources[name] = Source(password, deliveries, pause_after)
    return {}


def go_on(name, until):
    sources[name].open_until = until
    return {}


def change_password(name, password):
    sources[name].password = password
    return {}


def log_of(name):
    return {"log": sources[name].log, "left": len(sources[name].waiting), "asked": sources[name].asked}


ACTIONS = {action.__name__: action for action in (
    about, keys, api, everything, states, write, replace, terraform, answer, open_source, go_on, change_password, log_of)}


def main():
    threading.Thread(target=Shop(("0.0.0.0", PORT), Counter).serve_forever, daemon=True).start()
    say({"ready": True})

    def work(question):
        number = question.pop("id")
        try:
            say({"id": number, "answer": ACTIONS[question.pop("do")](**question)})
        except Exception as error:
            say({"id": number, "problem": f"{type(error).__name__}: {error}"})

    for line in sys.stdin:
        threading.Thread(target=work, args=(json.loads(line),), daemon=True).start()


if __name__ == "__main__":
    main()
