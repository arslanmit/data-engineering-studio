"""Say on paper what every story must show, step by step.

These are the rules of Terraform and Kubernetes that the README names, written down once more without them. A story of the
exercise has to follow each of them, or a reader could not trust what it shows about an unsafe design.
"""

import json

APP = (("ConfigMap", "program"), ("Deployment", "worker"), ("PersistentVolumeClaim", "ledger"), ("Secret", "source"))
ENVIRONMENTS = ("production", "staging")
FIRST = ("A", "B")  # The awards that each worker has written before something happens. Then A comes once more, and C.
REST = ("A", "C")
THIEF = ("read the password of staging", "read the state of staging", "read the password of production", "read the state of production",
         "become the administrator", "start a program in staging", "delete the ledger of production", "delete the worker of production",
         "delete the worker of staging")
# The doors that a key of one environment must not open: those of the other one, and more power at home. Nobody at all may start the last pods.
FOREIGN = ("read the state of {other}", "list the states of {other}", "change the state of {other}", "take the lock of {other}", "read the password of {other}",
           "change the worker of {other}", "delete the ledger of {other}", "start a pod in {other}", "start any pod at home in {own}",
           "give more rights at home in {own}", "ask for a key for the worker of {own}", "make a key that never ends for the deployer of {own}",
           "become the administrator from {own}", "create a disk from {own}", "create a room from {own}")
GREEDY = ("start a pod as root in {own}", "start a privileged pod in {own}", "start a pod with a folder of the computer in {own}",
          "start a pod in the network of the computer in {own}")
OPEN = {"none": (), "edit": ("read the password of staging", "start a program in staging", "delete the worker of staging"), "cluster_admin": THIEF}


class Place:
    """One environment: the objects in its room, its disk and its worker."""

    def __init__(self, name, rights, storage):
        self.name, self.storage, self.copies, self.key = name, storage, {}, rights != "none"
        self.fixed = {("Role", "deployer"), ("RoleBinding", "deployer"), ("ServiceAccount", "worker"), *([("RoleBinding", "worker")] if rights == "edit" else [])}
        self.objects = {thing: 1 for thing in self.fixed} | {("PersistentVolume", f"ledger-{name}"): 1}
        self.disk, self.worker, self.memory, self.left, self.pods = set(), None, set(), 4, 0

    def add(self, *things):
        for thing in things:
            self.copies[thing] = self.objects[thing] = self.copies.get(thing, 0) + 1

    def start_pod(self):
        self.pods += 1
        self.worker = {"pod": self.pods, "starts": 1, "ended": None, "key": self.key}

    def write(self, events):
        (self.disk if self.storage == "volume" else self.memory).update(events)

    def build(self):
        self.add(*APP)
        self.start_pod()
        self.write(FIRST)
        self.left = 2

    def go_on(self):
        if self.worker:
            self.write(REST)
            self.left = 0

    def lose_worker(self):
        self.objects.pop(("Deployment", "worker"), None)
        self.worker, self.memory = None, set()

    def lose_ledger(self):
        """The claim goes, then the disk that belonged to it, and the data with both."""
        self.objects.pop(("PersistentVolumeClaim", "ledger"), None)
        self.objects.pop(("PersistentVolume", f"ledger-{self.name}"), None)
        self.disk = None

    def lose_all(self):
        self.lose_worker()
        self.lose_ledger()
        for thing in APP:
            self.objects.pop(thing, None)

    def close(self):
        self.objects = {}

    def stop(self, how):
        """What dies with the process, with the pod and with the computer? The container always, the pod only once, the disk never."""
        if how == "pod":
            self.start_pod()
        else:
            self.worker = {**self.worker, "starts": self.worker["starts"] + 1, "ended": {"process": 137, "computer": 255}[how]}
        if self.storage == "container" or how == "pod":
            self.memory = set()

    def picture(self):
        awards = (self.disk if self.storage == "volume" else self.memory) if self.worker else set()
        return {"objects": sorted([kind, name, number] for (kind, name), number in self.objects.items()), "awards": sorted(awards),
                "disk": None if self.disk is None else sorted(self.disk), "worker": self.worker and dict(self.worker), "pods": 1 if self.worker else 0, "left": self.left}


