"""Run every command of the release program in a process of its own, change its files, kill it and read what it serves.

Original synthetic data only. This program plays the source, the scheduler, somebody who changes an artifact, and the
readers. The tables come from input/tables.jsonl, which holds what the warehouse stage has built from the same loads.
"""

import errno
import fcntl
import functools
import gc
import itertools
import json
import multiprocessing
import os
import re
import resource
import shutil
import signal
import stat
import sys
import tempfile
import types
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from workspace_io import parameters, read_rows, write_rows

PROCESSES = multiprocessing.get_context("fork")  # A child continues with the rows and the chosen kill.
TABLES = ("dim_player", "dim_date", "fct_award", "quarantine", "team_points")
FAULTS = ("missing_loads", "changed_artifact", "crash")
# What somebody changes in an artifact, one after another, and the name of what has changed: each table without its
# manifest, the manifest alone, each file that gets lost, something additional, the ledger, the ledger together with a
# changed table that fits it, each table together with a fitting manifest, the same rows in other bytes, and a folder or
# a link in the place of a file or of the whole artifact. If packaging leaves something additional as it is, the next
# refusal names it as well.
FILES = [f"{name}.jsonl" for name in TABLES]
DAMAGES = [*zip(TABLES, FILES), ("manifest", "manifest.json"), *(("lost", file) for file in (*FILES, "manifest.json")),
           ("folder", "notes"), ("additional", "unknown.txt"), ("lost", "ledger"), ("ledger", "ledger"),
           ("edited", "ledger"), *(("fitting", file) for file in FILES), ("crlf", "fct_award.jsonl"),
           ("unended", "dim_player.jsonl"), ("reordered", "team_points.jsonl"), ("spaced", "dim_date.jsonl"),
           ("empty line", "quarantine.jsonl"), ("rewritten", "manifest.json"), ("rewritten", "ledger"),
           *((kind, "artifact") for kind in ("lost", "file", "dead link", "link")), ("folder", "team_points.jsonl"),
           ("link", "dim_date.jsonl"), ("link", "ledger")]
# Changes that hardly show: other bytes in the same file, which keeps its size, its mode and its times, the rows in
# another order, a row that is there twice, a byte that is no text, a mark before the first row, a table together with a
# fitting manifest, and a link to another artifact in the place of this one or inside it. The first one comes before any
# repair, because a repaired file shares its space with no other file.
HIDDEN = [("in place", "dim_date.jsonl"), ("shuffled", "fct_award.jsonl"), ("repeated", "fct_award.jsonl"),
          ("stray", "fct_award.jsonl"), ("marked", "dim_player.jsonl"), ("fitting", "fct_award.jsonl"),
          ("other link", "artifact"), ("other link", "notes")]
# What is wrong with a release that readers see. Somebody must still be able to leave it.
LEFT = [("lost", "ledger"), ("ledger", "ledger"), ("lost", "artifact"), ("manifest", "manifest.json"),
        ("cut", "fct_award.jsonl")]
# What somebody does to the pointer. A changed field keeps the old seal. Without a field, the seal fits the others.
FIELDS = ("release", "window", "digest", "previous", "withdrew")
PLACES = ("lost", "folder", "link", "dead link")  # what somebody does to a place, whatever the file there says
POINTER_DAMAGES = [*((kind, None) for kind in ("null", "empty", "cut", *PLACES[1:])),
                   *(("missing", name) for name in (*FIELDS, "seal")), *(("changed", name) for name in FIELDS)]


def turned(body):
    """Write the keys of each row in the opposite order."""
    rows = [dict(reversed(json.loads(line).items())) for line in body.splitlines()]
    return b"".join(json.dumps(row, separators=(",", ":")).encode() + b"\n" for row in rows)


# Other bytes that say the same, or that a careless reader takes for the same.
BYTES = {"crlf": lambda body: body.replace(b"\n", b"\r\n"), "unended": lambda body: body[:-1], "reordered": turned,
         "spaced": lambda body: body.replace(b",", b", ", 1), "empty line": lambda body: body + b"\n",
         "rewritten": lambda body: body + b" ",  # It is still the same JSON.
         "shuffled": lambda body: b"".join(body.splitlines(True)[::-1]),
         "repeated": lambda body: body.splitlines(True)[0] + body,
         "stray": lambda body: body.replace(b'":', b'"\xff:', 1), "marked": lambda body: b"\xef\xbb\xbf" + body}


def with_total(tables, awards, points):
    """Add to the first total."""
    first, *others = tables["team_points"]
    return {"team_points": [{**first, "awards": first["awards"] + awards, "points": first["points"] + points}, *others]}


