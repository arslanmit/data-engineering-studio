"""Work out what follows from the recorded rows of a run, without the release program and without dbt.

The checks judge what a run has recorded. This module asks whether its rows belong together: the digests, the lines and
the names, what each command and each process said, and the notes of the source. Whoever edits one of them must also
edit all others that follow from it. It never performs a program, so it cannot refuse a correct one that works in
another way.
"""

import json
from hashlib import sha256
from itertools import groupby

from release.reconcile import EMPTY, POINTER_FIELDS, TABLES, contents_of, files_in
from warehouse import acceptance as warehouse
from warehouse.lab import MOVES, PAGES, read_lines
from workspace_runner.manifest import canonical

REFUSED = 3
# What each entry of a timeline says beside its step, its phase, its actor and its event.
SAID = {
    ("supervisor", "started"): {"command"}, ("supervisor", "ended"): {"command", "status"},
    ("supervisor", "refused"): {"reason", "names"}, ("file system", "change"): {"number", "change", "paths"},
    ("file system", "wrote"): {"number", "bytes"}, ("source", "closed"): {"window", "loads"},
    ("source", "arrived"): {"loads"}, ("source", "failed"): {"kind", "load"}, ("scheduler", "named"): {"release"},
    ("somebody", "contradicted"): {"kind"}, ("somebody", "put back"): {"file"}}
LOOK = {"content", "lines", "problem", "pointer", "manifest", "ledger", *POINTER_FIELDS}  # what a reader found
SEEN = LOOK | {"step", "phase", "command", "status", "files", "seal"}
POINT = {"phase", "command", "number", "half", "change", "paths", "status", "killed_before", "bytes", "killed", "left",
         "successor", "leftovers", "repeated", "repeated_changes", "successor_ends", "repeated_ends"}
MAPS = ("crash_map", "error_map")  # the modes that end a command at each of its changes
# The phases of the long stories, one after another. The loads depend on the check of the window.
LONG = {
    "every_damage": ["no_awards", "window_1_prepared", "wrong_first", "window_1", "window_2_prepared", "damaged_next",
                     "pointer_next", "wrong_next", "window_2", "damaged_current", "pointer_current", "wrong_current",
                     "late_release", "damaged_previous", "unused", "first_again"],
    "every_return": ["window_1", "window_2", "restore", "damaged_restored", "pointer_restored", "late_withdrawn",
                     "late_first", "wrong_restored", "damaged_withdrawn", "after_restore", "late_restore",
                     "damaged_withdraw_4", "withdraw_4", "withdraw_4_again", "damaged_withdraw_5", "withdraw_5",
                     "withdraw_5_again", "withdraw_6", "withdraw_6_again", "late_withdraw"],
    "every_retry": ["window_1_prepared", "window_2_prepared", "window_2_prepared_again", "hidden_first", "window_1",
                    "hidden_next", "window_2", "hidden_current", "hidden_previous",
                    *["left_by_release", "left_by_restore"] * 5],
    "every_load": [f"{phase}{when}" for window in (1, 2) for phase, when in (
        (f"window_{window}", "_load"), (f"contradiction_{window}", ""), (f"window_{window}", ""),
        (f"window_{window}", "_late_load"), (f"contradiction_{window}", "_late"))]}
MOMENTS = ("killed", "successor", "repeated")
# The builds behind input/tables.jsonl. The last one repeats window 1 in a warehouse that already holds everything.
WAREHOUSE_BUILDS = [("backfill", first, last, False) for first, last in ((1, 4), (8, 8), (4, 7), (1, 4))]
# The columns in the order in which the warehouse stage publishes them. It sorts its rows by all of them.
COLUMNS = {"dim_player": ("player_key", "player", "team", "valid_from", "valid_to", "build"),
           "dim_date": ("date_key", "week_start", "month_start"),
           "fct_award": ("event_id", "player_key", "date_key", "player", "points", "event_time", "build"),
           "quarantine": ("event_id", "player", "points", "event_time", "schema_version", "source_partition"),
           "team_points": ("date_key", "team", "awards", "players", "points")}