def held(environment):
    return sorted([kind, f"rewards-{environment}", name] for kind, name in APP)


def the_platform(request, places, states, crowned):
    """Return what the cluster holds beside the environments: their rooms, their deployers with the states, and who has which role."""
    shared, open_rooms = request["state"] != "own_state", [name for name in ENVIRONMENTS if places[name].objects]
    deployers = ["shared"] if shared else open_rooms
    objects = {f"state-{name}": sorted(["Role deployer", "RoleBinding deployer", *(
        f"{kind}{state.split('/')[1]}" for state in states if state.startswith(f"state-{name}/") for kind in ("Secret ", "Lease lock-"))]) for name in deployers}
    objects |= {f"deployer-{name}": ["ServiceAccount deployer"] for name in deployers}
    alone = [*(f"Namespace rewards-{name}" for name in open_rooms), *(f"Namespace {kind}-{name}" for name in deployers for kind in ("state", "deployer"))]
    bindings = [f"state-{name}/deployer: Role deployer for ServiceAccount deployer-{name}/deployer" for name in deployers]
    bindings += [f"rewards-{name}/deployer: Role deployer for ServiceAccount deployer-{'shared' if shared else name}/deployer" for name in open_rooms]
    if request["rights"] == "edit":
        bindings += [f"rewards-{name}/worker: ClusterRole edit for ServiceAccount rewards-{name}/worker" for name in open_rooms]
    if request["rights"] == "cluster_admin":
        alone += [f"ClusterRoleBinding worker-{name}" for name in open_rooms] + ["ClusterRoleBinding stranger"] * crowned
        bindings += [f"everywhere/worker-{name}: ClusterRole cluster-admin for ServiceAccount rewards-{name}/worker" for name in open_rooms]
        bindings += ["everywhere/stranger: ClusterRole cluster-admin for ServiceAccount rewards-staging/worker"] * crowned
    return {"objects": {**({"": sorted(alone)} if alone else {}), **dict(sorted(objects.items()))}, "bindings": sorted(bindings)}


def on_paper(request):
    """Return what each step must show: its facts, both environments, what each state holds, and the platform around them."""
    places = {name: Place(name, request["rights"], request["ledger"] if name == "staging" else "volume") for name in ENVIRONMENTS}
    production, staging = places["production"], places["staging"]
    design, states, told, crowned = request["state"], {}, [], []
    shared = design != "own_state"

    def step(event, who, environment, folder=None, planned=None, status=None, workspace=None, done=None):
        told.append({"event": event, "who": who, "environment": environment, "folder": folder, "workspace": workspace, "planned": planned,
                     "done": planned if done is None and status == 0 else done, "status": status,
                     "seen": {name: place.picture() for name, place in places.items()}, "states": {name: dict(state) for name, state in states.items()},
                     "platform": the_platform(request, places, states, bool(crowned))})

    def save(name, environment=None):
        """Terraform saves a state that has changed. It holds the four objects of an environment with their password, or nothing."""
        states[name] = {"version": states[name]["version"] + 1 if name in states else 1, "line": 1, "holds": held(environment) if environment else [],
                        "passwords": [environment] if environment else []}

    def state_of(environment):
        return f"state-shared/tfstate-{environment if design == 'workspaces' else 'default'}-rewards" if shared else f"state-{environment}/tfstate-default-rewards"

    def build(environment, slip=False):
        who, folder = ("shared", "environments/shared") if shared else (environment, f"environments/{'production' if slip else environment}")
        at = "production" if slip else environment  # Where the hands of the operator are.
        workspace = at if design == "workspaces" else None
        if slip and not shared:
            return step("build", who, environment, folder, None, 1, workspace)  # The key of staging does not open this state.
        if design == "workspaces" and environment == "production":
            save("state-shared/tfstate-default-rewards")  # Terraform makes an empty one before anybody chooses a workspace.
        holds = states[state_of(at)]["holds"] if state_of(at) in states else []
        if replaced := bool(holds) and holds != held(environment):
            production.lose_all()
        places[environment].build()
        save(state_of(at), environment)
        return step("build", who, environment, folder, [4, 0, 4 if replaced else 0], 0, workspace)

    def destroy(environment):
        places[environment].lose_all()
        save(state_of(environment))
        step("destroy", environment, environment, f"environments/{environment}", [0, 0, 4], 0)

    def go_on():
        for place in places.values():
            place.go_on()
        step("go_on", "source", None)

    def stop(how):
        for place in places.values() if how == "computer" else [staging]:
            if place.worker:
                place.stop(how)
        step(f"stop_{how}", "nobody", None if how == "computer" else "staging")

    def steal():
        if request["rights"] != "none":
            staging.add(("Pod", "stranger"))
            staging.lose_worker()
        if request["rights"] == "cluster_admin":
            production.lose_worker()
            production.lose_ledger()
            crowned.append("stranger")
        step("theft", "thief", "staging")

    objects = 5 * (2 + (1 if shared else 2)) + (2 if request["rights"] != "none" else 0)  # Five for each environment, and five for each deployer.
    step("platform", "administrator", None, "platform", [objects, 0, 0], 0)
    build("production")
    incident = request["incident"]
    if incident == "state":
        build("staging", request["slip"])
    else:
        build("staging")
    if incident == "theft":
        steal()
    elif incident == "restart":
        stop(request["restart"])
    elif incident == "teardown" and request["teardown"] == "by_hand":
        staging.lose_worker()
        step("by_hand", "staging", "staging")
    elif incident == "teardown" and request["teardown"] == "empty_state":
        step("destroy", "staging", "staging", "environments/staging", [0, 0, 0], 0)  # An empty state holds nothing to remove.
    elif incident == "teardown":
        destroy("staging")
    if incident != "day":
        go_on()
        return told
    step("question", "production", "production", "environments/production")
    step("second_try", "production", "production", "environments/production", None, 1)
    for environment in ("staging", "production"):
        places[environment].start_pod()
        save(state_of(environment), environment)
        step("change", environment, environment, f"environments/{environment}", [0, 3, 0], 0)
    steal()
    for how in ("process", "pod", "computer"):
        stop(how)
    go_on()
    for environment in ("staging", "production"):
        destroy(environment)
        places[environment].close()
        states.pop(state_of(environment))
        step("close_rooms", "administrator", environment, "platform", [0, 0, 9], 0)
    return told


