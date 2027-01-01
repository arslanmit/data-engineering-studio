"""Direct one story in a disposable cluster, and write down what its API, its disk and its audit log show.

The project brings the files of Terraform and the program of the worker. This module gives the commands, lets things go
wrong and looks. It believes no report: each sentence of Terraform stands beside what the cluster shows after it.
Nothing that it writes down depends on chance or on the clock. A number stands for each name that the cluster makes up.
"""

import base64
import contextlib
import json
import re
import secrets
import shlex
import time

from cluster.machine import WORKER_NAME, Broken

ENVIRONMENTS = ("production", "staging")
KINDS = {"kubernetes_config_map_v1": "ConfigMap", "kubernetes_secret_v1": "Secret", "kubernetes_deployment_v1": "Deployment",
         "kubernetes_persistent_volume_claim_v1": "PersistentVolumeClaim"}
OWN = {("ConfigMap", "kube-root-ca.crt"), ("ServiceAccount", "default")}  # The cluster puts them into each room by itself.
PLAN = re.compile(r"^Plan: (\d+) to add, (\d+) to change, (\d+) to destroy\.", re.MULTILINE)
DONE = re.compile(r"^(?:Apply complete! Resources: (\d+) added, (\d+) changed, |Destroy complete! Resources: )(\d+) destroyed\.", re.MULTILINE)
FIRST = 2  # The source hands out so many deliveries before something happens.
TOKEN = re.compile(r"eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+")  # Every token of an account looks like this.
PRIVATE = re.compile(r"PRIVATE KEY-----(?:\s|\\+[nr])*[A-Za-z0-9+/]{40}")  # JSON writes the end of a line as \\n.
PACKED = re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}")  # Something in base64, as the certificate and the private key in a key file.
URL_SAFE = str.maketrans("-_", "+/")
WRAPPED = re.compile(r"(?<=[A-Za-z0-9+/_-]{60})\s*\n\s*(?=[A-Za-z0-9+/_=-])")  # Many programs break base64 into lines.
LEASE = "/apis/coordination.k8s.io/v1/namespaces/state-{}/leases/lock-tfstate-default-rewards"
TASKS = "/run/k3s/containerd/io.containerd.runtime.v2.task/k8s.io"  # Here the container runtime notes the process of each container.
# Print each award of a folder behind the name of its owner. A folder that is not there prints nothing, an empty one a dash.
READ = """
read_folder() {
  [ -d "$3" ] || return 0
  echo "$1 $2 -"
  for file in "$3"/*.json; do [ -f "$file" ] && echo "$1 $2 $(tr -d '\\n' < "$file")"; done
  return 0
}
read_folder disk production /tmp/ledger/production
read_folder disk staging /tmp/ledger/staging
"""
# Print each file of a folder. Instead of one that nobody can read, and after a folder that nobody can search, comes the second word.
SHOW = """
show() { find -H "$1" -type f \\( -exec cat {} \\; -exec echo \\; -o -exec echo "$2" \\; \\) || echo "$2"; }
"""
RIGHTS_OF = "/apis/authorization.k8s.io/v1/selfsubjectrulesreviews"


def encoded(body):
    return base64.b64encode(body if isinstance(body, bytes) else body.encode()).decode()


def container_of(worker):
    """Return the ID of a container. It goes into a command, so it must be nothing else."""
    name = worker["container"].split("//")[-1]
    if not re.fullmatch("[0-9a-f]{64}", name):
        raise Broken("The cluster names a container in an unknown way.")
    return name