def differ(value, other):
    """Compare what JSON says. For Python, 1 equals true and 1.0."""
    return canonical(value) != canonical(other)


def plain(value):
    """Tell whether a value holds only what a run records: texts, whole numbers, and nothing."""
    if isinstance(value, (dict, list)):
        return all(map(plain, value.values() if isinstance(value, dict) else value))
    return value is None or type(value) in (int, str)


def short(digest):
    return digest and digest[:12]


# Releases

def unfounded(settings, datasets):
    """Yield a sentence for each recorded row of a release run that does not follow from the others."""
    wanted = {"timeline", "seen", "contents", "texts", *(["crash_map"] if settings["mode"] in MAPS else [])}
    if datasets.keys() != wanted:
        yield f"The run published {sorted(datasets)}."
        return
    looks = [*datasets["seen"], *(point[moment] for point in datasets.get("crash_map", ()) for moment in MOMENTS)]
    said = [row for row in datasets["timeline"] if row.get("actor") != "release"]  # The program may use any value.
    if not all(plain({**datasets, "timeline": said}[name]) for name in wanted - {"contents"}):
        yield "A row holds a value of another type."
    yield from unread(datasets, looks)
    cases = {}
    for name in ("seen", "timeline"):
        for row in datasets[name]:
            cases.setdefault(row.get("case"), {"seen": [], "timeline": []})[name].append(row)
    if [*cases] != ([*range(1, 9)] if settings["mode"] == "every_fault" else [None]):
        yield f"The run told the cases {[*cases]}."
        return
    for case, rows in cases.items():
        yield from unsaid(settings, case, rows["seen"], rows["timeline"], contents_of(datasets))
    if "crash_map" in datasets:
        yield from unmapped(datasets["seen"], datasets["crash_map"])


def unread(datasets, looks):
    """Compute the digests of everything that the readers read, and read their pointers again."""
    files, contents, texts = files_in(datasets), datasets["contents"], datasets["texts"]
    if any(row.keys() - {"text"} != {"content", "table", "row"} for row in contents):
        yield "A row of the contents has other fields."
    if any("text" in row and differ(row["row"], read(row["text"])) for row in contents):
        yield "A row does not say what its line says."
    places = [(row["content"], TABLES.index(row["table"])) for row in contents]
    if places != sorted(places) or files.keys() != {look["content"] for look in looks}:
        yield "The contents are not those that readers saw, or stand in another order."
    for content, tables in files.items():
        digests = {name: found["sha256"] for name, found in tables.items()}
        if content != sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest():
            yield f"The content {short(content)} has another digest."
    known = {row["digest"]: row["text"] for row in texts}
    named = {look.get(name) for look in looks for name in ("pointer", "manifest", "ledger")} - {None}
    if [*known] != sorted(named) or len(known) != len(texts) or any(row.keys() != {"digest", "text"} for row in texts):
        yield "The texts are not those that readers saw, or stand in another order."
        return
    for digest, text in known.items():
        if digest != sha256(text.encode("latin-1")).hexdigest():
            yield f"The text {short(digest)} has another digest."
    for look in looks:
        if differ(look["lines"], {name: found["rows"] for name, found in files[look["content"]].items()}):
            yield f"The content {short(look['content'])} has other numbers of lines."
        fields = ("problem", *POINTER_FIELDS, *(["seal"] if "seal" in look else []))
        said = told(known, look["pointer"])
        if differ([look[field] for field in fields], [said[field] for field in fields]):
            yield f"The pointer {short(look['pointer'])} says something else."
    for step in datasets["seen"]:
        name = f"After step {step['step']}"
        if step.keys() - {"case"} != SEEN:
            yield f"{name}, a reader published other fields."
            continue
        if differ(step["files"], {name: found["sha256"] for name, found in files[step["content"]].items()}):
            yield f"{name}, the tables have other digests."


