"""Test the disposable cluster without Docker: replay recorded stories, direct new ones in a pretended cluster, and script Docker."""

import base64
import contextlib
import copy
import functools
import hashlib
import io
import json
import os
import re
import secrets
import shlex
import shutil
import sys
import tarfile
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from cluster import acceptance, machine
from cluster.lab import SAFE, told
from cluster.machine import Broken, Stopped
from tests.workspace_support import DONE, ROOT, message, output, removed
from workspace_runner import container
from workspace_runner.manifest import canonical

# Another file can be judged before somebody publishes it.
EVIDENCE = Path(os.environ.get("STUDIO_CLUSTER_EVIDENCE", ROOT / "docs/evidence/cluster.json"))
ENVIRONMENTS = ("production", "staging")
APP = (("ConfigMap", "program"), ("Secret", "source"), ("PersistentVolumeClaim", "ledger"), ("Deployment", "worker"))
TYPES = {"ConfigMap": "kubernetes_config_map_v1", "Secret": "kubernetes_secret_v1", "Deployment": "kubernetes_deployment_v1",
         "PersistentVolumeClaim": "kubernetes_persistent_volume_claim_v1"}
RESOURCES = {"ConfigMap": "configmaps", "Secret": "secrets", "Deployment": "deployments", "PersistentVolumeClaim": "persistentvolumeclaims"}


# The recorded stories

@functools.cache
def _evidence():
    return EVIDENCE.read_text(encoding="utf-8")


def evidence():
    """Return a copy of the recorded evidence that a test may change."""
    return json.loads(_evidence())


@functools.cache
def _stories():
    found = json.loads(_evidence())
    return {canonical({**SAFE, **run["request"]}): run for part in acceptance.PLAN for run in found[part]}


def story_of(request):
    """Return the recorded run of a request. A decision that does not belong to its incident makes no difference."""
    chosen = told({name: request.get(name, safe) for name, safe in {"incident": None, **SAFE}.items()})
    return copy.deepcopy(_stories()[canonical(chosen)])