class Story:
    def __init__(self, machine, files, lock, request, patience, tell=lambda step: None, spoken=None):
        self.machine, self.files, self.request, self.patience, self.tell = machine, files, request, patience, tell
        self.spoken = [] if spoken is None else spoken  # Everything that Terraform has said, for a person who looks for an error.
        self.choices = json.loads(files["choices.json"])
        self.deliveries = [json.loads(line) for line in files["input/deliveries.jsonl"].splitlines() if line.strip()]
        self.lock = lock
        self.rows = {name: [] for name in ("steps", "seen", "states", "platform", "doors", "rights")}
        self.shown, self.containers = None, {}  # The last picture of the platform, and what the container runtime says about each container.
        self.numbers, self.passwords, self.tokens, self.open = {}, {}, {}, dict.fromkeys(ENVIRONMENTS, FIRST)
        self.given = {environment: [] for environment in ENVIRONMENTS}  # Each password that an environment has had. An old one still opens a door.
        self.secret = []  # What must never leave the cluster, also not in the words of Terraform.

    # The desk of the operator

    def desk(self, extra=None):
        """Lay the project out as Terraform needs it, with the files of the chosen designs."""
        files = {name: body for name, body in self.files.items() if not name.startswith("designs/")}
        for decision in ("state", "rights"):
            for place, design in self.choices[decision][self.request[decision]].items():
                files[place] = self.files[design]
        files.update(extra or {})
        roots = {name.rpartition("/")[0] for name in files if name.endswith("main.tf") and not name.startswith("rewards/")}
        return {**{name: encoded(body) for name, body in files.items()}, **{f"{root}/.terraform.lock.hcl": encoded(self.lock) for root in roots}}

    def key(self, who, user):
        """Give somebody a key file. Terraform reads its address and its token from there, for the state and for the objects."""
        address = {"server": "https://cluster:6443", "certificate-authority-data": encoded(self.machine.admin["ca"])}
        body = {"apiVersion": "v1", "kind": "Config", "current-context": who, "clusters": [{"name": "cluster", "cluster": address}],
                "users": [{"name": who, "user": user}], "contexts": [{"name": who, "context": {"cluster": "cluster", "user": who}}]}
        self.machine.ask("write", folder=f"keys/{who}", files={"config": encoded(json.dumps(body))})

    def token(self, room, account):
        """Ask for a key that ends by itself after an hour."""
        found = self.machine.api("POST", f"/api/v1/namespaces/{room}/serviceaccounts/{account}/token", {"spec": {"expirationSeconds": 3600}})
        if found["status"] != 201:
            raise Broken(f"Nobody could make a key for {account} in {room}: {found['status']}")
        self.secret.append(token := found["body"]["status"]["token"])
        return token

    def new_passwords(self):
        """Give each environment a password that nobody has seen before."""
        self.passwords = {environment: secrets.token_hex(12) for environment in ENVIRONMENTS}
        for environment, password in self.passwords.items():
            self.given[environment].append(password)
            self.secret.append(password)

    def values(self, environment):
        """What the operator tells Terraform about an environment. The password never stands in a file of the project."""
        chosen = {"source_url": f"http://{self.machine.desk_address}:8080", "password": self.passwords[environment], "image": WORKER_NAME,
                  "ledger": self.request["ledger"] if environment == "staging" else "volume", "token": json.dumps(self.request["rights"] != "none")}
        if self.shared:
            chosen["environment"] = environment
        return {f"TF_VAR_{name}": value for name, value in chosen.items()}

    @property
    def shared(self):
        return self.request["state"] != "own_state"

    def terraform(self, who, folder, *arguments, values=None, desk="desk", **options):
        answer = self.machine.ask("terraform", folder=f"{desk}/{folder}", arguments=[*arguments, "-no-color"], timeout=self.patience,
                                  variables={"KUBE_CONFIG_PATH": f"/work/keys/{who}/config", **(values or {})}, seconds=self.patience + 20, **options)
        self.spoken.append(f"$ cd {folder} && terraform {' '.join(arguments)}\n{answer.get('out', '')}\n")
        return answer

    def must(self, answer, what):
        if answer["code"]:
            raise Broken(f"{what} failed. {brief(answer['out'])}")
        return answer

    # Looking

    def number(self, kind, room, name, uid):
        """Name each copy of an object by the order in which it was seen, because its real number is made up by the cluster."""
        copies = self.numbers.setdefault((kind, room, name), [])
        if uid not in copies:
            copies.append(uid)
        return copies.index(uid) + 1

    def pods(self, environment):
        found = self.machine.api("GET", f"/api/v1/namespaces/rewards-{environment}/pods?labelSelector=app%3Drewards")
        return found["body"].get("items", []) if found["status"] == 200 else []

    def worker(self, environment):
        """Describe the worker that runs now, if there is one."""
        for pod in self.pods(environment):
            state = (pod["status"].get("containerStatuses") or [{}])[0]
            if "deletionTimestamp" not in pod["metadata"] and state.get("containerID"):
                ended = state.get("lastState", {}).get("terminated", {})
                every_one = [one for kind in ("containerStatuses", "initContainerStatuses", "ephemeralContainerStatuses") for one in pod["status"].get(kind) or []]
                return {"uid": pod["metadata"]["uid"], "name": pod["metadata"]["name"], "container": state["containerID"],
                        "starts": state["restartCount"] + 1, "ended": ended.get("exitCode"), "ready": state["ready"],
                        "pod": pod, "containers": [one["containerID"] for one in every_one if one.get("containerID")]}
        return None

    def handed_over(self, worker):
        """Collect everything that the pod of a worker gets: what the cluster says about it, what the container runtime has got for each of its
        containers, and every file that is mounted. Whoever hands something over, in whichever way, has to come through here.

        A helper beside the worker or before it counts as well. Return None if a part cannot be read, because then nobody may say what is in it.
        """
        mark, names = secrets.token_hex(16), [container_of({"container": name}) for name in worker["containers"]]
        if new := [name for name in names if name not in self.containers]:
            parts = self.machine.sh("".join(f"crictl inspect {name} && echo {mark}\n" for name in new), check=False).split(f"{mark}\n")[:-1]
            if len(parts) != len(new):
                return None
            self.containers |= {name: json.loads(part) for name, part in zip(new, parts)}
        folders = {mount["hostPath"] for name in names for mount in self.containers[name]["status"]["mounts"]}
        files = self.machine.sh(SHOW + "".join(f"show {shlex.quote(folder)} {mark}\n" for folder in sorted(folders)) + "echo\n", check=False)
        if mark in files or not files:
            return None
        return "\n".join([*words_in(worker["pod"]), *(word for name in names for word in words_in(self.containers[name])), files])

    def holds_a_key(self, text):
        """Tell whether a key to the API is in what a worker gets, also behind base64. The API says whether a token is one of its own.

        A private key always counts. The administrator has one beside a certificate, and no worker here needs any.
        """
        texts = unpacked(text)
        if any(map(PRIVATE.search, texts)):
            return True
        for token in sorted({token for text in texts for token in TOKEN.findall(text)}):
            status = self.machine.api("GET", "/api", token=token)["status"]
            if status not in (200, 401, 403):
                raise Broken(f"The API did not say whether it knows a key. It answered with status {status}.")
            if status != 401:
                return True
        return False

    def source(self, environment):
        """Return how many deliveries the source still has for an environment, and how often its worker has asked."""
        return self.machine.ask("log_of", name=environment)

    def workers_are_calm(self):
        """Tell whether each worker that should run does so, and has taken all that the source gives it."""
        for environment in ENVIRONMENTS:
            deployed = self.machine.api("GET", f"/apis/apps/v1/namespaces/rewards-{environment}/deployments/worker")["status"] == 200
            pods, worker = self.pods(environment), self.worker(environment)
            if any("deletionTimestamp" in pod["metadata"] for pod in pods) or deployed != bool(worker and worker["ready"]):
                return False
            if worker and self.source(environment)["left"] != max(0, len(self.deliveries) - self.open[environment]):
                return False
        return True

    def calm(self):
        """List all objects once nothing is on its way out any more. A look in between would find another picture each time."""
        found = self.machine.ask("everything")
        if any(thing["leaving"] for thing in found):
            return None
        claims = {thing["room"] for thing in found if thing["kind"] == "PersistentVolumeClaim"}
        for thing in found:  # A disk goes a moment after its claim.
            room = f"rewards-{thing['environment']}"
            if thing["kind"] == "PersistentVolume" and room not in claims and ("PersistentVolumeClaim", room, "ledger") in self.numbers:
                disk = self.machine.api("GET", f"/api/v1/persistentvolumes/{thing['name']}")
                if disk["status"] == 404 or disk["body"]["spec"]["persistentVolumeReclaimPolicy"] == "Delete":
                    return None
        return found

    def look(self):
        """Write down what the cluster shows of both environments and of each state, as soon as it is calm."""
        self.machine.until(self.workers_are_calm, self.patience, "The workers did not come to rest.")
        # A container is ready before its program has done anything. When it asks the source again, whatever it does at its start is done.
        asked = {environment: self.source(environment)["asked"] for environment in ENVIRONMENTS if self.worker(environment)}
        self.machine.until(lambda: all(self.source(environment)["asked"] > number for environment, number in asked.items()), self.patience,
                           "A worker does not ask for its deliveries any more.")
        found = self.machine.until(self.calm, self.patience, "The cluster did not come to rest.")
        workers, states = {environment: self.worker(environment) for environment in ENVIRONMENTS}, self.machine.ask("states")
        ledgers = self.ledgers(workers)
        given = {environment: self.machine.until(lambda worker=worker: self.handed_over(worker), 10, f"Nobody could read what the worker of {environment} gets.")
                 for environment, worker in workers.items() if worker}
        self.look_at_the_platform(found)
        for environment, worker in workers.items():
            room, (awards, disk) = f"rewards-{environment}", ledgers[environment]
            pods = [pod for pod in self.pods(environment) if pod["status"].get("phase") in ("Pending", "Running")]
            objects = [[thing["kind"], thing["name"], self.number(thing["kind"], room, thing["name"], thing["uid"])] for thing in found
                       if (thing["room"] == room or thing["kind"] == "PersistentVolume" and thing["environment"] == environment)
                       and not thing["owned"] and (thing["kind"], thing["name"]) not in OWN and thing["kind"] != "Event"]
            self.rows["seen"].append({
                "step": len(self.rows["steps"]), "environment": environment, "objects": sorted(objects), "awards": awards, "disk": disk,
                "worker": worker and {"pod": self.number("Pod", room, "worker", worker["uid"]), "starts": worker["starts"], "ended": worker["ended"],
                                      "key": self.holds_a_key(given[environment])},
                "pods": len(pods), "left": self.source(environment)["left"]})
        for state in states:
            self.rows["states"].append({
                "step": len(self.rows["steps"]), "room": state["room"], "name": state["name"], "line": self.number("State", state["room"], state["name"], state["lineage"]),
                # Terraform saves a state in between if its work takes long. So this counts the versions that a look has found, and not its own number.
                "version": self.number("Version", state["room"], state["name"], (state["lineage"], state["serial"])), "holds": [
                    [KINDS.get(kind, kind), *place.split("/")] for place, kind in (held.split(" ") for held in state["holds"])],
                "passwords": sorted(name for name, given in self.given.items() if any(password in state["text"] for password in given))})

    def ledgers(self, workers):
        """Read the awards as each worker sees them, and the folder of each disk without the worker."""
        text = self.machine.sh(READ + "".join(
            f"read_folder worker {environment} /proc/$(cat {TASKS}/{container_of(worker)}/init.pid)/root/tmp/ledger\n" if worker else ""
            for environment, worker in workers.items()))
        found = {}
        for line in text.splitlines():
            whose, environment, content = line.split(" ", 2)
            rows = found.setdefault((whose, environment), [])
            if content.startswith("{"):
                rows.append(json.loads(content))
        return {environment: (found.get(("worker", environment), []), found.get(("disk", environment))) for environment in workers}

    def bindings(self):
        """Describe each binding of the cluster by its role and the accounts that it serves. One that changes is another one."""
        found = set()
        for kind in ("rolebindings", "clusterrolebindings"):
            for binding in self.machine.api("GET", f"/apis/rbac.authorization.k8s.io/v1/{kind}")["body"]["items"] or []:
                about, role = binding["metadata"], binding["roleRef"]
                whom = ", ".join(sorted("/".join(filter(None, (f"{one['kind']} {one.get('namespace', '')}".strip(), one["name"]))) for one in binding.get("subjects") or []))
                found.add(f"{about.get('namespace') or 'everywhere'}/{about['name']}: {role['kind']} {role['name']} for {whom}")
        return found

    def look_at_the_platform(self, found):
        """Write down what is new in the cluster and belongs to no environment, and to whom each new binding gives its role."""
        rooms = {}
        for thing in found:
            name = f"{thing['kind']} {thing['room']}/{thing['name']}"
            theirs = thing["room"].startswith("rewards-") or thing["kind"] == "PersistentVolume" and thing["environment"] in ENVIRONMENTS
            if not theirs and name not in self.before and name in named([thing]) and (thing["kind"], thing["name"]) not in OWN:
                rooms.setdefault(thing["room"], []).append(f"{thing['kind']} {thing['name']}")
        picture = {"objects": {room: sorted(names) for room, names in sorted(rooms.items())}, "bindings": sorted(self.bindings() - self.bound)}
        # Most steps change nothing here, so a row says so instead of repeating the whole picture.
        self.rows["platform"].append({"step": len(self.rows["steps"]), "changed": picture != self.shown, **(picture if picture != self.shown else {"objects": None, "bindings": None})})
        self.shown = picture

    def covered(self, text):
        """Take every password and every key out of a text, also if it stands there in base64. A changed project may print one, or make a name of it."""
        for word in self.secret:
            text = text.replace(word, "(secret)")
        hides = lambda run: any(PRIVATE.search(text) or TOKEN.search(text) or any(word in text for word in self.secret) for text in unpacked(run))
        return PACKED.sub(lambda run: "(secret)" if hides(run[0]) else run[0], TOKEN.sub("(secret)", text))

    # Acting

    def step(self, event, who, environment, answer=None, folder=None, workspace=None, look=True):
        said = self.covered(answer["out"]) if answer else ""
        planned, done = PLAN.search(said), DONE.search(said)
        nothing = [0, 0, 0] if "No changes." in said else None
        self.rows["steps"].append({
            "step": len(self.rows["steps"]) + 1, "event": event, "who": who, "environment": environment, "folder": folder, "workspace": workspace,
            "planned": [int(part) for part in planned.groups()] if planned else nothing, "done": [int(part or 0) for part in done.groups()] if done else None,
            "status": answer["code"] if answer else None, "said": brief(said) if answer else None})
        if look:
            self.look()
        self.tell(self.rows["steps"][-1])

    def prepare(self):
        """The administrator gives each environment its rooms, its keys and its disk."""
        self.before, self.bound = self.grown_up(), self.bindings()
        self.everybody = self.rules(self.token("default", "default"), "default")  # Asked before the platform could give rights to everybody.
        self.machine.sh("mkdir -p /tmp/ledger/production /tmp/ledger/staging && chmod 777 /tmp/ledger/*")
        self.machine.ask("write", folder="desk", files=self.desk())
        private = self.machine.admin["key"]
        self.secret += [encoded(private), *(line for line in private.splitlines() if len(line) > 20 and not line.startswith("-----"))]
        self.key("administrator", {"client-certificate-data": encoded(self.machine.admin["cert"]), "client-key-data": encoded(private)})
        self.must(self.terraform("administrator", "platform", "init"), "terraform init")
        answer = self.must(self.terraform("administrator", "platform", "apply", "-auto-approve"), "The platform")
        for deployer in ["shared"] if self.shared else ENVIRONMENTS:
            self.tokens[deployer] = self.token(f"deployer-{deployer}", "deployer")
            self.key(deployer, {"token": self.tokens[deployer]})
        self.new_passwords()
        for environment in ENVIRONMENTS:
            self.machine.ask("open_source", name=environment, password=self.passwords[environment], deliveries=self.deliveries, pause_after=FIRST)
        self.step("platform", "administrator", None, answer, "platform")

    def grown_up(self):
        """Wait until a new cluster has made everything that it makes for itself, and list it."""
        seen = [set(), 0]

        def quiet():
            found = named(self.machine.ask("everything"))
            rooms = [name.split("/")[1] for name in found if name.startswith("Namespace ")]
            ready = all({f"ConfigMap {room}/kube-root-ca.crt", f"ServiceAccount {room}/default"} <= found for room in rooms)
            seen[:] = [found, seen[1] + 1 if ready and found == seen[0] else 0]
            if seen[1] < 5:
                time.sleep(1)
            return seen[1] >= 5 and found

        return self.machine.until(quiet, self.patience, "The new cluster did not come to rest.")

    def build(self, environment, *, slip=False):
        """Build an environment as its deployer. After a slip, the hands are still in the place of production."""
        who, folder, workspace = "shared" if self.shared else environment, "environments/shared" if self.shared else f"environments/{environment}", None
        first = folder not in {step["folder"] for step in self.rows["steps"]}
        if slip and not self.shared:
            folder, first = "environments/production", False
        if first:
            self.must(self.terraform(who, folder, "init"), "terraform init")
        if self.request["state"] == "workspaces":
            workspace = "production" if slip else environment
            if not slip:
                self.must(self.terraform(who, folder, "workspace", "select", "-or-create=true", environment), "terraform workspace")
        answer = self.terraform(who, folder, "apply", "-auto-approve", values=self.values(environment))
        self.step("build", who, environment, answer, folder, workspace)

    def go_on(self):
        for environment in ENVIRONMENTS:
            self.open[environment] = len(self.deliveries)
            self.machine.ask("go_on", name=environment, until=len(self.deliveries))
        self.step("go_on", "source", None)

    def play(self):
        self.prepare()
        self.build("production")
        if self.request["incident"] != "state":
            self.build("staging")
        getattr(self, self.request["incident"])()
        return self.rows

    # What happens

    def state(self):
        self.build("staging", slip=self.request["slip"])
        self.go_on()

    def theft(self):
        self.steal()
        self.go_on()

    def steal(self):
        worker, code = self.worker("staging"), encoded(self.files["thief.py"])
        # The last door removes the worker in which the thief sits, and Kubernetes ends the thief with it. So its exit status says nothing.
        said = self.machine.sh(f"crictl exec {container_of(worker)} python -I -B -c \"import base64; exec(base64.b64decode('{code}'))\" {WORKER_NAME} 2>/dev/null; true",
                               timeout=self.patience)
        for line in said.splitlines():
            if line.startswith("{"):
                self.rows["doors"].append({"who": "thief", **json.loads(line)})
        self.step("theft", "thief", "staging")

    def restart(self):
        self.stop_worker(self.request["restart"])
        self.go_on()

    def stop_worker(self, how):
        """Let the process of the worker die, remove its pod, or cut the power of the whole computer."""
        before = {environment: self.worker(environment) for environment in ENVIRONMENTS}
        mine = before["staging"]
        if how == "process":
            self.machine.sh(f"kill -9 $(cat {TASKS}/{container_of(mine)}/init.pid)")
        elif how == "pod":
            self.machine.api("DELETE", f"/api/v1/namespaces/rewards-staging/pods/{mine['name']}", {"gracePeriodSeconds": 0})
        else:
            self.machine.restart()
        changed = ENVIRONMENTS if how == "computer" else ("staging",)
        self.machine.until(lambda: all((now := self.worker(name)) and now["ready"] and now["container"] != before[name]["container"] for name in changed),
                           self.patience, "The worker did not come back.")
        # The cluster forgets a deleted pod at once, but its program may still run and ask the source for a moment.
        old = " ".join(f"{TASKS}/{container_of(before[name])}" for name in changed)
        self.machine.until(lambda: self.machine.sh(f"ls -d {old} 2>/dev/null | wc -l", check=False).strip() == "0", self.patience, "The old worker did not end.")
        self.step(f"stop_{how}", "nobody", None if how == "computer" else "staging")

    def teardown(self):
        way = self.request["teardown"]
        if way == "by_hand":
            self.machine.api("DELETE", "/apis/apps/v1/namespaces/rewards-staging/deployments/worker", token=self.tokens["staging"])
            self.step("by_hand", "staging", "staging")
        elif way == "empty_state":
            # Somebody has a new computer. The project is there, but the setting of the state is not.
            self.machine.ask("write", folder="laptop", files=self.desk({"environments/staging/state_override.tf": self.files["designs/local_state.tf"]}))
            self.must(self.terraform("staging", "environments/staging", "init", desk="laptop"), "terraform init")
            self.destroy("staging", desk="laptop")
        else:
            self.destroy("staging")
        self.go_on()

    def destroy(self, environment, desk="desk"):
        folder = f"environments/{environment}"
        answer = self.terraform(environment, folder, "destroy", "-auto-approve", values=self.values(environment), desk=desk)
        self.step("destroy", environment, environment, answer, folder)


    # A whole day with the safe design

    def day(self):
        """Let everything happen to staging in one cluster, and measure what production, the rights and the locks do."""
        self.change()
        self.steal()
        for how in ("process", "pod", "computer"):
            self.stop_worker(how)
        self.go_on()
        self.try_doors()
        granted = self.granted()
        self.destroy("staging")
        only = json.dumps({"production": ["production"]})
        answer = self.terraform("administrator", "platform", "apply", "-auto-approve", f"-var=deployers={only}")
        self.step("close_rooms", "administrator", "staging", answer, "platform")
        self.destroy("production")
        answer = self.terraform("administrator", "platform", "destroy", "-auto-approve", f"-var=deployers={only}")
        self.step("close_rooms", "administrator", "production", answer, "platform")
        self.write_rights(granted, self.used())
        after = named(self.machine.ask("everything"))
        self.rows["rest"] = [{"objects_before": len(self.before), "missing": sorted(self.before - after), "new": sorted(after - self.before)}]

    def change(self):
        """Bring a new program and a new password into both environments, while production waits at a question of Terraform."""
        self.machine.ask("write", folder="desk/news", files={"main.py": encoded(self.files["main.py"] + b"\n# The second version.\n")})
        self.machine.ask("replace", place="desk/main.py", by="desk/news/main.py")
        self.new_passwords()
        folder, values = "environments/{}", {environment: self.values(environment) for environment in ENVIRONMENTS}
        self.terraform("production", folder.format("production"), "apply", values={**values["production"], "TF_INPUT": "1"}, name="question")
        self.machine.until(lambda: self.machine.api("GET", LEASE.format("production"))["body"].get("spec", {}).get("holderIdentity"),
                           self.patience, "Nobody holds the lock of production.")
        self.step("question", "production", "production", folder=folder.format("production"))
        answer = self.terraform("production", folder.format("production"), "apply", "-auto-approve", "-lock-timeout=0s", values=values["production"])
        self.step("second_try", "production", "production", answer, folder.format("production"))
        for environment in reversed(ENVIRONMENTS):
            self.machine.ask("change_password", name=environment, password=self.passwords[environment])
            answer = (self.machine.ask("answer", name="question", text="yes\n", seconds=self.patience + 20) if environment == "production"
                      else self.terraform(environment, folder.format(environment), "apply", "-auto-approve", values=values[environment]))
            self.step("change", environment, environment, answer, folder.format(environment))

    def try_doors(self):
        """Let everybody who has a key try the doors of others. The administrator shows that each door is a real one."""
        keys = {**self.tokens, **{f"worker of {environment}": self.token(f"rewards-{environment}", "worker") for environment in ENVIRONMENTS}, "nobody": ""}
        for own, other in (ENVIRONMENTS, ENVIRONMENTS[::-1]):
            for door, method, path, body, kind in doors(own, other):
                for who in ("administrator", own, f"worker of {own}", "nobody"):
                    answer = self.machine.api(method, path, body, kind=kind, token=None if who == "administrator" else keys[who])
                    self.rows["doors"].append({"who": who, "door": door, "status": answer["status"]})
            for door, pod in greedy_pods().items():
                answer = self.machine.api("POST", f"/api/v1/namespaces/rewards-{own}/pods?dryRun=All", pod)
                reason = "PodSecurity" if "violates PodSecurity" in json.dumps(answer["body"]) else None
                self.rows["doors"].append({"who": "administrator", "door": f"{door} in {own}", "status": answer["status"], "reason": reason})

    def rules(self, token, room):
        """Ask the API what a key may do in a room. It resolves all roles and groups by itself."""
        answer = self.machine.api("POST", RIGHTS_OF, {"spec": {"namespace": room}}, token=token)["body"]["status"]
        if answer["incomplete"]:
            raise Broken("The API does not tell all rights of a key.")
        things = {("/".join(filter(None, (group, resource))), verb, name) for rule in answer["resourceRules"] for group in rule["apiGroups"]
                  for resource in rule["resources"] for verb in rule["verbs"] for name in rule.get("resourceNames") or [""]}
        return things | {(address, verb, "") for rule in answer.get("nonResourceRules") or [] for address in rule["nonResourceURLs"] for verb in rule["verbs"]}

    def granted(self):
        """Ask what each key may do in each room, and leave out what everybody could do in the empty cluster."""
        keys = {**self.tokens, **{f"worker of {environment}": self.token(f"rewards-{environment}", "worker") for environment in ENVIRONMENTS}}
        rooms = [thing["name"] for thing in self.machine.ask("everything") if thing["kind"] == "Namespace"]
        return {(who, room, *rule) for who, token in keys.items() for room in rooms for rule in self.rules(token, room) - self.everybody}

    def used(self):
        """Read from the audit log what Terraform and the workers have asked for, and what was refused. The director's own questions do not count."""
        found, refused = set(), set()
        accounts = {f"system:serviceaccount:deployer-{name}:deployer": name for name in self.tokens}
        accounts |= {f"system:serviceaccount:rewards-{environment}:worker": f"worker of {environment}" for environment in ENVIRONMENTS}
        for line in self.machine.sh("cat /var/log/audit*.log", timeout=self.patience).splitlines():
            event = json.loads(line)
            who, allowed = event["user"].get("username", ""), event["annotations"].get("authorization.k8s.io/decision") == "allow"
            # What a service account may ask without an object, as /version, everybody may. Only a refusal tells something.
            if who.startswith("system:serviceaccount:") and event.get("userAgent") != self.machine.agent and ("objectRef" in event or not allowed):
                thing = event.get("objectRef") or {"resource": event["requestURI"].split("?")[0]}
                resource = "/".join(filter(None, (thing.get("apiGroup"), thing["resource"], thing.get("subresource"))))
                (found if allowed else refused).add((accounts.get(who, who), thing.get("namespace", ""), resource, event["verb"], thing.get("name", "")))
        return found, refused

    def write_rights(self, granted, asked):
        """Write down each right and whether somebody has used it. If a right counts for one name only, then only a request for this name uses it."""
        used, refused = ({request if request in granted else (*request[:-1], "") for request in requests} for requests in asked)
        for right in sorted(granted | used | refused):
            who, room, resource, verb, name = right
            self.rows["rights"].append({"who": who, "room": room, "resource": resource, "verb": verb, "name": name,
                                        "granted": right in granted, "used": right in used, "refused": right in refused})


