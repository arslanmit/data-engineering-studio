"""Say what readers saw, from the raw pages and moves and never from the release program.

The warehouse stage works out the right tables in plain Python. Here they are worked out for each window.
"""

import functools
import json
from hashlib import sha256

from release.project.release import TABLES
from warehouse.lab import MOVES, PAGES, read_lines
from warehouse.lab import project_files as warehouse_files
from warehouse.reconcile import differences, expected, lines, resolve
from workspace_runner.manifest import canonical

FIRST, SECOND, LATE = range(1, 5), range(5, 9), range(5, 8)  # the loads of both windows, and those that come late
NOTHING, WINDOW_1, INCOMPLETE, WINDOW_2 = "nothing", "window 1", "incomplete window 2", "window 2"
CHANGED, MIXTURE, OTHER = "a changed artifact", "a mixture of two releases", "something else"
WINDOWS = {NOTHING: None, WINDOW_1: 1, INCOMPLETE: 2, WINDOW_2: 2}  # the window that a pointer to them must name
POINTER_FIELDS = ("release", "window", "digest", "previous", "withdrew")
EMPTY = dict.fromkeys(("problem", "pointer", "manifest", "ledger", "seal", *POINTER_FIELDS))  # an empty store
MOMENTS = ("killed", "successor", "repeated")  # when somebody reads in a crash map
# What a row of a table says when its keys and its points may have any value.
FREE = {"dim_player": ("player_key",), "fct_award": ("player_key", "points", "team", "valid_from")}


@functools.cache
def windows():
    """Work out the tables for the loads of each window. Later windows hold the rows of earlier ones."""
    files = warehouse_files()
    pages, moves = read_lines(files[PAGES]), read_lines(files[MOVES])
    loads = {WINDOW_1: {*FIRST}, INCOMPLETE: {*FIRST, *SECOND} - {*LATE}, WINDOW_2: {*FIRST, *SECOND}}
    return {name: expected(*([row for row in rows if row["load"] in read] for rows in (pages, moves)))
            for name, read in loads.items()}


def without_points(state):
    return {**state, "fct_award": [{**row, "points": None} for row in state["fct_award"]]}


def keyed(tables):
    """Tell whether the keys and the columns are right, which nobody sees after the keys have been resolved.

    Each version has a key of its own. The key of an award belongs to the version of its player at that time.
    """
    versions = {version["player_key"]: version for version in tables["dim_player"]}
    return (len(versions) == len(tables["dim_player"]) and None not in versions
            and all(version.keys() == {"player_key", "player", "team", "valid_from", "valid_to"}
                    for version in tables["dim_player"])
            and all("build" not in award and (version := versions.get(award["player_key"]))
                    and version["player"] == award["player"]
                    and version["valid_from"] <= award["event_time"] < version["valid_to"]
                    for award in tables["fct_award"]))


def describe(tables):
    """Name the contents that a reader saw."""
    if not tables:
        return NOTHING
    if not all(isinstance(row, dict) and "unreadable" not in row for rows in tables.values() for row in rows):
        return OTHER  # A line that is no row belongs to no release, whatever stands beside it.
    if tables.keys() == set(TABLES):
        try:
            state, sound = resolve(tables), keyed(tables)
            for name, right in windows().items():
                if sound and not differences(state, right):
                    return name
            if sound and any(not differences(without_points(state), without_points(right))
                             for right in windows().values()):
                return CHANGED
        except (KeyError, TypeError):
            return OTHER
    # Every row must come from one of the releases.
    for name, rows in tables.items():
        free = FREE.get(name, ())
        known = {line for right in windows().values() for line in lines(right[name], free)}
        if not known.issuperset(lines(rows, free)):
            return OTHER
    return MIXTURE


def judge(seen, contents):
    """Name what the reader saw at each step. The contents are the rows of each digest."""
    names = {}

    def name(step):
        if step["problem"]:
            return OTHER
        if step["content"] not in names:
            names[step["content"]] = describe(contents.get(step["content"], {}))
        # A pointer to tables that are not there is worse than nothing.
        return OTHER if names[step["content"]] == NOTHING and step["release"] is not None else names[step["content"]]

    return [name(step) for step in seen]


def contents_of(datasets):
    """Collect the tables behind each digest.

    The readers name the lines of each table that they found, so a table without rows is there and a lost one is not.
    """
    looks = [*datasets["seen"], *(point[moment] for point in datasets.get("crash_map", ()) for moment in MOMENTS)]
    found = {look["content"]: {table: [] for table in look["lines"]} for look in looks}
    for entry in datasets["contents"]:
        found.setdefault(entry["content"], {}).setdefault(entry["table"], []).append(entry["row"])
    return found


def files_in(datasets):
    """Work out the number of lines and the digest of each table behind each content."""
    found = {content: {table: [] for table in tables} for content, tables in contents_of(datasets).items()}
    for entry in datasets["contents"]:
        found[entry["content"]][entry["table"]].append(entry.get("text", canonical(entry["row"]) + "\n"))
    return {content: {table: {"rows": len(rows), "sha256": sha256("".join(rows).encode("latin-1")).hexdigest()}
                      for table, rows in tables.items()} for content, tables in found.items()}


def texts_of(datasets):
    """Return the pointers and manifests as the readers read them, by their digests."""
    return {row["digest"]: row["text"] for row in datasets["texts"]}


def described(look, files, texts):
    """Tell whether the manifest beside the tables names the window of the pointer, and what the reader has found."""
    try:
        manifest = json.loads(texts[look["manifest"]])
        said = [manifest["window"], manifest["files"]]
    except (KeyError, TypeError, ValueError):
        return False
    tables = {f"{name}.jsonl": found for name, found in files[look["content"]].items()}
    return canonical(said) == canonical([look["window"], tables])


def follows(look, before, command, status, kept=True):
    """Tell whether a command may leave this pointer. A killed one leaves the old pointer or the new one.

    A program that builds the old window again may restore another artifact than the kept one.
    """
    if all(look[name] == before[name] for name in POINTER_FIELDS):
        return True
    itself = {name: before[name] for name in ("release", "window", "digest")} if before["release"] else None
    if command == "prepare" or status > 0 or (
            look["release"], look["previous"]) != ((before["release"] or 0) + 1, itself):
        return False
    if command == "publish":
        return look["withdrew"] is None and look["digest"] != before["digest"]
    target = before["previous"] or {}
    return look["withdrew"] == before["release"] and look["window"] == target.get("window") and (
        look["digest"] == target.get("digest") or not kept)


def misfits(seen, views, datasets):
    """Say for each step of a story what is wrong with its pointer, or None.

    "window": it names another window than that of the tables. "manifest": the manifest of its artifact does not
    describe them. "order": the command should have left another pointer.
    """
    files, texts, before = files_in(datasets), texts_of(datasets), EMPTY
    for step, view in zip(seen, views):
        command, switched = step["command"], step["status"] == 0 and step["command"] != "prepare"
        same = all(step[name] == before[name] for name in POINTER_FIELDS)
        right = follows(step, before, command, step["status"])
        if switched:
            # A finished command has moved the pointer, and its repeat has not. A killed one may have moved it before.
            right = right and (same if step["phase"].endswith("_again") else command == "publish" or not same)
            if command == "publish":
                right = right and step["window"] == (1 if step["phase"].startswith("window_1") else 2)
        if WINDOWS.get(view, step["window"]) != step["window"]:
            yield "window"
        elif step["status"] == 0 and view in WINDOWS and step["digest"] and not (
                step["manifest"] == step["digest"] and described(step, files, texts)):
            yield "manifest"
        else:
            yield None if right else "order"
        before = step
