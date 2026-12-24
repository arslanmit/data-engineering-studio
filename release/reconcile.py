"""Say what readers saw, from the raw pages and moves and never from the release program.

The warehouse stage works out the right tables in plain Python. Here they are worked out for each window.
"""

import functools

from release.project.release import TABLES
from warehouse.lab import MOVES, PAGES, read_lines
from warehouse.lab import project_files as warehouse_files
from warehouse.reconcile import differences, expected, lines, resolve

FIRST, SECOND, LATE = range(1, 5), range(5, 9), range(5, 8)  # the loads of both windows, and those that come late
NOTHING, WINDOW_1, INCOMPLETE, WINDOW_2 = "nothing", "window 1", "incomplete window 2", "window 2"
CHANGED, MIXTURE, OTHER = "a changed artifact", "a mixture of two releases", "something else"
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


def describe(tables):
    """Name the contents that a reader saw."""
    if not tables:
        return NOTHING
    if tables.keys() == set(TABLES) and not any("unreadable" in row for rows in tables.values() for row in rows):
        try:
            state = resolve(tables)
            for name, right in windows().items():
                if not differences(state, right):
                    return name
            if any(not differences(without_points(state), without_points(right)) for right in windows().values()):
                return CHANGED
        except (KeyError, TypeError):
            return OTHER
    # Every row that can be read must come from one of the releases.
    for name, rows in tables.items():
        free = FREE.get(name, ())
        known = {line for right in windows().values() for line in lines(right[name], free)}
        if not known.issuperset(lines([row for row in rows if "unreadable" not in row], free)):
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
    """Collect the tables behind each digest. A table that was not there stays away, unlike a table without rows."""
    found = {}
    for entry in datasets["contents"]:
        rows = found.setdefault(entry["content"], {}).setdefault(entry["table"], [])
        if entry["row"] is not None:
            rows.append(entry["row"])
    return found
