"""Run every command of the release program in a process of its own, change its files, kill it and read what it serves.

Original synthetic data only. This program plays the source, the scheduler, somebody who changes an artifact, and the
readers. The tables come from input/tables.jsonl, which holds what the warehouse stage has built from the same loads.
"""

import importlib
import itertools
import json
import multiprocessing
import os
import re
import resource
import shutil
import signal
import sys
import tempfile
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from workspace_io import parameters, read_rows, write_rows

PROCESSES = multiprocessing.get_context("fork")  # A child continues with the rows and the chosen kill.
TABLES = ("dim_player", "dim_date", "fct_award", "quarantine", "team_points")
FAULTS = ("missing_loads", "changed_artifact", "crash")
REFUSED, TRIES = 3, 3
WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# What Python announces before it changes the file system, and how many paths each event names.
CHANGES = {"os.mkdir": 1, "os.rename": 2, "os.remove": 1, "os.rmdir": 1, "os.link": 2, "os.symlink": 2,
           "os.truncate": 1, "os.chmod": 1, "os.chown": 1, "os.utime": 1}
NOTES = {note["window"]: note for note in read_rows("input/windows.jsonl")}
PAGES = {page["load"]: page for page in read_rows("input/raw_pages.jsonl")}
FIRST, SECOND = ({load["load"] for load in NOTES[window]["loads"]} for window in (1, 2))
LATE = SECOND - {max(SECOND)}
# The build of the warehouse that belongs to the loads which have arrived.
BUILDS = {frozenset(FIRST): 1, frozenset(FIRST | SECOND - LATE): 2, frozenset(FIRST | SECOND): 3}
REPEATED_BUILD = 4  # Window 1 again, in a warehouse that has long read window 2.


def built(step):
    tables = {name: [] for name in TABLES}
    for row in read_rows("input/tables.jsonl"):
        if row["step"] == step:
            tables[row["table"]].append(row["row"])
    return tables


def short(text):
    return re.sub(r"[0-9a-f]{64}", lambda found: found[0][:12], text)


def apart(task, *arguments):
    """Run a task in a process of its own. Return its exit status and everything that it said."""
    receive, send = PROCESSES.Pipe(duplex=False)
    child = PROCESSES.Process(target=task, args=(send.send, *arguments))
    child.start()
    send.close()  # Only the child holds this end now, so its death ends the loop below.
    said = []
    while True:
        try:
            said.append(receive.recv())
        except EOFError:
            break
    child.join()
    receive.close()
    return child.exitcode, said


def watch(say, folder, stop, half):
    """Let Python announce each change of the file system before it happens, and kill the process before one of them.

    With half, the process may still open the file. The system then ends it when half of the bytes are on the disk.
    Return a function that ends the watch.
    """
    numbers, opened = itertools.count(1), []

    def finished():
        """Tell the size of the last file, which is complete before the next change."""
        while opened:
            number, path = opened.pop()
            if os.path.isfile(path):
                say(("file system", "wrote", {"number": number, "bytes": os.path.getsize(path)}))

    def change(event, *paths):
        finished()
        number = next(numbers)
        names = [short(os.path.relpath(path, folder)) for path in paths]
        say(("file system", "change", {"number": number, "change": event, "paths": names}))
        if number == stop and half:
            signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
            resource.setrlimit(resource.RLIMIT_FSIZE, (half, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))
        elif number == stop:
            os.kill(os.getpid(), signal.SIGKILL)  # Nothing is flushed, closed or cleaned up.
        elif event == "open":
            opened.append((number, paths[0]))

    def hook(event, arguments):
        if event == "open" and isinstance(arguments[0], (str, bytes)) and (arguments[2] or 0) & WRITES:
            change("open", os.fsdecode(arguments[0]))
        elif event in CHANGES:
            change(event.removeprefix("os."), *(os.fsdecode(path) for path in arguments[:CHANGES[event]]))

    sys.addaudithook(hook)
    return lambda: change("end") if stop else finished()


