"""Work out every row that the dbt run of the acceptance check must have recorded, without dbt.

The tables after each build come from input/tables.jsonl. What each build has read, found and signed follows from the
raw pages and moves. The replay of the other runs needs no such help, because it performs the real program.
"""

import functools
import json
from hashlib import sha256

from release.lab import project_files
from warehouse import acceptance as warehouse
from warehouse.lab import MOVES, PAGES, TABLES, read_lines
from warehouse.larger_feed import with_news
from workspace_runner.manifest import canonical

TABLE_ROWS = "input/tables.jsonl"
# The builds behind input/tables.jsonl. The last one repeats window 1 in a warehouse that already holds everything.
WAREHOUSE_BUILDS = [("backfill", first, last, False) for first, last in ((1, 4), (8, 8), (4, 7), (1, 4))]
SIGNED = ("dim_player", "fct_award")  # Their rows carry the number of the build that wrote them.
VIEWS = ["quarantine"]  # All other tables are stored.


def signed(name, rows, earlier, number, busy):
    """Add the number of the build to the rows that it wrote. It writes those of the players whom its loads mention."""
    known = {canonical({key: value for key, value in row.items() if key != "build"}): row for row in earlier}
    return [known[canonical(row)] if row["player"] not in busy and canonical(row) in known
            else {**row, "build": number} for row in rows] if name in SIGNED else rows


@functools.cache
def rebuilt():
    """Return the datasets that the run must publish. Nobody may change the result."""
    files, tables = warehouse.project_files(), read_lines(project_files()[TABLE_ROWS])
    pages, moves = read_lines(files[PAGES]), read_lines(files[MOVES])
    builds, rows, state = [], [], {name: [] for name in TABLES}
    for number, (database, first, last, full) in enumerate(WAREHOUSE_BUILDS, 1):
        found = sorted(json.dumps([name, row], sort_keys=True) for name in TABLES for row in state[name])
        builds.append({
            "step": number, "build": number, "database": database, "first_load": first, "last_load": last,
            "full_refresh": full, "found": warehouse.mark("\n".join(found)), "exit_status": 0, "killed_before": None,
            "tests": warehouse.TESTS, "failed_tests": [], "views": VIEWS, **warehouse.marks(pages, moves)})
        busy = with_news(pages, moves, {*range(first, last + 1)})
        state = {name: signed(name, [row["row"] for row in tables if (row["step"], row["table"]) == (number, name)],
                              state[name], number, busy) for name in TABLES}
        rows += [{"step": number, "table": name, "row": row} for name in TABLES for row in state[name]]
    return {"builds": builds, "states": rows, **state}


def unordered(datasets):
    """Forget the order of the rows, and that of the pages and moves in a build, because no order is promised."""
    return {name: sorted(canonical(
        {**row, "pages": sorted(row["pages"]), "moves": sorted(row["moves"])} if name == "builds" else row)
        for row in rows) for name, rows in datasets.items()}


def differences(datasets):
    """Name the datasets that hold other rows than the run must have published."""
    wanted, found = unordered(rebuilt()), unordered(datasets)
    return sorted(name for name in wanted.keys() | found.keys() if wanted.get(name) != found.get(name))