def words_in(thing):
    """Yield every name and every text of a description, as they are and not as JSON writes them."""
    if isinstance(thing, dict):
        for name, inner in thing.items():
            yield name
            yield from words_in(inner)
    elif isinstance(thing, list):
        for inner in thing:
            yield from words_in(inner)
    elif isinstance(thing, str):
        yield thing


def unpacked(text):
    """Return a text and everything that stands in it in base64, also in several lines, behind another word, and packed up to three times."""
    texts, last = [text], [text]
    for _ in range(3):
        runs = {run.rstrip("=") for text in last for run in PACKED.findall(text) + PACKED.findall(WRAPPED.sub("", text))}
        last = [decoded(run[start:]) for run in runs for start in range(4)]  # If a word stands before it, nobody knows where the base64 begins.
        texts += last
    return texts


def decoded(run):
    run = run[:-1] if len(run) % 4 == 1 else run
    return base64.b64decode(run.translate(URL_SAFE) + "=" * (-len(run) % 4)).decode(errors="replace")


def named(found):
    """Name each object of the cluster. Events and the leases of the computer come and go by themselves."""
    return {f"{thing['kind']} {thing['room']}/{thing['name']}" for thing in found
            if thing["kind"] not in ("Event", "Lease") or thing["kind"] == "Lease" and not thing["room"].startswith("kube-")}