def perform(say, folder, command, arguments, stop, half):
    """Load the release program and run one command. Its own words travel under its own name."""
    sys.dont_write_bytecode = True
    end = watch(say, folder, stop, half)
    release = importlib.import_module("release")
    try:
        result = getattr(release, command)(
            folder, report=lambda event, **facts: say(("release", event, facts)), **arguments)
    except release.Refused as refusal:
        say(("supervisor", "refused", {"reason": str(refusal)}))
        sys.exit(REFUSED)
    say(("result", result, {}))
    end()


def look(say, folder, switch):
    """Read what is served, as a reader does who knows only the pointer and the place of the tables."""
    store, pointer, problem, tables = Path(folder), {}, None, {}
    try:
        pointer = json.loads((store / "served" / "current.json").read_bytes())
    except FileNotFoundError:
        pass
    except ValueError:
        problem = "The pointer cannot be read."
    place = store / "served" if switch == "copy" else store / "artifacts" / pointer.get("digest", "none")
    for name in TABLES:
        if (place / f"{name}.jsonl").is_file():
            tables[name] = (place / f"{name}.jsonl").read_bytes()
    files = {name: sha256(body).hexdigest() for name, body in tables.items()}
    content = sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    say({"content": content, "files": files, "problem": problem,
         **{name: pointer.get(name) for name in ("release", "window", "digest", "previous", "withdrew")}})
    # An empty table is not the same as no table, so it is listed once without a row.
    say([{"content": content, "table": name, "row": row} for name, body in tables.items()
         for row in [readable(line) for line in body.splitlines()] or [None]])


def readable(line):
    try:
        return json.loads(line)
    except ValueError:
        return {"unreadable": line.decode("ascii", "replace")}  # A write was cut off here.