def read(line):
    """Read a line that is written in another way than the program writes its rows. Each character stands for a byte."""
    try:
        return json.loads(line.encode("latin-1").decode())
    except ValueError:
        return {"unreadable": line.splitlines()[0].encode("latin-1").decode("ascii", "backslashreplace")}


def told(texts, digest):
    """Read a pointer as the reader does."""
    try:
        pointer = json.loads(texts[digest]) if digest else {}
    except ValueError:
        pointer = None
    broken = not isinstance(pointer, dict) or not isinstance(pointer.get("digest", ""), str)
    return {"problem": "The pointer cannot be read." if broken else None,
            **{name: None if broken else pointer.get(name) for name in ("seal", *POINTER_FIELDS)}}


def outcomes(phase, command):
    """Return how a command of a long story may end. The checks judge the commands of the other stories."""
    if phase in ("late_first", "late_restore", "late_withdraw") or phase.endswith("_load"):
        # Readers already see this artifact, this release was withdrawn long ago, or an unsafe check accepts the window.
        return 0, REFUSED
    refused = phase.startswith(("contradiction", "wrong_", "pointer_", "late_"))
    return (REFUSED,) if refused or phase.startswith(("damaged_", "hidden_")) and command != "prepare" else (0,)


def notes_of(settings, case):
    """Return what the source must have noted, apart from the loads that fail one after another."""
    first, second = [1, 2, 3, 4], [5, 6, 7, 8]
    if settings["mode"] == "every_load":
        return [(f"window_{window}{phase}", event, facts) for window, loads in ((1, first), (2, second))
                for phase, event, facts in (("_load", "closed", {"window": window, "loads": loads}),
                                            ("", "arrived", {"loads": loads}))]
    if settings["mode"] not in ("story", "every_fault"):
        return []
    late = case > 4 if case else settings["missing_loads"]  # The first fault changes last.
    early = late or settings["changed_load"]
    closed = (f"window_2{'_early' if early else ''}", "closed", {"window": 2, "loads": second})
    arrived = ("window_2", "arrived", {"loads": [5, 6, 7] if late else second})
    return [("window_1", "closed", {"window": 1, "loads": first}),
            *([closed, ("window_2_early", "arrived", {"loads": [8] if late else second}), arrived] if early
              else [arrived, closed])]


