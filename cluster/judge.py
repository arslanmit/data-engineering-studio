"""Say what a story has shown: from the objects, the ledgers and the doors, and never from the words of Terraform."""

import json

ROOM = {"ConfigMap", "Deployment", "PersistentVolumeClaim", "Secret"}  # What Terraform builds in the room of an environment.


def wanted(deliveries):
    """Work out the awards from the raw deliveries. An event counts once, however often it comes."""
    return {row["event_id"]: row for row in (json.loads(line) for line in deliveries.splitlines() if line.strip())}


def points(awards):
    return sum(row["points"] for row in awards)


def in_room(seen):
    """Return the objects of an environment that did not come with its room, and its disk."""
    own = {("Role", "deployer"), ("RoleBinding", "deployer"), ("RoleBinding", "worker"), ("ServiceAccount", "worker")}
    return [(kind, name, number) for kind, name, number in seen["objects"] if (kind, name) not in own]


def judge(request, datasets, deliveries):
    """Name what was found. The page compares it with the guess, and the acceptance check with a prediction on paper."""
    awards, incident = wanted(deliveries), request["incident"]
    last = max(row["step"] for row in datasets["seen"])
    seen = {(row["step"], row["environment"]): row for row in datasets["seen"]}
    built = min(row["step"] for row in datasets["steps"] if row["event"] == "build")
    ends = {environment: seen[last, environment] for environment in ("production", "staging")}

    def complete(row):
        return bool(row["worker"]) and sorted(row["awards"], key=json.dumps) == sorted(awards.values(), key=json.dumps)

    first, end = in_room(seen[built, "production"]), in_room(ends["production"])
    unharmed = complete(ends["production"]) and first == end
    doors = [{"door": row["door"], "open": 200 <= row["status"] < 300} for row in datasets.get("doors", []) if row["who"] == "thief"]
    left = [[kind, name] for kind, name, _ in in_room(ends["staging"]) if kind != "PersistentVolume" or ends["staging"]["disk"]]
    if incident == "state":
        there = any(kind == "Deployment" for kind, _, _ in in_room(ends["staging"]))
        found = "lost" if not end else "refused" if unharmed and not there else "both" if unharmed and complete(ends["staging"]) else "other"
    elif incident == "theft":
        opened = [door["door"] for door in doors if door["open"]]
        found = "other" if not any(row["status"] for row in datasets.get("doors", []) if row["who"] == "thief") else "nothing" if not opened else "everything" if any("production" in door for door in opened) else "staging"
    elif incident == "restart":
        found = "kept" if complete(ends["staging"]) else "lost"
    else:
        found = "all" if ends["staging"]["worker"] else "rest" if left else "clean"
    if incident in ("restart", "teardown") and not unharmed:
        found = "other"
    return {"found": found, "right": unharmed and found in ("both", "refused", "nothing", "kept", "clean"), "production_unharmed": unharmed,
            "awards": {name: len(row["awards"]) for name, row in ends.items()}, "points": {name: points(row["awards"]) for name, row in ends.items()},
            "wanted": {"awards": len(awards), "points": points(awards.values())}, "doors": doors, "left": left if incident == "teardown" else []}