# Tables that contradict each other, so the tests must not approve them.
CONTRADICTIONS = {
    "an award twice": lambda tables: {"fct_award": [tables["fct_award"][0], *tables["fct_award"]]},
    "an award twice, also in its total": lambda tables: {
        "fct_award": [*tables["fct_award"], tables["fct_award"][0]],
        **with_total(tables, 1, tables["fct_award"][0]["points"])},
    "an event twice with other points, also in its total": lambda tables: {
        "fct_award": [*tables["fct_award"], {**tables["fct_award"][0], "points": 1}], **with_total(tables, 1, 1)},
    "no player": lambda tables: {"dim_player": []},
    "an award without its player": lambda tables: {"dim_player": [
        row for row in tables["dim_player"] if row["player_key"] != tables["fct_award"][0]["player_key"]]},
    "no total": lambda tables: {"team_points": []},
    "other points": lambda tables: with_total(tables, 0, 1),
    "another number of awards": lambda tables: with_total(tables, 1, 0)}
REFUSED, TRIES = 3, 3
WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# What Python announces before it changes the file system, and how many paths each event names. Nobody reads the times
# of a file, so a program may set them.
CHANGES = {"os.mkdir": 1, "os.rename": 2, "os.remove": 1, "os.rmdir": 1, "os.link": 2, "os.symlink": 2,
           "os.truncate": 1, "os.chmod": 1, "os.chown": 1}
KEEPS_OPEN = {"truncate", "chmod", "chown"}  # The program may go on with the file that it is writing.
MOVES = ("rename", "link")
REPAIRS = ("damaged_", "hidden_", "left_", "repair")  # the phases in which packaging repairs an artifact
OWN = ("case", "step", "phase", "actor", "event")  # what only the supervisor says about an entry of the timeline
NOTES = {note["window"]: note for note in read_rows("input/windows.jsonl")}
PAGES = {page["load"]: page for page in read_rows("input/raw_pages.jsonl")}
FIRST, SECOND = ({load["load"] for load in NOTES[window]["loads"]} for window in (1, 2))
LATE = SECOND - {max(SECOND)}
# The build of the warehouse that belongs to the loads which have arrived.
BUILDS = {frozenset(FIRST): 1, frozenset(FIRST | SECOND - LATE): 2, frozenset(FIRST | SECOND): 3}
# How a load can arrive, for each load of a window: all combinations, and each load alone without its last byte.
KINDS = ("whole", "missing", "edited")
TRIALS = [*itertools.product(KINDS, repeat=4),
          *(tuple("cut" if place == cut else "whole" for place in range(4)) for cut in range(4))][1:]
LATE_TRIALS = [trial for trial in TRIALS if trial.count("whole") == 3 and "cut" not in trial]
REPEATED_BUILD = 4  # Window 1 again, in a warehouse that has long read window 2.


@functools.cache
def built(step):
    """Return the tables after a build of the warehouse. Nobody may change them."""
    tables = {name: [] for name in TABLES}
    for row in read_rows("input/tables.jsonl"):
        if row["step"] == step:
            tables[row["table"]].append(row["row"])
    return tables


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def page(load, kind="whole"):
    """Return a page as it arrives. An edited page has as many bytes as before, but other points."""
    body = PAGES[load]["body"]
    if kind == "cut":
        body = body[:-1]
    elif kind == "edited":
        body = re.sub(r'("points":\d*)(\d)', lambda found: f"{found[1]}{(int(found[2]) + 1) % 10}", body, count=1)
    return {**PAGES[load], "body": body}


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