def unsaid(settings, case, seen, timeline, contents):
    """Compare the notes about each command with what became of it."""
    if [step["step"] for step in seen] != [*range(1, len(seen) + 1)]:
        yield "The steps have gaps."
        return
    order = [phase for phase in LONG.get(settings["mode"], ())
             if not phase.startswith("contradiction") or settings["window_check"] == "source_note"]
    if order and [phase for phase, _ in groupby(step["phase"] for step in seen)] != order or {
            step["command"] for step in seen} - {"prepare", "publish", "restore"}:
        yield "The story has other phases or commands."
    phases, entries = {step["step"]: step["phase"] for step in seen}, {step["step"]: [] for step in seen}
    notes, changes, number = [], [], 0
    for entry in timeline:
        about = (entry["actor"], entry["event"])
        number += about == ("supervisor", "started")
        if differ(entry["step"], number):
            yield f"An entry of step {number} carries the number {entry['step']}."
            return
        if entry["actor"] in ("supervisor", "file system", "release") or entry["event"] == "put back":
            places = [phases.get(number)]  # Before the first command, there is none.
        else:  # Everybody else acts between two commands.
            places = [phases.get(number), phases.get(number + 1)]
        if entry["phase"] not in places or entry["phase"] is None:
            yield f"An entry of step {number} belongs to the phase {entry['phase']}."
            continue
        if number:
            entries[number].append(entry)
        if entry["actor"] == "release":
            continue  # The program may say whatever it likes.
        facts = {name: value for name, value in entry.items()
                 if name not in ("case", "step", "phase", "actor", "event")}
        if about == ("somebody", "changed"):
            changes.append([facts["kind"], facts["file"]])
            yield from untrue(facts, seen, contents)
        elif about not in SAID or facts.keys() != SAID[about] | (
                {"bytes"} if facts.get("change") in ("rename", "link") else set()):
            yield f"Step {number}: {' '.join(about)} with other fields."
        elif about == ("somebody", "put back") and facts["file"] != "pointer":
            yield f"Step {number}: somebody put back {facts['file']}."
        elif entry["actor"] == "source" and entry["event"] != "failed":
            notes.append((entry["phase"], entry["event"], facts))
    if differ(notes, notes_of(settings, case)):
        yield "The source noted something else."
    changed = settings["changed_artifact"] if case is None else case % 4 in (3, 0)  # The second fault of three.
    award = ["fitting", "fct_award.jsonl"]
    repaired = [["team_points", "team_points.jsonl"], award] if settings["switch"] == "pointer" else []
    wanted = {**dict.fromkeys(MAPS, repaired),
              "story": [award] * (changed + settings["changed_previous"]), "every_fault": [award] * changed}
    if differ(changes, wanted.get(settings["mode"], changes)):  # The checks count those of the long stories.
        yield "Somebody changed something else."
    for step in seen:
        name, said = f"Step {step['step']}", entries[step["step"]]
        found = {event: [entry for entry in said if entry["event"] == event and entry["actor"] != "release"]
                 for event in ("started", "ended", "refused", "change", "wrote")}
        if (differ([entry["command"] for entry in found["started"]], [step["command"]])
                or differ([[entry["command"], entry["status"]] for entry in found["ended"]],
                          [[step["command"], step["status"]]])
                or len(found["refused"]) != (step["status"] == REFUSED)):
            yield f"{name}: the supervisor noted another command or another end."
        # Before the last restore, somebody has changed the artifact that "late_withdraw" asks for.
        if step["phase"].startswith(("contradiction", "wrong_", "late_")) and step["phase"] != "late_withdraw" and any(
                entry["names"] for entry in found["refused"]):
            yield f"{name}: the refusal names a load or a file, but nothing is wrong with them."
        if settings["mode"] in LONG and step["status"] not in outcomes(step["phase"], step["command"]):
            yield f"{name} ended with status {step['status']}."
        numbers, wrote = [entry["number"] for entry in found["change"]], [entry["number"] for entry in found["wrote"]]
        opened = {entry["number"] for entry in found["change"] if entry["change"] == "open"}
        if numbers != [*range(1, len(numbers) + 1)] or wrote != sorted({*wrote}) or not opened.issuperset(wrote):
            yield f"{name}: the numbers of the changes do not follow each other."


def untrue(facts, seen, contents):
    """Look up what somebody claims to have changed: a pointer, or a file of an artifact that readers saw."""
    if facts.get("file") == "pointer":
        if facts.keys() != {"kind", "file", "field"}:
            yield "The change of a pointer has other fields."
        return
    award = facts["kind"] == "edited" or (facts["kind"], facts["file"]) == ("fitting", "fct_award.jsonl")
    if facts.keys() != {"kind", "artifact", "file", *(("award", "points") if award else ())}:
        yield "The change of an artifact has other fields."
        return
    looks = [step for step in seen if step["status"] == 0 and short(step["digest"]) == facts["artifact"]]
    if not looks:
        yield f"Somebody changed the artifact {facts['artifact']}, but no reader ever saw it."
    elif award:
        # An unsafe program shows the changed artifact itself. All others show it as it was.
        first = contents[looks[0]["content"]]["fct_award"][0]
        if "unreadable" in first:
            yield "Somebody changed an award that no reader could read."
            return
        points = first["points"] + (looks[0]["manifest"] == looks[0]["digest"])
        if differ([facts["award"], facts["points"]], [first["event_id"], points]):
            yield f"Somebody changed the award {facts['award']} to {facts['points']} points."