def recorded(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for runner.run by sending the recorded rows of the same choice. Edited files make no difference."""
    run = story_of(json.loads(payload)["parameters"])
    needs = run["attempt"]["manifest"]["dependencies"]
    for line in (message(op="runtime", **{name: needs[name] for name in ("python", "machine", "packages")}),
                 *(line for name, rows in run["datasets"].items() for line in output(f"{name}/part-00000.jsonl", rows)), DONE):
        if cancel.is_set():
            return container.Outcome("cancelled")
        on_line(line)
    return container.Outcome("exited", 0)


def a_key():
    """Make up something that looks like the token of an account. It stands in no file, or a scanner would take it for a real one."""
    return ".".join(base64.urlsafe_b64encode(part).decode().rstrip("=") for part in (
        b'{"alg":"RS256"}', b'{"sub":"system:serviceaccount:rewards-staging:worker"}', secrets.token_bytes(24)))


class LocalCase(unittest.TestCase):
    """Never ask Docker about containers that these tests do not have."""

    def setUp(self):
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.enterContext(patch("cluster.lab.bury", lambda: None))
        self.enterContext(patch("cluster.runner.sweep", removed))


# A pretended cluster

def rights_in(text):
    """Read the rights of a deployer out of platform/main.tf: a set of (resource, verb) for each kind of room."""
    found = {}
    for kind, body in re.findall(r'resource "kubernetes_role_v1" "(\w+)" \{\n(.*?)\n\}\n', text, re.DOTALL):
        rules = re.findall(r'api_groups = \[(.*?)\]\n\s+resources  = \[(.*?)\].*?\n\s+verbs      = \[(.*?)\]', body)
        found[kind] = {("/".join(filter(None, (*json.loads(f"[{group}]"), resource))), verb) for group, resources, verbs in rules
                       for resource in json.loads(f"[{resources}]") for verb in json.loads(f"[{verbs}]")}
    return found


reading = threading.Lock()


class PretendedMachine:
    """Stand in for cluster.machine.Machine with a cluster of dictionaries that follows the rules of the README.

    The real director plays its stories in it. It reads the real files of the project: which state a folder names, who may
    change what, and which doors the thief tries. The tests compare its rows with those of the recorded clusters, so it cannot
    invent rules of its own. `broken` holds tricks for the tests: a name of a question, and what happens instead of the answer.
    `late` objects of the cluster appear one after another, and Terraform saves its state `saves` times, as it does on a slow computer.
    """

    desk_address, agent = "192.0.2.3", "studio-director-of-this-run"
    admin = {"ca": "the-certificate-of-the-cluster", "cert": "the-certificate-of-the-administrator", "key": "the-key-of-the-administrator"}

    def __init__(self, store_id="store", run_id="run", *, stop=lambda: None, broken=None, left=None, late=(), saves=1):
        self.stop, self.broken, self.rest_of_it, self.late, self.saves = stop, broken or {}, left, [*late], saves
        self.things, self.files, self.states, self.sources, self.workers = {}, {}, {}, {}, {}
        self.disks, self.keys, self.audit, self.platform, self.built = {}, {}, [], set(), {}
        self.workspace, self.locked, self.question, self.closed, self.asked = "default", None, None, False, []
        self.rights, self.edit, self.crown, self.deployers, self.bindings = {}, False, False, {}, {}
        for thing in (("Namespace", "", "default"), ("ServiceAccount", "default", "default"), ("ConfigMap", "default", "kube-root-ca.crt"),
                      ("Node", "", "cluster"), ("Lease", "kube-system", "leader")):
            self.add(*thing)

    def open(self):
        self.trick("open")
        self.stop()
        return self

    def close(self):
        self.closed = True
        return {"containers": 0, "networks": 0, "volumes": 0, "volumes_before": 4, **(self.rest_of_it or {})}

    def trick(self, name):
        if name in self.broken:
            found = self.broken[name]
            return found() if callable(found) else found
        return None

    def until(self, look, seconds, problem):
        for _ in range(60):  # Nothing here takes time, so more looks would find nothing else.
            self.stop()
            if found := look():
                return found
        raise Broken(problem)

    def ask(self, do, *, seconds=110, **question):
        self.stop()
        self.asked.append((do, question))
        found = self.trick(do)
        return getattr(self, f"do_{do}")(**question) if found is None else found

    # Objects

    def add(self, kind, room, name, environment=None, owned=False):
        self.things[kind, room, name] = {"uid": secrets.token_hex(8), "environment": environment, "owned": owned}

    def remove(self, kind, room, name):
        """Remove an object and whatever goes with it: a claim takes its disk and the data, a deployment its pod."""
        if self.things.pop((kind, room, name), None) is None:
            return
        environment = room.removeprefix("rewards-")
        if kind == "PersistentVolumeClaim":
            self.things.pop(("PersistentVolume", "", f"ledger-{environment}"), None)
            self.disks[environment] = None
        if kind == "Deployment":
            self.things.pop(("Pod", room, self.workers.pop(environment)["name"]))
        if kind == "Namespace":
            for thing in [thing for thing in self.things if thing[1] == name]:
                del self.things[thing]
            self.states = {place: state for place, state in self.states.items() if place[0] != name}

    def do_everything(self):
        hidden, self.late = self.late, self.late[1:]
        kept = {(kind, room, prefix + name): {"uid": state["lineage"], "environment": None, "owned": False} for (room, name), state in self.states.items()
                for kind, prefix in (("Secret", ""), ("Lease", "lock-"))}  # Terraform keeps a state in a secret, and its lock beside it.
        return [{"kind": kind, "room": room, "name": name, "leaving": False, **about} for (kind, room, name), about in {**self.things, **kept}.items()
                if (kind, room, name) not in hidden]

    def do_states(self):
        return [{"room": room, "name": name, "serial": state["serial"], "lineage": state["lineage"], "text": json.dumps(state),
                 "holds": sorted(f"{place}/{name} {TYPES[kind]}" for kind, place, name in state["holds"])} for (room, name), state in self.states.items()]

    def do_about(self):
        return {"python": "3.12.0", "machine": "test", "packages": {"pip": "25.0.1"}, "terraform": acceptance.VERSIONS["terraform"],
                "provider": acceptance.VERSIONS["provider"]}

    # Workers and their source

    def do_open_source(self, name, password, deliveries, pause_after):
        self.sources[name] = {"password": password, "waiting": list(enumerate(deliveries)), "until": pause_after, "asked": 0}

    def do_go_on(self, name, until):
        self.sources[name]["until"] = until
        self.work(name)

    def do_change_password(self, name, password):
        self.sources[name]["password"] = password
        self.work(name)

    def do_log_of(self, name):
        source = self.sources[name]
        source["asked"] += name in self.workers  # It asks all the time.
        return {"left": len(source["waiting"]), "asked": source["asked"]}

    def start_pod(self, environment):
        if environment in self.workers:
            del self.things["Pod", f"rewards-{environment}", self.workers[environment]["name"]]
        facts, name = self.built[environment], f"worker-{secrets.token_hex(4)}"
        self.add("Pod", f"rewards-{environment}", name, owned=True)
        self.workers[environment] = {"name": name, "container": f"containerd://{secrets.token_hex(32)}", "starts": 1, "ended": None, "memory": {}, "key": a_key(), **facts}
        if facts["token"]:
            self.keys[self.workers[environment]["key"]] = (f"rewards-{environment}", "worker")
        self.work(environment)

    def start_again(self, environment, ended):
        """Start a new container in the same pod."""
        worker = self.workers[environment]
        worker.update(container=f"containerd://{secrets.token_hex(32)}", starts=worker["starts"] + 1, ended=ended)
        if worker["ledger"] == "container":
            worker["memory"] = {}
        self.work(environment)

    def ledger(self, environment):
        worker = self.workers[environment]
        return self.disks[environment] if worker["ledger"] == "volume" else worker["memory"]

    def work(self, environment):
        source, worker = self.sources[environment], self.workers.get(environment)
        while worker and worker["password"] == source["password"] and source["waiting"] and source["waiting"][0][0] < source["until"]:
            _, delivery = source["waiting"].pop(0)
            self.ledger(environment)[delivery["event_id"]] = delivery

    # Terraform

    def do_write(self, folder, files):
        self.files = {name: body for name, body in self.files.items() if not name.startswith(f"{folder}/")}
        self.files |= {f"{folder}/{name}": base64.b64decode(body).decode() for name, body in files.items()}

    def do_replace(self, place, by):
        self.files[place] = self.files[by]

    def do_answer(self, name, text):
        question, self.question, self.locked = self.question, None, None
        return self.do_terraform(**question) if text == "yes\n" else {"code": 1, "out": "Apply cancelled."}

    def do_terraform(self, folder, arguments, variables, name=None, timeout=100):
        who, main = variables["KUBE_CONFIG_PATH"].split("/")[3], self.files[f"{folder}/main.tf"]
        if arguments[0] == "init":
            return said("Terraform has been successfully initialized!")
        if folder.endswith("platform"):
            return self.change_platform(arguments)
        room = re.search(r'namespace +=\s"(state-\w+)"', main)[1]
        if f"{folder}/state_override.tf" in self.files:  # A state on the computer of the operator, which is empty at first.
            return said("No changes. No objects need to be destroyed.\n\nDestroy complete! Resources: 0 destroyed.")
        if who != room.removeprefix("state-"):
            return said(f'╷\n│ Error: secrets is forbidden: User "system:serviceaccount:deployer-{who}:deployer" cannot list resource "secrets" '
                        f'in API group "" in the namespace "{room}"\n│\n╵', 1)
        self.note(who, room, "secrets", "list", "get")
        if arguments[0] == "workspace":
            self.workspace = arguments[-2]
            for each in ("default", self.workspace):
                self.states.setdefault((room, f"tfstate-{each}-rewards"), {"serial": 1, "lineage": secrets.token_hex(8), "holds": [], "outputs": {}})
            return said(f'Switched to workspace "{self.workspace}".')
        if name:
            self.question, self.locked = {"folder": folder, "arguments": arguments, "variables": variables}, room
            return {}
        if self.locked == room:
            return said("╷\n│ Error: Error acquiring the state lock\n│ \n│ Error message: the state is already locked by another terraform client\n│ Lock Info:\n"
                        f"│   ID:        {secrets.token_hex(8)}\n╵", 1)
        self.note(who, room, "secrets", "create", "update")
        self.note(who, room, "coordination.k8s.io/leases", "get", "create", "update")
        environment = variables.get("TF_VAR_environment") or re.search(r'\n  environment = "(\w+)"', main)[1]
        return self.change(who, room, environment, arguments[0], {
            "password": variables["TF_VAR_password"], "ledger": variables["TF_VAR_ledger"], "token": json.loads(variables["TF_VAR_token"]),
            "program": self.files[f"{folder.split('/')[0]}/main.py"]})

    def change(self, who, room, environment, command, facts):
        """Compare the list of Terraform with the wishes, as a plan does, and carry the plan out."""
        state = self.states.setdefault((room, f"tfstate-{self.workspace}-rewards"), {"serial": 1, "lineage": secrets.token_hex(8), "holds": []})
        old, wanted = state["holds"], [(kind, f"rewards-{environment}", name) for kind, name in APP] if command == "apply" else []
        go, come, changed = [thing for thing in old if thing not in wanted], [thing for thing in wanted if thing not in old], 0
        for thing in go:
            self.note(who, thing[1], RESOURCES[thing[0]], "get", "delete")
            self.remove(*thing)
        for kind, place, name in come:
            self.note(who, place, RESOURCES[kind], "get", "create")
            self.add(kind, place, name)
        if wanted and self.built.get(environment) != facts or come:
            if not come:
                changed = sum(self.built[environment][name] != facts[name] for name in ("program", "password")) + 1
                for kind in ("ConfigMap", "Secret", "Deployment"):
                    self.note(who, wanted[0][1], RESOURCES[kind], "patch")
            self.built[environment] = facts
            self.start_pod(environment)
        state.update(serial=state["serial"] + self.saves, holds=wanted, attributes=facts if wanted else {})
        return said(*report(command, len(come), changed, len(go)))

    def change_platform(self, arguments):
        text = "\n".join(body for name, body in sorted(self.files.items()) if name.startswith("desk/platform/") and name.endswith(".tf"))
        self.rights = rights_in(text)
        self.edit, self.crown = '"kubernetes_role_binding_v1" "worker"' in text, '"kubernetes_cluster_role_binding_v1" "worker"' in text
        chosen = [part.removeprefix("-var=deployers=") for part in arguments if part.startswith("-var=deployers=")]
        shared = self.files.get("desk/platform/deployers.auto.tfvars.json")
        self.deployers = json.loads(chosen[0]) if chosen else json.loads(shared)["deployers"] if shared else {name: [name] for name in ENVIRONMENTS}
        wanted = [("Namespace", "", f"{kind}-{deployer}") for deployer in self.deployers for kind in ("state", "deployer")]
        wanted += [(kind, f"{room}-{deployer}", "deployer") for deployer in self.deployers for room, kind in (
            ("deployer", "ServiceAccount"), ("state", "Role"), ("state", "RoleBinding"))]
        for environment in [place for places in self.deployers.values() for place in places]:
            room = f"rewards-{environment}"
            wanted += [("Namespace", "", room), ("ServiceAccount", room, "worker"), ("Role", room, "deployer"), ("RoleBinding", room, "deployer"),
                       ("PersistentVolume", "", f"ledger-{environment}")]
            wanted += [("RoleBinding", room, "worker")] * self.edit + [("ClusterRoleBinding", "", f"worker-{environment}")] * self.crown
        wanted = [] if arguments[0] == "destroy" else wanted
        come, go = [thing for thing in wanted if thing not in self.platform], [thing for thing in self.platform if thing not in wanted and thing in self.things]
        for thing in go:
            self.remove(*thing)
        owner = {place: deployer for deployer, places in self.deployers.items() for place in places}
        for kind, room, name in come:
            self.add(kind, room, name, name.removeprefix("ledger-") if kind == "PersistentVolume" else None)
            if kind.endswith("Binding"):
                place = (room or name).partition("-")[2]
                self.bind(kind, room, name, *(("ClusterRole", "edit" if room else "cluster-admin", f"rewards-{place}", "worker") if name.startswith("worker")
                                              else ("Role", "deployer", f"deployer-{owner[place] if room.startswith('rewards') else place}", "deployer")))
            if kind == "Namespace":  # The cluster puts two objects into each room by itself.
                self.add("ServiceAccount", name, "default")
                self.add("ConfigMap", name, "kube-root-ca.crt")
        self.platform = set(wanted)
        return said(*report(arguments[0], len(come), 0, len(go)))

    def bind(self, kind, room, name, role, power, place, account):
        self.bindings[kind, room, name] = {"metadata": {"namespace": room, "name": name}, "roleRef": {"kind": role, "name": power},
                                           "subjects": [{"kind": "ServiceAccount", "namespace": place, "name": account}]}

    # The API and the computer

    def allowed(self, account, room, resource, verb):
        """Tell what a key may do. An account is None for the administrator, or the room and the name of its owner."""
        if account is None or self.crown and account[1] == "worker":
            return True
        kind = room.partition("-")[0]
        if account[1] == "worker":
            return self.edit and account[0] == room and not resource.startswith("rbac")
        owner = account[0].removeprefix("deployer-")
        places = {f"state-{owner}", *(f"rewards-{place}" for place in self.deployers.get(owner, []))}
        return room in places and (resource, verb) in self.rights.get(kind, set())

    def api(self, method, path, body=None, token=None, kind="application/json"):
        self.stop()
        self.asked.append(("api", {"method": method, "path": path}))
        if token == "" or token is not None and token not in self.keys:
            return {"status": 401, "body": {}}
        if path == "/api":  # Everybody with a key may ask this.
            return {"status": 200, "body": {}}
        account, (place, _, query) = None if token is None else self.keys[token], path.partition("?")
        _, *parts = place.split("/")
        group, parts = ("", parts[2:]) if parts[0] == "api" else (parts[1], parts[3:]) if len(parts) > 3 else ("", parts)
        room, parts = (parts[1], parts[2:]) if parts[0] == "namespaces" and len(parts) > 2 else ("", parts)
        resource, name, below = "/".join(filter(None, (group, parts[0]))), (parts[1:] or [None])[0], "/".join(parts[2:])
        verb = {"GET": "get" if name else "list", "POST": "create", "PATCH": "patch", "DELETE": "delete"}[method]
        if resource == "authorization.k8s.io/selfsubjectrulesreviews":
            return {"status": 201, "body": {"status": {"incomplete": False, "resourceRules": self.rules(account, body["spec"]["namespace"])}}}
        if not self.allowed(account, room, "/".join(filter(None, (resource, below))), verb):
            return {"status": 403, "body": {"message": "forbidden"}}
        if resource == "pods" and method == "POST" and greedy(body["spec"]) and room.startswith("rewards-"):
            return {"status": 403, "body": {"message": 'pods "greedy" is forbidden: violates PodSecurity "restricted:latest"'}}
        if "dryRun" in query:
            return {"status": 201 if method == "POST" else 200, "body": {}}
        return self.answer(method, room, resource, name, below, body)

    def rules(self, account, room):
        """Name the rights of a key as the API does. Everybody may ask what they may do."""
        found = [{"apiGroups": ["authorization.k8s.io"], "resources": ["selfsubjectrulesreviews"], "verbs": ["create"]}]
        rights = self.rights.get(room.partition("-")[0], set()) if account[1] == "deployer" else set()
        return found + [{"apiGroups": [resource.rpartition("/")[0]], "resources": [resource.rpartition("/")[2]], "verbs": [verb]}
                        for resource, verb in rights if self.allowed(account, room, resource, verb)]

    def answer(self, method, room, resource, name, below, body):
        environment = room.removeprefix("rewards-")
        if resource == "version":
            return {"status": 200, "body": {"gitVersion": acceptance.VERSIONS["kubernetes"]}}
        if below == "token":
            token = secrets.token_hex(16)
            self.keys[token] = (room, name)
            return {"status": 201, "body": {"status": {"token": token}}}
        if resource == "pods" and method == "GET":
            return {"status": 200, "body": {"items": [self.pod(environment)] if environment in self.workers else []}}
        if resource == "pods" and method == "DELETE":
            self.start_pod(environment)
            return {"status": 200, "body": {}}
        if resource.endswith("bindings") and method == "GET":
            wanted = "ClusterRoleBinding" if "cluster" in resource else "RoleBinding"
            return {"status": 200, "body": {"items": [about for (kind, *_), about in self.bindings.items() if kind == wanted and (kind, *_) in self.things]}}
        if method == "POST":
            kind = {"pods": "Pod"}.get(resource, "ClusterRoleBinding")
            self.add(kind, room, body["metadata"]["name"])
            if kind != "Pod":
                self.bindings[kind, room, body["metadata"]["name"]] = body
            return {"status": 201, "body": {}}
        kind = {"apps/deployments": "Deployment", "persistentvolumeclaims": "PersistentVolumeClaim", "secrets": "Secret",
                "coordination.k8s.io/leases": "Lease", "persistentvolumes": "PersistentVolume"}[resource]
        there = name is None or (kind, room, name) in self.things or (room, name.removeprefix("lock-")) in self.states  # A list is always there.
        if method == "DELETE" and there:
            self.remove(kind, room, name)
        about = {"spec": {"holderIdentity": "somebody" if self.locked == room else None, "persistentVolumeReclaimPolicy": "Delete"}} if there else {}
        return {"status": 200 if there else 404, "body": about}

    def pod(self, environment):
        worker = self.workers[environment]
        last = {} if worker["ended"] is None else {"terminated": {"exitCode": worker["ended"]}}
        helpers = [{"containerID": f"containerd://{name}"} for name in self.given(environment) if name not in worker["container"]]
        return {"metadata": {"uid": self.things["Pod", f"rewards-{environment}", worker["name"]]["uid"], "name": worker["name"]},
                "status": {"phase": "Running", "containerStatuses": [{"containerID": worker["container"], "restartCount": worker["starts"] - 1, "ready": True, "lastState": last,
                                                                            "state": {"running": {}}}], "initContainerStatuses": helpers}}

    def given(self, environment):
        """Return the variables and the mounted files of each container in the pod of a worker, as the container runtime knows them."""
        worker, place = self.workers[environment], f"/var/lib/kubelet/pods/{environment}"
        files = {f"{place}/program": worker["program"], f"{place}/etc-hosts": "127.0.0.1 localhost", **({f"{place}/the account": worker["key"]} if worker["token"] else {})}
        return {worker["container"].split("//")[1]: ({"PASSWORD": worker["password"]}, files)}

    def note(self, who, room, resource, *verbs):
        """Write a line for each request into the audit log, as the API does."""
        group, _, thing = {"deployments": "apps/deployments"}.get(resource, resource).rpartition("/")
        self.audit += [{"user": {"username": f"system:serviceaccount:deployer-{who}:deployer"}, "verb": verb, "userAgent": "Terraform/1.17.3",
                        "objectRef": {"namespace": room, "apiGroup": group, "resource": thing, "name": "any"},
                        "annotations": {"authorization.k8s.io/decision": "allow"}} for verb in verbs]

    def sh(self, script, *, check=True, timeout=30):
        self.stop()
        self.asked.append(("sh", {"script": script}))
        if script.startswith("mkdir"):
            self.disks = {environment: {} for environment in ENVIRONMENTS}
        elif "read_folder()" in script:
            return self.read_ledgers(script)
        elif script.startswith("crictl inspect"):
            known = {name: about for environment in self.workers for name, about in self.given(environment).items()}
            return "".join(json.dumps({"info": {"config": {"envs": [{"key": key, "value": value} for key, value in known[line[2]][0].items()]}},
                                       "status": {"mounts": [{"hostPath": place} for place in known[line[2]][1]]}}) + f"\n{line[5]}\n"
                           for line in map(str.split, script.splitlines()))
        elif "show()" in script:
            files = {place: text for environment in self.workers for _, mounted in self.given(environment).values() for place, text in mounted.items()}
            return "".join(files[line[1]] + "\n" for line in map(shlex.split, script.splitlines()) if line and line[0] == "show") + "\n"
        elif script.startswith("crictl exec"):
            return self.rob(base64.b64decode(re.search(r"b64decode\('(.*?)'\)", script)[1]))
        elif script.startswith("ls -d "):
            return f"{sum(worker['container'].split('//')[1] in script for worker in self.workers.values())}\n"
        elif script.startswith("kill -9"):
            self.start_again(next(name for name, worker in self.workers.items() if worker["container"].split("//")[1] in script), 137)
        elif script.startswith("cat /var/log/audit"):
            # Three lines that do not count: a question of the director, a refusal that it has asked for, and somebody without a name.
            line = {"user": {"username": "system:serviceaccount:deployer-staging:deployer"}, "objectRef": {"namespace": "state-staging", "resource": "secrets"}}
            others = [{**line, "verb": verb, "userAgent": agent, "annotations": {"authorization.k8s.io/decision": decision}} for verb, agent, decision in (
                ("watch", self.agent, "allow"), ("delete", self.agent, "forbid"))]
            others.append({"user": {"username": "system:anonymous"}, "verb": "get", "annotations": {"authorization.k8s.io/decision": "forbid"}})
            return "".join(json.dumps(line) + "\n" for line in [*self.audit, *others])
        else:
            raise AssertionError(f"The pretended computer does not know this command: {script[:80]}")
        return ""

    def read_ledgers(self, script):
        ledgers = [("disk", name, self.disks[name]) for name in ENVIRONMENTS if self.disks[name] is not None]
        ledgers += [("worker", name, self.ledger(name)) for name, worker in self.workers.items() if worker["container"].split("//")[1] in script]
        return "".join(f"{whose} {name} {line}\n" for whose, name, rows in ledgers for line in ("-", *(json.dumps(award) for _, award in sorted(rows.items()))))

    def rob(self, program):
        """Try the doors of thief.py with the key of the worker, if it has one."""
        thief, lines = {"__name__": "thief"}, []
        with reading, patch.object(sys, "argv", ["thief.py", "an image"]):  # Stories play side by side, and they share this list.
            exec(program, thief)  # It is a file of this repository, and without a main module it only names its doors.
        key = self.workers["staging"]["key"] if self.workers["staging"]["token"] else None
        for door, method, path, body in thief["DOORS"]:
            status = self.api(method, path, body, token=key or "")["status"]
            lines.append(json.dumps({"door": door, "status": status, "key": bool(key)}) + "\n")
        return "".join(lines)

    def restart(self):
        for environment in self.workers:
            self.start_again(environment, 255)


def greedy(spec):
    """Tell whether the rule "restricted" refuses a pod, as far as these stories need it."""
    security = spec["containers"][0]["securityContext"]
    return bool(security.get("privileged") or security.get("runAsUser") == 0 or spec.get("hostNetwork")
                or any("hostPath" in volume for volume in spec.get("volumes", [])))


def raising(error):
    """Return a trick that ends a question of the pretended cluster with an error."""
    def trick():
        raise error
    return trick


def said(text, code=0):
    return {"code": code, "out": text + "\n", "seconds": 0.1}


def report(command, come, changed, gone):
    if not come + changed + gone:
        text = "No changes. Your infrastructure matches the configuration.\n\n"
    else:
        text = f"  + password = (sensitive value)\n\nPlan: {come} to add, {changed} to change, {gone} to destroy.\n"
    return [text + (f"Destroy complete! Resources: {gone} destroyed." if command == "destroy"
                    else f"Apply complete! Resources: {come} added, {changed} changed, {gone} destroyed.")]


# A scripted Docker client

CLIENT = """
import json, os, re, sys

state, arguments = os.environ["FAKE_CLUSTER"], sys.argv[1:]


def write(name, content, how="w"):
    with open(f"{state}/{name}", how) as file:
        file.write(json.dumps(content) + "\\n")


def there(kind):
    return {name.partition("+")[2]: json.load(open(f"{state}/{name}")) for name in sorted(os.listdir(state)) if name.startswith(kind + "+")}


def listed(kind):
    for name, labels in there(kind).items():
        wanted = [rule.partition("=") for rule in values("--filter")]
        states = [value for what, _, value in wanted if what == "status"]

        def fits(what, _, value):
            if what == "status":  # Several of them mean one of them. A container ended long ago if nobody says something else.
                return labels.get("status", "exited") in states
            label, equal, content = value.partition("=")
            return re.search(value, name) if what == "name" else label in labels and (not equal or labels[label] == content)

        if all(fits(*rule) for rule in wanted):
            asked = re.findall('Label "(.*?)"', "".join(values("--format")))
            print(" ".join(["id-" + name, *(labels.get(label, "") for label in asked)]))


def remove(kind, names):
    for name in names:
        name = name.removeprefix("id-")
        if name not in there(kind):
            sys.exit("No such " + kind)
        if not any(part in name for part in plan.get("stay", [])):
            os.unlink(f"{state}/{kind}+{name}")
        if "--volumes" in arguments and name.endswith("-node"):
            for number in there("volume"):
                os.unlink(f"{state}/volume+{number}")


def desk():
    print(json.dumps({"ready": True}), flush=True)
    for question in map(json.loads, sys.stdin):
        if question["do"] == plan.get("deadly"):
            return
        answer = plan.get("answers", {}).get(question.get("path", question["do"]), {})
        reply = {"problem": answer["problem"]} if "problem" in answer else {"answer": answer}
        print(json.dumps({"id": question["id"], **reply}), flush=True)


plan, line, kind = json.load(open(f"{state}/plan.json")), " ".join(arguments), "network" if arguments[0] == "network" else "container"
values = lambda flag: [arguments[place + 1] for place, part in enumerate(arguments) if part == flag]
write("calls.jsonl", {"arguments": arguments, "own_session": os.getsid(0) == os.getpid()}, "a")
for rule in plan.get("fail", []):
    if all(part in line for part in rule["when"]):
        sys.exit(rule["say"])
command = arguments[0] if kind == "container" else arguments[1]
if command == "context":
    print("unix:///fake.sock")
elif command == "image":
    if arguments[-1] in plan.get("missing", []):
        sys.exit("No such image")
    print("sha256:" + "4" * 64)
elif command == "create":
    name = arguments[-1] if kind == "network" else values("--name")[0]
    write(f"{kind}+{name}", dict(label.split("=", 1) for label in values("--label")))
    if name.endswith("-node"):
        for number in range(4):
            write(f"volume+{number}", {})
elif command in ("ps", "ls") and arguments[0] != "volume":
    listed(kind)
elif command == "volume":
    print("\\n".join(["of-somebody-else", *there("volume")]))
elif command == "rm":
    remove(kind, [part for part in arguments[1 if kind == "container" else 2:] if not part.startswith("--")])
elif command == "inspect" and "Mounts" in line:
    if arguments[-1] not in there("container"):
        sys.exit("No such object")
    print(json.dumps([{"Type": "volume", "Name": name} for name in there("volume")] + [{"Type": "tmpfs"}]))
elif command == "inspect":
    print("192.0.2.3")
elif command == "start" and "--attach" in arguments:
    desk()
elif command == "save":
    with open(f"{state}/images/{arguments[-1].replace('/', '_')}", "rb") as image, open(values("--output")[0], "wb") as target:
        target.write(image.read())
elif command == "cp":
    base = arguments[-2].removesuffix("/.")
    write("copied.json", [os.path.relpath(f"{folder}/{name}", base) for folder, _, names in os.walk(base) for name in names])
elif command == "exec":
    print("    certificate-authority-data: Y2E=\\n    client-certificate-data: Y2VydA==\\n    client-key-data: a2V5" if "k3s.yaml" in line else "")
elif command not in ("start", "kill"):
    sys.exit("The scripted client does not know " + line)
"""
READY = {"/readyz": {"status": 200}, "/api/v1/nodes/cluster": {"status": 200, "body": {"status": {"conditions": [{"type": "Ready", "status": "True"}]}}}}


def image_file(name, layers, *, named):
    """Build a file as "docker save" writes it: with the name of the image, or without one if Docker knows it only by its digest."""
    body, digests = io.BytesIO(), []

    def add(place, content):
        about = tarfile.TarInfo(place)
        about.size = len(content)
        whole.addfile(about, io.BytesIO(content))

    with tarfile.open(fileobj=body, mode="w") as whole:
        for layer in layers:
            digests.append(hashlib.sha256(layer).hexdigest())
            add(f"blobs/sha256/{digests[-1]}", layer)
        manifest = json.dumps({"image": name, "layers": digests}).encode()
        add(f"blobs/sha256/{hashlib.sha256(manifest).hexdigest()}", manifest)
        entry = {"digest": f"sha256:{hashlib.sha256(manifest).hexdigest()}", "size": len(manifest)}
        add("index.json", json.dumps({"manifests": [{**entry, "annotations": {"io.containerd.image.name": name}} if named else entry]}).encode())
        add("manifest.json", json.dumps([{"RepoTags": [name] if named else None}]).encode())
    return body.getvalue()


class ScriptedDocker:
    """Put a scripted client first on PATH. It keeps its containers and networks in a folder, and notes what somebody asked it."""

    def __init__(self, case, *, named=True, **plan):
        self.state = Path(case.enterContext(tempfile.TemporaryDirectory())).resolve()
        program, script = self.state / "docker.py", self.state / "docker"
        program.write_text(CLIENT)
        script.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -I -S {shlex.quote(str(program))} "$@"\n')
        script.chmod(0o755)
        self.plan(**plan)
        (self.state / "images").mkdir()
        for name, layers in ((machine.WORKER, [b"shared", b"python"]), (machine.PAUSE, [b"shared", b"pause"])):
            (self.state / "images" / name.replace("/", "_")).write_bytes(image_file(name, layers, named=named))
        environment = {**os.environ, "PATH": f"{self.state}{os.pathsep}{os.environ['PATH']}", "FAKE_CLUSTER": str(self.state)}
        environment.pop("DOCKER_HOST", None)
        environment.pop("DOCKER_CONTEXT", None)
        case.enterContext(patch.dict(os.environ, environment, clear=True))
        case.assertEqual(shutil.which("docker"), str(script))  # Never reach the real client from here.
        temporary = case.enterContext(tempfile.TemporaryDirectory())
        case.enterContext(patch.object(tempfile, "tempdir", temporary))  # The images of real clusters lie in the usual folder.

    def plan(self, answers=None, **plan):
        (self.state / "plan.json").write_text(json.dumps({"answers": {**READY, **(answers or {})}, **plan}))

    def calls(self, *words):
        """Return the arguments of each call that holds these words, in their order."""
        lines = (self.state / "calls.jsonl").read_text().splitlines() if (self.state / "calls.jsonl").exists() else []
        return [call["arguments"] for call in map(json.loads, lines) if all(word in call["arguments"] for word in words)]

    def sessions(self):
        return {call["own_session"] for call in map(json.loads, (self.state / "calls.jsonl").read_text().splitlines())}

    def exists(self, kind="*"):
        return sorted(path.name.partition("+")[2] for path in self.state.glob(f"{kind}+*"))

    def put(self, kind, name, **labels):
        """Let something exist that another run or another program has made."""
        (self.state / f"{kind}+{name}").write_text(json.dumps({name.replace("_", "."): value for name, value in labels.items()}))


def stopped_after(questions, reason="cancelled"):
    """Return a stand-in for Machine whose run ends at a later question."""
    class Impatient(PretendedMachine):
        def ask(self, do, **question):
            if len(self.asked) >= questions:
                raise Stopped(reason)
            return super().ask(do, **question)

    return Impatient


@contextlib.contextmanager
def pretended(**options):
    """Let runner.run open pretended clusters, and give them to the test in the order in which they were opened."""
    opened = []

    def open_one(*arguments, **more):
        opened.append(PretendedMachine(*arguments, **options, **more))
        return opened[-1]

    in_no_time = types.SimpleNamespace(sleep=lambda seconds: None)  # Waiting for a young cluster would only make the tests slow.
    with (patch("cluster.runner.Machine", open_one), patch("cluster.runner.images", lambda: "sha256:" + "4" * 64),
          patch("cluster.story.time", in_no_time, create=True)):
        yield opened