def path_of(target):
    """Return the path that Python announces. A program may also name an open file by its number."""
    if not isinstance(target, int):
        return os.fsdecode(target)
    try:
        return os.readlink(f"/proc/self/fd/{target}")
    except OSError:  # macOS
        return os.fsdecode(fcntl.fcntl(target, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0"))


def put(path, body):
    """Put a new file in the place of an old one. The old one may be read-only, a link or a folder."""
    clear(path)
    path.write_bytes(body)


def clear(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def size_of(path):
    """Tell how many bytes of a file, or of all files in a folder, are on the disk."""
    if not os.path.isdir(path):
        return os.lstat(path).st_size if os.path.lexists(path) else 0
    return sum(os.lstat(os.path.join(folder, file)).st_size for folder, _, files in os.walk(path) for file in files)


def watch(say, folder, stop, half):
    """Let Python announce each change of the file system before it happens, and kill the process before one of them.

    With half, the process may still open the file. The system then ends it when half of the bytes are on the disk.
    In an error map, nobody kills the process. The change or the write fails instead, as on a full disk.
    Return a function that ends the watch.
    """
    numbers, opened, fails = itertools.count(1), [], parameters["mode"] == "error_map"

    def finished():
        """Tell the size of the last file, which is complete before the next change."""
        while opened:
            number, path = opened.pop()
            if os.path.isfile(path):
                say(("file system", "wrote", {"number": number, "bytes": os.path.getsize(path)}))

    def change(event, *paths):
        if event not in KEEPS_OPEN:
            finished()
        number, facts = next(numbers), {}
        if event in MOVES:
            facts["bytes"] = size_of(paths[0])  # What is still in a buffer now dies with the process.
        names = [short(os.path.relpath(path, folder)) for path in paths]
        say(("file system", "change", {"number": number, "change": event, "paths": names, **facts}))
        if number == stop and half:
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN if fails else signal.SIG_DFL)
            resource.setrlimit(resource.RLIMIT_FSIZE, (half, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))
        elif number == stop and fails:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        elif number == stop:
            os.kill(os.getpid(), signal.SIGKILL)  # Nothing is flushed, closed or cleaned up.
        elif event == "open":
            opened.append((number, paths[0]))

    def idle(event, path, mode):
        """Python also announces what changes nothing.

        That is a folder that is there already, a file that is long gone, or the mode that a file already has.
        """
        if event == "os.mkdir":
            return os.path.isdir(path)
        if event == "os.chmod":
            return os.path.exists(path) and stat.S_IMODE(os.stat(path).st_mode) == stat.S_IMODE(mode)
        return event in ("os.remove", "os.rmdir") and not os.path.lexists(path)

    def hook(event, arguments):
        if event == "open" and isinstance(arguments[0], (str, bytes)) and (arguments[2] or 0) & WRITES:
            if not os.path.isdir(arguments[0]):  # The module tempfile names the folder before the new file in it.
                change("open", os.fsdecode(arguments[0]))
        elif event in CHANGES:
            paths = [*map(path_of, arguments[:CHANGES[event]])]
            if not idle(event, paths[0], arguments[1] if event == "os.chmod" else None):
                change(event.removeprefix("os."), *paths)

    sys.addaudithook(hook)
    return lambda: change("end") if stop else finished()


@functools.cache
def program():
    """Read the release program once for all processes. Python compiles it here, and nothing of it runs yet."""
    text = Path("release.py").read_text(encoding="utf-8")
    try:
        return compile(text, "release.py", "exec")
    except (SyntaxError, ValueError):
        return text  # The process that runs it shows the mistake.


def perform(say, folder, command, arguments, stop, half):
    """Load the release program and run one command. Its own words travel under its own name, whatever they are."""
    def report(event, /, **facts):
        say(("release", str(event), json.loads(json.dumps(facts, default=str), parse_constant=str)))

    end = watch(say, folder, stop, half)
    release = sys.modules["release"] = types.ModuleType("release")
    exec(program(), vars(release))
    try:
        result = getattr(release, command)(folder, report=report, **arguments)
        say(("result", result, {}))
        end()
    except release.Refused as refusal:
        say(("supervisor", "refused", {"reason": str(refusal), "names": list(refusal.names)}))
        sys.exit(REFUSED)
    except OSError:
        if parameters["mode"] != "error_map":
            raise
        sys.exit(1)  # The program has reported the failed change, so nobody needs its traceback.


@functools.cache
def reader():
    """Start the process of the readers, before any release program is loaded. It ends together with this one."""
    here, there = PROCESSES.Pipe()
    PROCESSES.Process(target=serve, args=(there,), daemon=True).start()
    there.close()  # Only the readers hold this end now, so their death ends the wait for an answer.
    return here


def serve(requests):
    while True:
        said = []
        look(said.append, *requests.recv())
        requests.send(said)


def ask_reader(*question):
    try:
        reader().send(question)
        return reader().recv()
    except (EOFError, OSError):
        raise RuntimeError("The reader could not do its work.") from None


def look(say, folder, switch):
    """Read what is served, as a reader does who knows only the pointer and the place of the tables."""
    store, problem, tables, texts = Path(folder), None, {}, {}

    def text_of(path):
        """Keep a file as it is, byte for byte. Return its digest, or None if it is not there."""
        if not path.is_file():
            return None
        body = path.read_bytes()
        texts[sha256(body).hexdigest()] = body.decode("latin-1")
        return sha256(body).hexdigest()

    current = text_of(store / "served" / "current.json")
    try:
        pointer = json.loads(texts[current]) if current else {}
    except (ValueError, RecursionError):
        pointer = None
    if not isinstance(pointer, dict) or not isinstance(pointer.get("digest", ""), str):
        pointer, problem = {}, "The pointer cannot be read."
    artifact = pointer.get("digest", "none")
    place = store / "served" if switch == "copy" else store / "artifacts" / artifact
    for name in TABLES:
        if (place / f"{name}.jsonl").is_file():
            tables[name] = (place / f"{name}.jsonl").read_bytes()
    files = {name: sha256(body).hexdigest() for name, body in tables.items()}
    content = sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    # The number of lines tells an empty table from one that is not there.
    say({"content": content, "files": files, "lines": {name: len(body.splitlines()) for name, body in tables.items()},
         "problem": problem, "pointer": current,
         "manifest": text_of(store / "artifacts" / artifact / "manifest.json"),
         "ledger": text_of(store / "approved" / f"{artifact}.json"),
         **{name: pointer.get(name) for name in (*FIELDS, "seal")}})
    say([{"content": content, "table": name, **readable(line)}
         for name, body in tables.items() for line in body.splitlines(keepends=True)])
    say(texts)


def readable(line):
    """Return what a line says, whatever that is. The host decides whether it is a row.

    If the row is not written as this stage writes it, add the text of the line with its end. So every byte is known.
    """
    def refuse(name):
        raise ValueError(f"{name} is not JSON.")

    try:
        row = json.loads(line.decode(), parse_constant=refuse)  # Bytes alone would let JSON guess their encoding.
    except (ValueError, RecursionError):  # A write was cut off here, for example.
        row = {"unreadable": line.splitlines()[0].decode("ascii", "backslashreplace")}
    return {"row": row, **({} if canonical(row) + b"\n" == line else {"text": line.decode("latin-1")})}


def copy_folder(old, new):
    """Copy the files with their modes. Their times do not matter here."""
    shutil.copytree(old, new, copy_function=shutil.copy)


class Store:
    """One folder with everything that the release program keeps, and the notes about what happened to it."""

    contents, texts = {}, {}  # the rows, pointers and manifests that a reader has ever seen

    def __init__(self, folder, case=None):
        self.folder, self.facts = str(Path(folder).resolve()), {"case": case} if case else {}
        self.timeline, self.seen, self.step, self.phase = [], [], 0, None

    def note(self, actor, event, /, **facts):
        """Add an entry to the timeline. The program may use any word, but not in the place of the supervisor's own."""
        self.timeline.append({**self.facts, "step": self.step, "phase": self.phase, "actor": actor, "event": event,
                              **{name: value for name, value in facts.items() if name not in OWN}})

    def look(self):
        seen, rows, texts = ask_reader(self.folder, parameters["switch"])
        self.texts.update(texts)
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
        return sorted(short(str(path)[len(self.folder) + 1:]) for path in Path(self.folder).rglob("*"))

    @contextmanager
    def copy(self):
        """Try something in a copy. What happens there is noted only there."""
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder).resolve() / "store"
            copy_folder(self.folder, place)
            copied = Store(place)
            copied.phase = self.phase
            yield copied

    # The commands with their arguments

    def prepare(self, window, loads, kinds=None, tables=None, **kill):
        """Close a window. The last load arrives first.

        In a repeat and in a repair, the loads, the rows and their columns come in another order.
        """
        again = self.phase.endswith("_again") or self.phase.startswith(REPAIRS)
        arrived = [page(load, (kinds or {}).get(load, "whole")) for load in sorted(loads, reverse=not again)]
        tables = tables or built(BUILDS[frozenset(loads)])
        if again:
            tables = {name: [dict(reversed(row.items())) for row in rows[::-1]] for name, rows in tables.items()}
        return self.run("prepare", note=NOTES[window], arrived=arrived, window_check=parameters["window_check"],
                        tables=tables, **kill)

    def publish(self, artifact, after, **kill):
        return self.run("publish", artifact=artifact, after=after, artifact_check=parameters["artifact_check"],
                        switch=parameters["switch"], **kill)

    def restore(self, withdraw, **kill):
        return self.run("restore", withdraw=withdraw, tables=built(REPEATED_BUILD), restore=parameters["restore"],
                        artifact_check=parameters["artifact_check"], switch=parameters["switch"], **kill)

    def release(self, window, loads, after, kinds=None):
        status, artifact = self.prepare(window, loads, kinds)
        if status == 0:
            self.publish(artifact, after)
        return artifact

    def middle_of_switch(self, artifact, after):
        """Rehearse the switch in a copy. Return the number of the change in the middle of those to the served files."""
        with self.copy() as rehearsal:
            rehearsal.publish(artifact, after)
            served = [entry["number"] for entry in rehearsal.changes() if entry["change"] not in KEEPS_OPEN
                      and any(path.split("/")[0] == "served" for path in entry["paths"])]
        return served[len(served) // 2] if served else None

    def is_whole(self, artifact):
        """Tell whether each file still says what the name of the artifact stands for."""
        folder = Path(self.folder, "artifacts", artifact)
        try:
            manifest = (folder / "manifest.json").read_bytes()
            return sha256(manifest).hexdigest() == artifact and all(
                sha256((folder / file).read_bytes()).hexdigest() == facts["sha256"]
                for file, facts in json.loads(manifest)["files"].items())
        except (OSError, ValueError, LookupError, TypeError):  # A file is lost, or an odd manifest names no files.
            return False

    def tamper(self, artifact, file="fct_award.jsonl", ledger=False):
        """Change one row of a table, and write a fitting manifest beside it or into the ledger.

        An award gets another point.
        """
        folder, facts = Path(self.folder, "artifacts", artifact), {}
        rows = [json.loads(line) for line in (folder / file).read_bytes().splitlines()] or [{}]
        if file == "fct_award.jsonl":
            rows[0]["points"] += 1
            facts = {"award": rows[0]["event_id"], "points": rows[0]["points"]}
        else:
            rows[0]["changed"] = True
        body = b"".join(canonical(row) + b"\n" for row in rows)
        manifest = json.loads((folder / "manifest.json").read_bytes())
        manifest["files"][file] = {"sha256": sha256(body).hexdigest(), "rows": len(rows)}
        put(folder / file, body)
        if ledger:
            put(Path(self.folder, "approved", f"{artifact}.json"), canonical(manifest))
        else:
            put(folder / "manifest.json", canonical(manifest))
        self.note("somebody", "changed", kind="edited" if ledger else "fitting", artifact=artifact[:12],
                  file="ledger" if ledger else file, **facts)

    def damage(self, artifact, kind, file):
        """Change one thing, and leave everything beside it alone."""
        if kind == "fitting":
            return self.tamper(artifact, file)
        if kind == "edited":
            return self.tamper(artifact, ledger=True)
        folder = Path(self.folder, "artifacts", artifact)
        ledger = Path(self.folder, "approved", f"{artifact}.json")
        path = {"artifact": folder, "ledger": ledger}.get(file, folder / file)
        body = path.read_bytes() if path.is_file() else b""
        if kind in PLACES:
            self.misplace(path, kind)
        elif kind in BYTES:
            put(path, BYTES[kind](body))
        elif kind == "in place":  # Some tools copy a file together with its times, and an equal size hides the rest.
            facts = path.stat()
            path.chmod(0o600)
            with open(path, "r+b") as old:
                old.write(body.replace(b"2026", b"2062", 1))
            path.chmod(stat.S_IMODE(facts.st_mode))
            os.utime(path, ns=(facts.st_atime_ns, facts.st_mtime_ns))
        elif kind == "other link":  # Somebody went back by hand.
            other = next((place for place in sorted(folder.parent.iterdir()) if place != folder), folder)
            clear(path)
            path.symlink_to(other)
        elif kind in TABLES:
            first, *others = body.splitlines() or [b"{}"]
            put(path, b"".join(
                line + b"\n" for line in (canonical({**json.loads(first), "changed": True}), *others)))
        else:
            put(path, body[:50] + b"\xff")  # No text ends like this.
        self.note("somebody", "changed", kind=kind, artifact=artifact[:12], file=file)

    def misplace(self, path, kind):
        """Take away what is there, or put a folder or a link in its place. A link may lead to the old bytes."""
        aside = Path(self.folder, "aside", str(self.step))  # A program may have left an older link as it was.
        aside.parent.mkdir(exist_ok=True)
        if kind == "link" and path.exists():
            path.rename(aside)
        clear(path)
        if kind == "folder":
            path.mkdir()
            (path / "notes.txt").write_text("x")  # An empty one is easier to remove.
        elif kind != "lost":
            path.symlink_to(aside)

    @contextmanager
    def damaged_pointer(self, kind, field):
        """Damage the pointer for the length of one command, and put the old bytes back."""
        path = Path(self.folder, "served", "current.json")
        old = path.read_bytes()
        pointer = json.loads(old)
        if kind == "missing":
            facts = {name: value for name, value in pointer.items() if name not in (field, "seal")}
            new = canonical(facts if field == "seal" else {**facts, "seal": sha256(canonical(facts)).hexdigest()})
        elif kind == "changed":
            itself = {name: pointer.get(name) for name in ("release", "window", "digest")}
            new = canonical({**pointer, field: {
                "release": pointer["release"] + 1, "window": 3 - pointer["window"], "digest": "0" * 64,
                "previous": itself, "withdrew": None if pointer.get("withdrew") else pointer["release"]}[field]})
        else:
            new = {"null": b"null", "empty": b"", "cut": old[:len(old) // 2] + b"\xff"}.get(kind)
        if new is None:
            self.misplace(path, kind)
        else:
            put(path, new)
        self.note("somebody", "changed", kind=kind, file="pointer", field=field)
        yield
        put(path, old)
        self.note("somebody", "put back", file="pointer")


def story(run, faults):
    """Release window 1, then window 2 with its faults, and withdraw window 2. Repeat each finished command."""
    run.phase = "window_1"
    run.note("source", "closed", window=1, loads=sorted(FIRST))
    first = run.release(1, FIRST, after=None)
    run.phase = "window_1_again"
    run.release(1, FIRST, after=None)
    if faults["missing_loads"] or parameters["changed_load"]:
        run.phase = "window_2_early"
        here = SECOND - LATE if faults["missing_loads"] else SECOND
        run.note("source", "closed", window=2, loads=sorted(SECOND))
        run.note("source", "arrived", loads=sorted(here))
        run.release(2, FIRST | here, after=1, kinds=None if faults["missing_loads"] else {sorted(LATE)[1]: "cut"})
    run.phase = "window_2"
    run.note("source", "arrived", loads=sorted(LATE if faults["missing_loads"] else SECOND))
    if not faults["missing_loads"] and not parameters["changed_load"]:
        run.note("source", "closed", window=2, loads=sorted(SECOND))
    after = run.seen[-1]["release"]  # The scheduler notes the number once, also for every repeat.
    second = release_with_faults(run, faults, after)
    if second:
        run.phase = "window_2_again"
        run.publish(second, after)
    if parameters["changed_previous"]:
        run.tamper(first)
    current = run.seen[-1]["release"]
    for run.phase in ("restore", "restore_again"):
        run.restore(current)


def release_with_faults(run, faults, after):
    """Try until window 2 is released. The first approved artifact is changed, and the first real switch is killed."""
    change, crash = faults["changed_artifact"], faults["crash"]
    for _ in range(TRIES):
        status, artifact = run.prepare(2, FIRST | SECOND)
        if status:
            return None
        if change:
            run.tamper(artifact)
            change = False
        stop = run.middle_of_switch(artifact, after) if crash else None
        status, _ = run.publish(artifact, after, stop=stop)
        if stop:
            if status != -signal.SIGKILL:
                raise RuntimeError(f"The release did not die before its change {stop}.")
            crash = False
            status, _ = run.publish(artifact, after)  # The scheduler starts the killed command again.
        if status == 0:
            return artifact
    return None


def contradictions(run, phase, window, loads):
    """Package tables that contradict each other. Try each set twice, because a scheduler repeats what was refused."""
    run.phase = phase
    for name, change in CONTRADICTIONS.items():
        tables = built(BUILDS[frozenset(loads)])
        run.note("somebody", "contradicted", kind=name)
        for _ in range(2):
            run.prepare(window, loads, tables={**tables, **change(tables)})


def damages(run, phase, artifact, command, prepare, kinds=DAMAGES, tries=1):
    """After each change, try the command, and package the artifact again."""
    run.phase = phase
    for kind, file in kinds:
        if not run.is_whole(artifact):
            return  # The program could not repair it, so nobody can tell what the next change does.
        run.damage(artifact, kind, file)
        for _ in range(tries):
            command()
        run.prepare(*prepare)


def pointers(run, phase, *commands):
    """Try each command with each damaged pointer."""
    run.phase = phase
    for kind, field in POINTER_DAMAGES:
        for command in commands:
            with run.damaged_pointer(kind, field):
                command()


def wrong_numbers(run, phase, artifact, after, withdraw):
    """Name releases that are not the current one, also some that have never been there."""
    run.phase = phase
    for command, numbers in ((functools.partial(run.publish, artifact), after), (run.restore, withdraw)):
        for number in numbers:
            run.note("scheduler", "named", release=number)
            command(number)


def once(run, phase, command, *arguments):
    run.phase = phase
    command(*arguments)


OLD, NEW = (1, FIRST), (2, FIRST | SECOND)


def every_damage(run):
    """Damage artifacts and the pointer in many ways before and while they are served, and before a restore.

    Also package a window without awards, and name wrong releases.
    """
    empty = {**built(BUILDS[frozenset(FIRST)]), "fct_award": [], "team_points": []}
    run.phase = "no_awards"
    _, unused = run.prepare(*OLD, tables=empty)
    run.phase = "window_1_prepared"
    _, first = run.prepare(*OLD)
    if first:
        wrong_numbers(run, "wrong_first", first, (0, 1, 9), (None, 0, 1))
    run.phase = "window_1"
    first = run.release(*OLD, after=None)
    run.phase = "window_2_prepared"
    _, second = run.prepare(*NEW)
    if not (first and second and unused and run.seen[-1]["release"]):
        return
    damages(run, "damaged_next", second, lambda: run.publish(second, after=1), NEW)
    pointers(run, "pointer_next", lambda: run.publish(second, after=1), lambda: run.publish(second, after=None))
    wrong_numbers(run, "wrong_next", second, (None, 0, 2, 9), (None, 0, 1, 2, 9))
    once(run, "window_2", run.publish, second, 1)
    damages(run, "damaged_current", second, lambda: run.publish(second, after=1), NEW)
    pointers(run, "pointer_current", lambda: run.publish(second, after=1), lambda: run.restore(2))
    wrong_numbers(run, "wrong_current", first, (None, 1, 3, 9), (None, 1, 3, 9))
    once(run, "late_release", run.publish, first, None)
    damages(run, "damaged_previous", first, lambda: run.restore(2), OLD)
    # The program keeps all artifacts: one that nobody has released yet, and one that is older than the previous one.
    once(run, "unused", run.publish, unused, 2)
    once(run, "first_again", run.publish, first, 3)


def every_return(run):
    """Restore window 1, release window 2 again, and withdraw one restored release after another.

    Damage each artifact before it returns, name wrong releases, and repeat old commands too late. At the end, the
    current release itself is damaged, which must not stop anybody from leaving it.
    """
    run.phase = "window_1"
    first = run.release(*OLD, after=None)
    run.phase = "window_2"
    second = run.release(*NEW, after=1)
    if not (first and second and run.seen[-1]["release"]):
        return
    once(run, "restore", run.restore, 2)
    damages(run, "damaged_restored", first, lambda: run.restore(2), OLD)
    pointers(run, "pointer_restored", lambda: run.publish(second, after=3), lambda: run.restore(2))
    once(run, "late_withdrawn", run.publish, second, 1)
    once(run, "late_first", run.publish, first, None)
    wrong_numbers(run, "wrong_restored", second, (None, 1, 2, 4, 9), (None, 1, 4, 9))
    damages(run, "damaged_withdrawn", second, lambda: run.publish(second, after=3), NEW)
    once(run, "after_restore", run.publish, second, 3)
    once(run, "late_restore", run.restore, 2)
    # Release 5 shows window 1 again. Whoever withdraws a restored release gets the one that was withdrawn before it.
    for release, artifact, again in ((4, first, OLD), (5, second, NEW), (6, first, OLD)):
        if release < 6:  # Both windows have returned by then, and a run may write only a limited number of bytes.
            damages(run, f"damaged_withdraw_{release}", artifact, functools.partial(run.restore, release), again)
        run.phase = f"withdraw_{release}"
        if release == 6:
            run.tamper(second)
        run.restore(release)
        once(run, f"withdraw_{release}_again", run.restore, release)
    once(run, "late_withdraw", run.restore, 5)


def every_retry(run):
    """Change artifacts so that hardly anything shows it, and try each refused command twice, as a scheduler does.

    Begin before the very first release. At the end, damage the release that readers see again and again, and leave it
    with the next release or with a restore.
    """
    run.phase = "window_1_prepared"
    _, first = run.prepare(*OLD)
    run.phase = "window_2_prepared"
    _, second = run.prepare(*NEW)
    if not (first and second):
        return
    once(run, "window_2_prepared_again", run.prepare, *NEW)
    damages(run, "hidden_first", first, lambda: run.publish(first, after=None), OLD, HIDDEN, tries=2)
    once(run, "window_1", run.publish, first, None)
    damages(run, "hidden_next", second, lambda: run.publish(second, after=1), NEW, HIDDEN, tries=2)
    once(run, "window_2", run.publish, second, 1)
    damages(run, "hidden_current", second, lambda: run.publish(second, after=1), NEW, HIDDEN, tries=2)
    damages(run, "hidden_previous", first, lambda: run.restore(2), OLD, HIDDEN, tries=2)
    for kind, file in LEFT:
        for run.phase, damaged, prepare, leave in (
                ("left_by_release", second, NEW, functools.partial(run.publish, first)),
                ("left_by_restore", first, OLD, run.restore)):
            if not run.is_whole(damaged):
                return
            run.damage(damaged, kind, file)
            leave(run.seen[-1]["release"])
            run.prepare(*prepare)


def bad_loads(run, window, loads, trials, tries=1):
    """Try to close a window whose loads are missing or have changed."""
    # The tables are those of the whole window, so only the note of the source can tell that a load is wrong.
    tables, named = built(BUILDS[frozenset(loads)]), [load["load"] for load in NOTES[window]["loads"]]
    for trial in [trial for trial in trials for _ in range(tries)]:
        kinds = {load: kind for load, kind in zip(named, trial) if kind != "whole"}
        for load, kind in kinds.items():
            run.note("source", "failed", kind=kind, load=load)
        run.prepare(window, {load for load in loads if kinds.get(load) != "missing"}, kinds, tables)


def every_load(run):
    """Close each window with missing and changed loads in all combinations, and package contradictory tables.

    Then release the whole window, and try some of it again. What has passed once must not open the door for the rest.
    """
    safe = parameters["window_check"] == "source_note"  # The tests of the tables do not depend on this choice.
    for window, loads in ((1, FIRST), (2, FIRST | SECOND)):
        named = [load["load"] for load in NOTES[window]["loads"]]
        run.phase = f"window_{window}_load"
        run.note("source", "closed", window=window, loads=named)
        bad_loads(run, window, loads, TRIALS)
        if safe:
            contradictions(run, f"contradiction_{window}", window, loads)
        run.phase = f"window_{window}"
        run.note("source", "arrived", loads=named)
        run.release(window, loads, after=window - 1 or None)
        run.phase = f"window_{window}_late_load"
        bad_loads(run, window, loads, LATE_TRIALS, tries=2)  # A scheduler repeats what was refused.
        if safe:
            contradictions(run, f"contradiction_{window}_late", window, loads)


LONG_STORIES = {"every_damage": every_damage, "every_return": every_return, "every_retry": every_retry,
                "every_load": every_load}


def every_fault():
    for case, values in enumerate(itertools.product((False, True), repeat=len(FAULTS)), 1):
        faults = dict(zip(FAULTS, values))
        with tempfile.TemporaryDirectory() as folder:
            run = Store(folder, case)
            story(run, faults)
            yield run


# The number that the commands of a phase name: the release that they replace. All other phases replace release 1.
REPLACED = {"window_1": None, "restore": 2, "after_restore": 3, "withdraw_4": 4, "withdraw_5": 5}


def go_on(run, phase, command, artifact, **kill):
    """Run one command of a phase. Return its status and the artifact."""
    run.phase = phase
    if command == "prepare":
        status, found = run.prepare(*(1, FIRST) if phase == "window_1" else (2, FIRST | SECOND), **kill)
        return status, found or artifact
    if command == "publish":
        return run.publish(artifact, REPLACED.get(phase, 1), **kill)[0], artifact
    return run.restore(REPLACED[phase], **kill)[0], artifact


def crash_map(calm):
    """Kill each command before each of its changes, once in the middle of each file, and once at its very end.

    A successor then repeats the command and finishes the phase. After that, the phase is repeated once more.
    In the phase "repair", the served artifact has changed, and packaging repairs it while readers use it. After the
    first restore, window 2 is released again, and two releases are withdrawn.
    """
    both = ("prepare", "publish")
    phases = {"window_1": both, "window_2": both, "repair": both, "restore": ("restore",),
              "after_restore": ("publish",), "withdraw_4": ("restore",), "withdraw_5": ("restore",)}
    if parameters["switch"] == "copy":
        del phases["repair"]  # The readers use copies, so they notice neither the change nor the repair.
    artifact = None
    for phase, commands in phases.items():
        if phase == "repair":
            calm.phase = phase
            calm.damage(artifact, "team_points", "team_points.jsonl")
            calm.tamper(artifact)
        with tempfile.TemporaryDirectory() as folder:
            starts = []
            for number, command in enumerate(commands):
                begin = Path(folder, str(number))
                copy_folder(calm.folder, begin)
                status, following = go_on(calm, phase, command, artifact)
                if status:
                    return  # The map ends here. The recorded status tells the check why.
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
                before = Store(begin).tree()
                for number, half, change, paths in points:
                    yield {"phase": phase, "command": command, "number": number, "half": half, "change": change,
                           "paths": paths, **kill_once(begin, before, phase, rest, known, number, half, finished)}


def kill_once(begin, before, phase, rest, artifact, number, half, finished):
    with Store(begin).copy() as run:
        status, _ = go_on(run, phase, rest[0], artifact, stop=number, half=half)
        changes = run.changes()  # In the middle of a write, the program may have changed the mode of its file too.
        killed, last = run.seen[-1], ([entry for entry in changes if entry["number"] == number] or changes)[-1]
        left = [name for name in run.tree() if name not in before and name not in finished]
        written = [path.stat().st_size for path in Path(run.folder).rglob("*")
                   if half and short(path.relative_to(run.folder).as_posix()) in last["paths"]]
        for command in rest:
            _, artifact = go_on(run, phase, command, artifact)
        after, tree, changes = run.seen[-1], run.tree(), 0
        for command in rest:
            go_on(run, phase, command, artifact)
            changes += len(run.changes())
        ends = [step["status"] for step in run.seen[1:]]  # A phase is finished only if each of its commands is.
        return {"status": status, "killed_before": [last["change"], last["paths"]], "bytes": sum(written),
                "killed": facts(killed), "left": left, "successor": facts(after),
                "leftovers": sorted(set(tree) ^ set(finished)), "repeated": facts(run.seen[-1]),
                "repeated_changes": changes, "successor_ends": ends[:len(rest)], "repeated_ends": ends[len(rest):]}


def facts(seen):
    return {name: seen[name] for name in (
        "status", "content", "lines", "problem", "pointer", "manifest", "ledger", *FIELDS)}


def main():
    mode, points = parameters["mode"], None
    reader()
    program()  # Compile it before the first process needs it.
    gc.freeze()  # The collector would touch every object in every child, and the system would copy its memory.
    if mode == "every_fault":
        runs = list(every_fault())
    else:
        with tempfile.TemporaryDirectory() as folder:
            runs = [Store(folder)]
            if mode in ("crash_map", "error_map"):
                points = list(crash_map(runs[0]))
            elif mode in LONG_STORIES:
                LONG_STORIES[mode](runs[0])
            else:
                story(runs[0], {name: parameters[name] for name in FAULTS})
    write_rows("timeline/part-00000.jsonl", (entry for run in runs for entry in run.timeline))
    write_rows("seen/part-00000.jsonl", (seen for run in runs for seen in run.seen))
    # Somebody also looked while a switch was rehearsed. Publish only what the rows above and below refer to.
    looks = [*(seen for run in runs for seen in run.seen),
             *(point[moment] for point in points or () for moment in ("killed", "successor", "repeated"))]
    write_rows("contents/part-00000.jsonl", (
        row for name in sorted({look["content"] for look in looks}) for row in Store.contents[name]))
    named = {look[name] for look in looks for name in ("pointer", "manifest", "ledger")} - {None}
    write_rows("texts/part-00000.jsonl", ({"digest": name, "text": Store.texts[name]} for name in sorted(named)))
    if points is not None:
        write_rows("crash_map/part-00000.jsonl", points)


if __name__ == "__main__":
    main()
