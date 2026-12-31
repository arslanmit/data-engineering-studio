"""Say on paper what every story must show, step by step.

These are the rules of Terraform and Kubernetes that the README names, written down once more without them. A story of the
exercise has to follow each of them, or a reader could not trust what it shows about an unsafe design.
"""

APP = (("ConfigMap", "program"), ("Deployment", "worker"), ("PersistentVolumeClaim", "ledger"), ("Secret", "source"))
ENVIRONMENTS = ("production", "staging")
FIRST = ("A", "B")  # The awards that each worker has written before something happens. Then A comes once more, and C.
REST = ("A", "C")
THIEF = ("read the password of staging", "read the state of staging", "read the password of production", "read the state of production",
         "become the administrator", "start a program in staging", "delete the ledger of production", "delete the worker of production",
         "delete the worker of staging")
OPEN = {"none": (), "edit": ("read the password of staging", "start a program in staging", "delete the worker of staging"), "cluster_admin": THIEF}


class Place:
    """One environment: the objects in its room, its disk and its worker."""

    def __init__(self, name, rights, storage):
        self.name, self.storage, self.copies = name, storage, {}
        self.fixed = {("Role", "deployer"), ("RoleBinding", "deployer"), ("ServiceAccount", "worker"), *([("RoleBinding", "worker")] if rights == "edit" else [])}
        self.objects = {thing: 1 for thing in self.fixed} | {("PersistentVolume", f"ledger-{name}"): 1}
        self.disk, self.worker, self.memory, self.left, self.pods = set(), None, set(), 4, 0

    def add(self, *things):
        for thing in things:
            self.copies[thing] = self.objects[thing] = self.copies.get(thing, 0) + 1

    def start_pod(self):
        self.pods += 1
        self.worker = {"pod": self.pods, "starts": 1, "ended": None}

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
                "disk": None if self.disk is None else sorted(self.disk), "worker": self.worker and dict(self.worker), "left": self.left}


def held(environment):
    return sorted([kind, f"rewards-{environment}", name] for kind, name in APP)


def on_paper(request):
    """Return what each step must show: its facts, both environments and the states, and the answers at the doors."""
    places = {name: Place(name, request["rights"], request["ledger"] if name == "staging" else "volume") for name in ENVIRONMENTS}
    production, staging = places["production"], places["staging"]
    design, states, told = request["state"], {}, []
    shared = design != "own_state"

    def step(event, who, environment, folder=None, planned=None, status=None, workspace=None, done=None):
        told.append({"event": event, "who": who, "environment": environment, "folder": folder, "workspace": workspace, "planned": planned,
                     "done": planned if done is None and status == 0 else done, "status": status,
                     "seen": {name: place.picture() for name, place in places.items()}, "states": {name: list(holds) for name, holds in states.items()}})

    def state_of(environment):
        return f"state-shared/tfstate-{environment if design == 'workspaces' else 'default'}-rewards" if shared else f"state-{environment}/tfstate-default-rewards"

    def build(environment, slip=False):
        who, folder = ("shared", "environments/shared") if shared else (environment, f"environments/{'production' if slip else environment}")
        at = "production" if slip else environment  # Where the hands of the operator are.
        workspace = at if design == "workspaces" else None
        if slip and not shared:
            return step("build", who, environment, folder, None, 1, workspace)  # The key of staging does not open this state.
        if design == "workspaces":
            states.setdefault("state-shared/tfstate-default-rewards", [])
        holds = states.get(state_of(at), [])
        if replaced := bool(holds) and holds != held(environment):
            production.lose_all()
        places[environment].build()
        states[state_of(at)] = held(environment)
        return step("build", who, environment, folder, [4, 0, 4 if replaced else 0], 0, workspace)

    def destroy(environment):
        places[environment].lose_all()
        states[state_of(environment)] = []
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
        step("theft", "thief", "staging")

    objects = 4 * (2 + (1 if shared else 2)) + 2 + (2 if request["rights"] != "none" else 0)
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
        step("change", environment, environment, f"environments/{environment}", [0, 3, 0], 0)
    steal()
    for how in ("process", "pod", "computer"):
        stop(how)
    go_on()
    for environment in ("staging", "production"):
        destroy(environment)
        places[environment].close()
        states.pop(state_of(environment))
        step("close_rooms", "administrator", environment, "platform", [0, 0, 8], 0)
    return told


def difference(steps, seen, states, request):
    """Compare the rows of a story with the paper, and name each difference in one sentence."""
    paper = on_paper(request)
    if len(steps) != len(paper):
        yield f"the story has {len(steps)} steps instead of {len(paper)}"
        return
    for number, (step, right) in enumerate(zip(steps, paper), 1):
        facts = {name: value for name, value in right.items() if name not in ("seen", "states")}
        found = {name: step[name] for name in facts}
        if found != facts:
            yield f"step {number} is {found} instead of {facts}"
        for name, picture in right["seen"].items():
            row = next((row for row in seen if row["step"] == number and row["environment"] == name), None)
            shown = row and {"objects": row["objects"], "awards": sorted(award["event_id"] for award in row["awards"]), "worker": row["worker"], "left": row["left"],
                             "disk": None if row["disk"] is None else sorted(award["event_id"] for award in row["disk"])}
            if shown != picture:
                yield f"step {number} ({step['event']}): {name} shows {shown} instead of {picture}"
        kept = {f"{row['room']}/{row['name']}": sorted(row["holds"]) for row in states if row["step"] == number}
        if kept != right["states"]:
            yield f"step {number} ({step['event']}): the states hold {kept} instead of {right['states']}"