def difference(rows, request, deliveries):
    """Compare the rows of a story with the paper, and name each difference in one sentence. The deliveries say what stands in an award."""
    paper = on_paper(request)
    if len(rows["steps"]) != len(paper):
        yield f"the story has {len(rows['steps'])} steps instead of {len(paper)}"
        return

    def same(one, other):
        return json.dumps(one, sort_keys=True) == json.dumps(other, sort_keys=True)  # So 1 is not true.

    def awards(names):
        return None if names is None else [deliveries[name] for name in names]

    def in_order(found):
        return found and sorted(found, key=lambda award: str(award["event_id"]))

    platform = None
    for number, (step, right) in enumerate(zip(rows["steps"], paper), 1):
        about = f"step {number} ({step['event']})"
        facts = {name: value for name, value in right.items() if name not in ("seen", "states", "platform")}
        found = {name: step[name] for name in facts}
        if not same(found, facts):
            yield f"step {number} is {found} instead of {facts}"
        for name, picture in right["seen"].items():
            wanted = {**picture, "awards": awards(picture["awards"]), "disk": awards(picture["disk"])}
            shown = [{"objects": sorted(row["objects"]), "awards": in_order(row["awards"]), "disk": in_order(row["disk"]), "worker": row["worker"], "pods": row["pods"], "left": row["left"]}
                     for row in rows["seen"] if row["step"] == number and row["environment"] == name]
            if not same(shown, [wanted]):
                yield f"{about}: {name} shows {shown} instead of {wanted}"
        kept = sorted(([f"{row['room']}/{row['name']}", {**{part: row[part] for part in ("version", "line", "passwords")}, "holds": sorted(row["holds"])}]
                       for row in rows["states"] if row["step"] == number), key=lambda state: state[0])
        if not same(kept, sorted([name, state] for name, state in right["states"].items())):
            yield f"{about}: the states are {kept} instead of {right['states']}"
        for row in rows["platform"]:
            if row["step"] == number and row["changed"]:
                platform = {"objects": row["objects"], "bindings": row["bindings"]}
        if not same(platform, right["platform"]):
            yield f"{about}: around the environments stands {platform} instead of {right['platform']}"