class Store:
    """One folder with everything that the release program keeps, and the notes about what happened to it."""

    contents = {}  # the rows of everything that a reader has ever seen

    def __init__(self, folder, case=None):
        self.folder, self.facts = str(Path(folder).resolve()), {"case": case} if case else {}
        self.timeline, self.seen, self.step, self.phase = [], [], 0, None

    def note(self, actor, event, **facts):
        self.timeline.append({**self.facts, "step": self.step, "phase": self.phase,
                              "actor": actor, "event": event, **facts})

    def look(self):
        status, said = apart(look, self.folder, parameters["switch"])
        if status:
            raise RuntimeError("The reader could not do its work.")
        seen, rows = said
        self.contents.setdefault(seen["content"], rows)
        return seen

    def run(self, command, stop=None, half=None, **arguments):
        """Run one command, then let a reader look. Return the exit status and what the command returned."""
        self.step += 1
        self.note("supervisor", "started", command=command)
        status, said = apart(perform, self.folder, command, arguments, stop, half)
        result = None
        for actor, event, facts in said:
            if actor == "result":
                result = event
            else:
                self.note(actor, event, **facts)
        self.note("supervisor", "ended", command=command, status=status)
        self.seen.append({**self.facts, "step": self.step, "phase": self.phase, "command": command, "status": status,
                          **self.look()})
        return status, result

    def changes(self):
        """List what the last command changed."""
        return [entry for entry in self.timeline if entry["step"] == self.step
                and (entry["actor"], entry["event"]) == ("file system", "change")]

    def tree(self):
        return sorted(short(path.relative_to(self.folder).as_posix()) for path in Path(self.folder).rglob("*"))

    @contextmanager
    def copy(self):
        """Try something in a copy. What happens there is noted only there."""
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder).resolve() / "store"
            shutil.copytree(self.folder, place)
            copied = Store(place)
            copied.phase = self.phase
            yield copied

    # The commands with their arguments

    def prepare(self, window, loads, cut=None, **kill):
        arrived = [PAGES[load] for load in sorted(loads)]
        if cut:
            arrived = [{**page, "body": page["body"][:-1]} if page["load"] == cut else page for page in arrived]
        return self.run("prepare", note=NOTES[window], arrived=arrived, tables=built(BUILDS[frozenset(loads)]),
                        window_check=parameters["window_check"], **kill)

    def publish(self, artifact, **kill):
        return self.run("publish", artifact=artifact, artifact_check=parameters["artifact_check"],
                        switch=parameters["switch"], **kill)

    def restore(self, withdraw, **kill):
        return self.run("restore", withdraw=withdraw, tables=built(REPEATED_BUILD), restore=parameters["restore"],
                        artifact_check=parameters["artifact_check"], switch=parameters["switch"], **kill)

    def release(self, window, loads, cut=None):
        status, artifact = self.prepare(window, loads, cut)
        if status == 0:
            self.publish(artifact)
        return artifact

    def middle_of_switch(self, artifact):
        """Rehearse the switch in a copy. Return the number of the change in the middle of those to the served files."""
        with self.copy() as rehearsal:
            rehearsal.publish(artifact)
            served = [entry["number"] for entry in rehearsal.changes()
                      if any(path.split("/")[0] == "served" for path in entry["paths"])]
        return served[len(served) // 2] if served else None

    def tamper(self, artifact):
        """Change the points of one award, and write a fitting manifest beside it."""
        folder = Path(self.folder, "artifacts", artifact)
        rows = [json.loads(line) for line in (folder / "fct_award.jsonl").read_bytes().splitlines()]
        rows[0]["points"] += 1
        body = b"".join(json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n" for row in rows)
        manifest = json.loads((folder / "manifest.json").read_bytes())
        manifest["files"]["fct_award.jsonl"]["sha256"] = sha256(body).hexdigest()
        (folder / "fct_award.jsonl").write_bytes(body)
        (folder / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, separators=(",", ":")))
        self.note("somebody", "changed", artifact=artifact[:12], file="fct_award.jsonl", award=rows[0]["event_id"],
                  points=rows[0]["points"])


def story(run, faults):
    """Release window 1, then window 2 with its faults, and withdraw window 2. Repeat each finished command."""
    run.phase = "window_1"
    run.note("source", "closed", window=1, loads=sorted(FIRST))
    first = run.release(1, FIRST)
    run.phase = "window_1_again"
    run.release(1, FIRST)
    if faults["missing_loads"] or parameters["changed_load"]:
        run.phase = "window_2_early"
        here = SECOND - LATE if faults["missing_loads"] else SECOND
        run.note("source", "closed", window=2, loads=sorted(SECOND))
        run.note("source", "arrived", loads=sorted(here))
        run.release(2, FIRST | here, cut=None if faults["missing_loads"] else sorted(LATE)[1])
    run.phase = "window_2"
    run.note("source", "arrived", loads=sorted(LATE if faults["missing_loads"] else SECOND))
    if not faults["missing_loads"] and not parameters["changed_load"]:
        run.note("source", "closed", window=2, loads=sorted(SECOND))
    second = release_with_faults(run, faults)
    if second:
        run.phase = "window_2_again"
        run.publish(second)
    if parameters["changed_previous"]:
        run.tamper(first)
    current = run.seen[-1]["release"]
    for run.phase in ("restore", "restore_again"):
        run.restore(current)


def release_with_faults(run, faults):
    """Try until window 2 is released. The first approved artifact is changed, and the first real switch is killed."""
    change, crash = faults["changed_artifact"], faults["crash"]
    for _ in range(TRIES):
        status, artifact = run.prepare(2, FIRST | SECOND)
        if status:
            return None
        if change:
            run.tamper(artifact)
            change = False
        stop = run.middle_of_switch(artifact) if crash else None
        status, _ = run.publish(artifact, stop=stop)
        if stop:
            if status != -signal.SIGKILL:
                raise RuntimeError(f"The release did not die before its change {stop}.")
            crash = False
            status, _ = run.publish(artifact)  # The scheduler starts the killed command again.
        if status == 0:
            return artifact
    return None


def every_fault():
    for case, values in enumerate(itertools.product((False, True), repeat=len(FAULTS)), 1):
        faults = dict(zip(FAULTS, values))
        with tempfile.TemporaryDirectory() as folder:
            run = Store(folder, case)
            story(run, faults)
            yield run


def go_on(run, phase, command, artifact, **kill):
    """Run one command of a phase. Return its status and the artifact."""
    run.phase = phase
    if command == "prepare":
        status, found = run.prepare(*{"window_1": (1, FIRST), "window_2": (2, FIRST | SECOND)}[phase], **kill)
        return status, found or artifact
    if command == "publish":
        return run.publish(artifact, **kill)[0], artifact
    return run.restore(2, **kill)[0], artifact


def crash_map(calm):
    """Kill each command before each of its changes, once in the middle of each file, and once at its very end.

    A successor then repeats the command and finishes the phase. After that, the phase is repeated once more.
    """
    phases = {"window_1": ("prepare", "publish"), "window_2": ("prepare", "publish"), "restore": ("restore",)}
    artifact = None
    for phase, commands in phases.items():
        with tempfile.TemporaryDirectory() as folder:
            starts = []
            for number, command in enumerate(commands):
                begin = Path(folder, str(number))
                shutil.copytree(calm.folder, begin)
                status, following = go_on(calm, phase, command, artifact)
                if status:
                    raise RuntimeError(f"Without a kill, {command} ended with status {status}.")
                sizes = {entry["number"]: entry["bytes"] for entry in calm.timeline
                         if entry["step"] == calm.step and (entry["actor"], entry["event"]) == ("file system", "wrote")}
                changes = calm.changes()
                points = [(entry["number"], half, entry["change"], entry["paths"]) for entry in changes
                          for half in (None, sizes.get(entry["number"], 0) // 2) if half != 0]
                points.append((len(changes) + 1, None, "end", []))
                starts.append((begin, command, commands[number:], artifact, points))
                artifact = following
            finished = calm.tree()
            for begin, command, rest, known, points in starts:
                for number, half, change, paths in points:
                    yield {"phase": phase, "command": command, "number": number, "half": half, "change": change,
                           "paths": paths, **kill_once(begin, phase, rest, known, number, half, finished)}


def kill_once(begin, phase, rest, artifact, number, half, finished):
    before = Store(begin).tree()
    with Store(begin).copy() as run:
        status, _ = go_on(run, phase, rest[0], artifact, stop=number, half=half)
        killed, last = run.seen[-1], run.changes()[-1]
        left = [name for name in run.tree() if name not in before and name not in finished]
        written = [path.stat().st_size for path in Path(run.folder).rglob("*")
                   if half and short(path.relative_to(run.folder).as_posix()) in last["paths"]]
        for command in rest:
            _, artifact = go_on(run, phase, command, artifact)
        after, tree, changes = run.seen[-1], run.tree(), 0
        for command in rest:
            go_on(run, phase, command, artifact)
            changes += len(run.changes())
        return {"status": status, "killed_before": [last["change"], last["paths"]], "bytes": sum(written),
                "killed": facts(killed), "left": left, "successor": facts(after),
                "leftovers": sorted(set(tree) ^ set(finished)), "repeated": facts(run.seen[-1]),
                "repeated_changes": changes}


def facts(seen):
    return {name: seen[name] for name in ("status", "content", "release", "window", "problem")}


def main():
    mode, points = parameters["mode"], None
    if mode == "every_fault":
        runs = list(every_fault())
    else:
        with tempfile.TemporaryDirectory() as folder:
            runs = [Store(folder)]
            if mode == "crash_map":
                points = list(crash_map(runs[0]))
            else:
                story(runs[0], {name: parameters[name] for name in FAULTS})
    write_rows("timeline/part-00000.jsonl", (entry for run in runs for entry in run.timeline))
    write_rows("seen/part-00000.jsonl", (seen for run in runs for seen in run.seen))
    write_rows("contents/part-00000.jsonl", (row for rows in Store.contents.values() for row in rows))
    if points is not None:
        write_rows("crash_map/part-00000.jsonl", points)


if __name__ == "__main__":
    main()