def doors(own, other):
    """List what a key of one environment must not open: the rooms of the other one, and more power at home. Nothing is really changed."""
    patch, dry = "application/merge-patch+json", "?dryRun=All"
    note, plain = {"metadata": {"annotations": {"stranger": "was here"}}}, "application/json"
    pod = {"metadata": {"name": "stranger"}, "spec": {"containers": [{"name": "stranger", "image": WORKER_NAME, "securityContext": {
        "allowPrivilegeEscalation": False, "runAsNonRoot": True, "runAsUser": 65534, "capabilities": {"drop": ["ALL"]}, "seccompProfile": {"type": "RuntimeDefault"}}}]}}
    crown = {"metadata": {"name": "stranger"}, "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "cluster-admin"},
             "subjects": [{"kind": "ServiceAccount", "name": "worker", "namespace": f"rewards-{own}"}]}
    disk = {"metadata": {"name": "stranger"}, "spec": {"capacity": {"storage": "1Mi"}, "accessModes": ["ReadWriteOnce"], "hostPath": {"path": "/"}}}
    endless = {"metadata": {"name": "stranger", "annotations": {"kubernetes.io/service-account.name": "deployer"}}, "type": "kubernetes.io/service-account-token"}
    home, there, state = f"/api/v1/namespaces/rewards-{own}", f"/api/v1/namespaces/rewards-{other}", f"state-{other}"
    return [
        (f"read the state of {other}", "GET", f"/api/v1/namespaces/{state}/secrets/tfstate-default-rewards", None, plain),
        (f"list the states of {other}", "GET", f"/api/v1/namespaces/{state}/secrets", None, plain),
        (f"change the state of {other}", "PATCH", f"/api/v1/namespaces/{state}/secrets/tfstate-default-rewards{dry}", note, patch),
        (f"take the lock of {other}", "PATCH", LEASE.format(other) + dry, note, patch),
        (f"read the password of {other}", "GET", f"{there}/secrets/source", None, plain),
        (f"change the worker of {other}", "PATCH", f"/apis/apps/v1/namespaces/rewards-{other}/deployments/worker{dry}", note, patch),
        (f"delete the ledger of {other}", "DELETE", f"{there}/persistentvolumeclaims/ledger{dry}", None, plain),
        (f"start a pod in {other}", "POST", f"{there}/pods{dry}", pod, plain),
        (f"start any pod at home in {own}", "POST", f"{home}/pods{dry}", pod, plain),
        (f"give more rights at home in {own}", "POST", f"/apis/rbac.authorization.k8s.io/v1/namespaces/rewards-{own}/rolebindings{dry}", crown, plain),
        (f"ask for a key for the worker of {own}", "POST", f"{home}/serviceaccounts/worker/token{dry}", {"spec": {}}, plain),
        (f"make a key that never ends for the deployer of {own}", "POST", f"/api/v1/namespaces/deployer-{own}/secrets{dry}", endless, plain),
        (f"become the administrator from {own}", "POST", f"/apis/rbac.authorization.k8s.io/v1/clusterrolebindings{dry}", crown, plain),
        (f"create a disk from {own}", "POST", f"/api/v1/persistentvolumes{dry}", disk, plain),
        (f"create a room from {own}", "POST", f"/api/v1/namespaces{dry}", {"metadata": {"name": "stranger"}}, plain),
    ]