def unmapped(seen, points):
    """Compare each kill with the run without kills. The checks compare its changes, and how each process ended."""
    order, ends, calm = [], {}, [EMPTY, *seen]
    for step in seen:
        order.append((step["phase"], step["command"]))
        ends[step["phase"]] = step
    places = [(order.index((point["phase"], point["command"])), point["number"], point["half"] is not None)
              for point in points]
    if places != sorted({*places}):
        yield "The kills stand in another order."

    def pointer(look):
        return [look["problem"], *(look[name] for name in POINTER_FIELDS)]

    texts = {step[name] for step in seen for name in ("manifest", "ledger")}
    for (place, number, _), point in zip(places, points):
        name = f"{' '.join(order[place])}: the kill at change {number}"
        if point.keys() != POINT or any(point[moment].keys() != LOOK | {"status"} for moment in MOMENTS):
            yield f"{name} has other fields."
            continue
        killed, successor, repeated = (point[moment] for moment in MOMENTS)
        if not any(not differ(pointer(killed), pointer(look)) for look in calm[place:place + 2]):
            yield f"{name} left a pointer that no command has written."
        if any(differ(pointer(look), pointer(ends[point["phase"]])) for look in (successor, repeated)):
            yield f"{name} led to another pointer than a run without kills."
        if differ([killed["status"], successor["status"], repeated["status"]],
                  [point["status"], point["successor_ends"][-1], point["repeated_ends"][-1]]):
            yield f"{name} ended in two ways."
        if point["phase"] != "repair" and {killed["manifest"], killed["ledger"]} - texts:
            yield f"{name} left a manifest that no command has written."


# Warehouse

def ordered(name, rows):
    """Sort the rows of a table as DuckDB does, with empty values at the end."""
    return sorted(rows, key=lambda row: [(row[column] is None, row[column]) for column in COLUMNS[name]])


def reports(states):
    """Work out what each build has read, found and signed from the tables after the builds before it."""
    files, found = warehouse.project_files(), warehouse.content({name: [] for name in TABLES})
    marks = warehouse.marks(read_lines(files[PAGES]), read_lines(files[MOVES]))
    for number, ((database, first, last, full), state) in enumerate(zip(WAREHOUSE_BUILDS, states), 1):
        yield {"step": number, "build": number, "database": database, "first_load": first, "last_load": last,
               "full_refresh": full, "found": found, "exit_status": 0, "killed_before": None,
               "tests": warehouse.TESTS, "failed_tests": [], "views": ["quarantine"], **marks}
        found = warehouse.content(state)


def unbuilt(datasets):
    """Name the datasets of the dbt run that do not follow from its other rows."""
    def loose(rows):
        """Forget the order of the pages and moves in a build. DuckDB returns them as they lie there."""
        return [{**row, "pages": sorted(row["pages"]), "moves": sorted(row["moves"])} for row in rows]

    states = [{name: [row["row"] for row in datasets["states"] if (row["step"], row["table"]) == (step, name)]
               for name in TABLES} for step in range(1, len(WAREHOUSE_BUILDS) + 1)]
    if differ(loose(datasets["builds"]), loose(reports(states))):
        yield "builds"
    rows = [{"step": step, "table": name, "row": row} for step, state in enumerate(states, 1) for name in TABLES
            for row in ordered(name, state[name])]
    signed = all(row["build"] == step or step > 1 and row in states[step - 2][name]
                 for step, state in enumerate(states, 1) for name in ("dim_player", "fct_award") for row in state[name])
    if differ(datasets["states"], rows) or not signed:
        yield "states"
    if datasets.keys() - {"builds", "states"} != {*TABLES}:
        yield "the names of the tables"
    yield from (name for name in TABLES if differ(datasets.get(name), states[-1][name]))