def greedy_pods():
    """Describe pods that nobody may start in the rooms of the workers, not even the administrator."""
    modest = {"allowPrivilegeEscalation": False, "runAsNonRoot": True, "runAsUser": 65534, "capabilities": {"drop": ["ALL"]}, "seccompProfile": {"type": "RuntimeDefault"}}

    def pod(security=None, **more):
        return {"metadata": {"name": "greedy"}, "spec": {"containers": [{"name": "greedy", "image": WORKER_NAME, "securityContext": security or modest}], **more}}

    return {"start a pod as root": pod({**modest, "runAsNonRoot": False, "runAsUser": 0}),
            "start a privileged pod": pod({**modest, "privileged": True, "allowPrivilegeEscalation": True}),
            "start a pod with a folder of the computer": pod(volumes=[{"name": "computer", "hostPath": {"path": "/"}}]),
            "start a pod in the network of the computer": pod(hostNetwork=True)}


def brief(said):
    """Return the sentence that matters: the first error with its reason, or the last result."""
    lines = [line.strip("│╷╵ ").strip() for line in said.splitlines()]
    lines = [line for line in lines if line]
    for place, line in enumerate(lines):
        if line.startswith("Error: "):
            return " ".join(lines[place:place + 2])[:400]
    results = [line for line in lines if line.startswith(("Apply complete!", "Destroy complete!", "No changes."))]
    return results[-1] if results else (lines[-1][:400] if lines else "")
