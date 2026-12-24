"""Build the rewards warehouse with dbt, skip some loads, backfill them, and build everything again to compare.

Original synthetic data only. This program supervises dbt. It fills the raw tables, runs each build in a process of its
own, kills it on request, and reads the tables with its own queries. A build knows only what its database file holds.
input/raw_pages.jsonl is what the ingestion stage published.
"""

import itertools
import json
import multiprocessing
import os
import random
import re
import shutil
import signal
import tempfile
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import duckdb
from dbt.adapters.duckdb.connections import DuckDBConnectionManager
from dbt.adapters.duckdb.environments.local import DuckDBCursorWrapper
from dbt.cli.main import dbtRunner

from workspace_io import parameters, read_rows, seed, write_rows

PROCESSES = multiprocessing.get_context("fork")  # A build inherits the parsed project and all that dbt has loaded.
EXECUTE = DuckDBCursorWrapper.execute  # All SQL of dbt goes this way.
# Which load brings which surprise, and which file of the project an unsafe design replaces.
CHOICES = json.loads(Path("choices.json").read_text())
SURPRISES = CHOICES["surprises"]
RAW = {"raw_pages": "load INTEGER, cursor VARCHAR, body VARCHAR",
       "raw_moves": "load INTEGER, move_id VARCHAR, player INTEGER, team VARCHAR, moved_at VARCHAR, ingested_at VARCHAR"}
MOMENT = "strftime({0}, '%Y-%m-%dT%H:%M:%SZ') AS {0}"
# What a run publishes from each table.
TABLES = {
    "dim_player": f"player_key, player, team, {MOMENT.format('valid_from')}, {MOMENT.format('valid_to')}, build",
    "dim_date": "date_key::VARCHAR AS date_key, week_start::VARCHAR AS week_start, month_start::VARCHAR AS month_start",
    "fct_award": f"event_id, player_key, date_key::VARCHAR AS date_key, player, points, {MOMENT.format('event_time')}, build",
    "quarantine": f"event_id, player, points, {MOMENT.format('event_time')}, schema_version, source_partition",
    "team_points": "date_key::VARCHAR AS date_key, team, awards, players, points",
}
COMMENTS = re.compile(r"\A(?:\s|--[^\n]*|/\*.*?\*/)+", re.DOTALL)  # in front of a statement
# What identifies a raw row.
OFFERED = {"pages": "body", "moves": "concat_ws(' ', move_id, player, team)"}


def mark(text):
    """Shorten a text to a few characters that identify it."""
    return sha256(text.encode()).hexdigest()[:12]


def plain(value):
    """Return a number as JSON can hold it. Equal numbers must look equal, so 8.00 becomes 8."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return int(value) if isinstance(value, float) and value.is_integer() else value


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
    return child.exitcode, said


def offer(_, path, tables):
    """Fill the raw tables, as a loading tool does before dbt starts. The rows lie there in no useful order."""
    with closing(duckdb.connect(path)) as db:
        db.execute("CREATE SCHEMA IF NOT EXISTS ingestion")
        for name, rows in tables.items():
            columns = [column.split()[0] for column in RAW[name].split(", ")]
            db.execute(f"CREATE OR REPLACE TABLE ingestion.{name} ({RAW[name]})")
            for row in random.Random(seed).sample(rows, len(rows)):
                db.execute(f"INSERT INTO ingestion.{name} VALUES ({', '.join('?' * len(columns))})",
                           [row[column] for column in columns])


def decoy(row):
    """Change a row that a build must not read. A build that reads it anyway ends with a wrong result."""
    if "body" not in row:
        return {**row, "player": row["player"] + 1, "team": "Decoy"}
    page = json.loads(row["body"])
    deliveries = [{**delivery, "player": delivery["player"] + 1, "points": delivery["points"] + 1}
                  for delivery in page["deliveries"]]
    return {**row, "body": json.dumps({**page, "deliveries": deliveries})}


def dbt_arguments(command, *options, **variables):
    """dbt reads the project once, before the first build. So only this choice can change a configuration, no other variable."""
    variables["stop_on_failed_test"] = parameters["stop_on_failed_test"]
    return [command, "--vars", json.dumps(variables), "--profiles-dir", ".", "--quiet", "--no-use-colors",
            "--log-level-file", "none", *options]


def dbt(say, project, variables, stop_before=None):
    """Build all tables and test them. A kill can hit any change, because every SQL statement passes through here."""
    changes = itertools.count(1)

    def execute(cursor, sql, bindings=None):
        # A model may send several statements at once. A crash can also fall between them.
        result = None
        for statement in duckdb.extract_statements(sql):
            # DuckDB makes statements without text out of a PIVOT.
            words = COMMENTS.sub("", statement.query).split() or [statement.type.name]
            if words[0].lower() not in ("select", "begin") and next(changes) == stop_before:
                say({"next": re.sub(r"\d{8,}", "", " ".join(words[:4]))})  # dbt puts the time into the names of temporary tables.
                os.kill(os.getpid(), signal.SIGKILL)  # Nothing is flushed, closed or rolled back.
            result = EXECUTE(cursor, statement, bindings)
        return result

    DuckDBCursorWrapper.execute = execute
    done = dbtRunner(manifest=project).invoke(
        dbt_arguments("build", *(["--full-refresh"] if variables["full_refresh"] else []), **variables))
    if done.exception:
        raise done.exception
    # Close the engine. A process that is copied while it is open would wait for threads that it does not have.
    DuckDBConnectionManager.env().close()
    DuckDBConnectionManager.close_all_connections()
    say({"results": [[node.node.name, str(node.status), node.message or ""] for node in done.result.results]})


def copy_database(path, folder):
    """Copy a closed or abandoned database, together with the log of changes that are not in its file yet."""
    for file in Path(path).parent.glob("warehouse.duckdb*"):
        shutil.copy(file, folder)
    return str(Path(folder, "warehouse.duckdb"))


def look(say, path):
    """Read what the database holds now. A copy leaves the repair after a kill to the next build."""
    with tempfile.TemporaryDirectory() as folder:
        with closing(duckdb.connect(copy_database(path, folder))) as db:
            for name, columns in TABLES.items():
                try:
                    cursor = db.execute(f"SELECT {columns} FROM rewards.{name} ORDER BY ALL")
                except duckdb.CatalogException:
                    continue  # The first build died before it had created this table.
                names = [column[0] for column in cursor.description]
                rows = [map(plain, row) for row in cursor.fetchall()]
                say([name, [dict(zip(names, row)) for row in rows]])
            views = {name for name, in db.execute("SELECT view_name FROM duckdb_views() WHERE schema_name = 'rewards'").fetchall()}
            say(["views", [name for name in TABLES if name in views]])
            # Without an order, DuckDB returns the raw rows as they lie there.
            for name, text in OFFERED.items():
                rows = db.execute(f"SELECT load, {text} FROM ingestion.raw_{name}").fetchall()
                say([name, [[load, mark(said)] for load, said in rows]])


class Warehouse:
    """One database file, and the builds that dbt makes in it."""

    def __init__(self, name, project):
        # The file always has the same name, because dbt takes the name of the database from it.
        self.path, self.project = Path("databases", name, "warehouse.duckdb"), project
        self.path.parent.mkdir(parents=True)

    def build(self, number, tables, *, first_load, last_load, full_refresh=False, stop_before=None):
        """Run one build and its tests. Return what happened, and what every table holds after it."""
        def offered(row):
            return decoy(row) if parameters["decoys"] and not first_load <= row["load"] <= last_load else row

        if apart(offer, str(self.path), {name: [offered(row) for row in rows] for name, rows in tables.items()})[0]:
            raise RuntimeError("The raw tables could not be filled.")
        before = dict(apart(look, str(self.path))[1])
        found = sorted(json.dumps([name, row], sort_keys=True) for name in TABLES for row in before.get(name, []))
        os.environ["WAREHOUSE"] = str(self.path)
        variables = {"first_load": first_load, "last_load": last_load, "build": number, "full_refresh": full_refresh}
        status, said = apart(dbt, self.project, variables, stop_before)
        report = {**variables, "found": mark("\n".join(found)), "exit_status": status, "killed_before": None, "tests": 0,
                  "failed_tests": []}
        if status == -signal.SIGKILL and stop_before:
            report["killed_before"] = said[-1]["next"]
        else:
            report.update(test_results(f"Build {number}", finished(f"Build {number}", status, said)))
        state = dict(apart(look, str(self.path))[1])
        return {**report, **{name: state.pop(name) for name in ("views", *OFFERED)}}, state

    def copy(self, name):
        copied = Warehouse(name, self.project)
        copy_database(self.path, copied.path.parent)
        return copied

    def delete(self):
        shutil.rmtree(self.path.parent)


def finished(build, status, said):
    """Return what dbt says about each model and test. Stop if it could not do its work."""
    if status or not said:
        raise RuntimeError(f"{build} ended with status {status}.")
    for name, result, message in said[-1]["results"]:
        if result in ("error", "partial success"):
            raise RuntimeError(f"{build} stopped at {name}. {message}")
    return said[-1]["results"]


def test_results(build, results):
    """Count the tests, and name those that found a problem. Stop if a failed test must stop the build."""
    if failed := sorted(name for name, result, _ in results if result == "fail"):
        raise RuntimeError(f"{build} is not published, because it failed {', '.join(failed)}.")
    tests = {name: result for name, result, _ in results if result in ("pass", "warn")}
    return {"tests": len(tests), "failed_tests": sorted(name for name, result in tests.items() if result == "warn")}


def copied(project):
    """Copy a parsed project. This version of dbt cannot copy the list of disabled models and tests, and no build needs it."""
    disabled, project.disabled = project.disabled, {}
    try:
        return project.deepcopy()
    finally:
        project.disabled = disabled


def load_project():
    """Parse the project, then build an empty warehouse. Every later build inherits all that dbt has loaded for it.

    What the tests say about an empty warehouse does not matter. dbt completes the parsed project while it builds, and a
    later build would skip what looks complete, so this build gets a copy.
    """
    os.environ["WAREHOUSE"] = "warehouse.duckdb"
    parsed = dbtRunner().invoke(dbt_arguments("parse"))
    if not parsed.success:
        raise RuntimeError(f"dbt cannot read the project. {parsed.exception}")
    offer(None, "warehouse.duckdb", {name: [] for name in RAW})
    said = []
    dbt(said.append, copied(parsed.result), {"first_load": 1, "last_load": 1, "build": 0, "full_refresh": False})
    finished("The build of an empty warehouse", 0, said)
    return parsed.result


def arrived(chosen):
    """Read the raw rows of a run. The loads of surprises that nobody chose have never arrived."""
    missing = {load for name, load in SURPRISES.items() if not chosen[name]}
    return {f"raw_{name}": [row for row in read_rows(f"input/{file}.jsonl") if row["load"] not in missing]
            for name, file in (("pages", "raw_pages"), ("moves", "moves"))}


def perform(plan, tables, databases, project, **facts):
    """Perform numbered builds one after another. A database that nobody has used yet starts empty."""
    for number, build in plan:
        loads = {option: value for option, value in build.items() if option != "database"}
        if build["database"] not in databases:
            databases[build["database"]] = Warehouse(build["database"], project)
        report, state = databases[build["database"]].build(number, tables, **loads)
        yield {**facts, "database": build["database"], **report}, state


def story(plan, project):
    """Build, skip some loads, build on, and come back for them. Then read everything into an empty database."""
    yield from perform(plan, arrived(parameters), {}, project)


def every_surprise(plan, project):
    """Tell the story for each combination of surprises. All of them share the builds before the backfill."""
    begun = Warehouse("begun", project)
    yield from perform(plan[:2], arrived(dict.fromkeys(SURPRISES, True)), {"backfill": begun}, project, case=None)
    for case, values in enumerate(itertools.product((True, False), repeat=len(SURPRISES))):
        chosen = dict(zip(SURPRISES, values))
        databases = {"backfill": begun.copy("backfill")}
        yield from perform(plan[2:], arrived(chosen), databases, project, case=case, **chosen)
        for database in databases.values():
            database.delete()


def crash_map(plan, project):
    """Kill the backfill before one of its changes to the database and repeat it. Do this for each change in the range."""
    begun, tables = Warehouse("begun", project), arrived(dict.fromkeys(SURPRISES, True))
    yield from perform(plan[:2], tables, {"backfill": begun}, project, kill=None)
    number, backfill = plan[2]
    for kill in range(parameters["first_kill"], parameters["last_kill"] + 1):
        copied = begun.copy("backfill")
        yield from perform([(number, {**backfill, "stop_before": kill}), (number, backfill)], tables,
                           {"backfill": copied}, project, kill=kill)
        copied.delete()


def main():
    for choice in ("awards", "versions"):
        for target, source in CHOICES[choice][parameters[choice]].items():
            shutil.copy(source, target)
    play = {"story": story, "every_surprise": every_surprise, "crash_map": crash_map}[parameters["mode"]]
    reports, rows = [], []
    for step, (report, state) in enumerate(play(list(enumerate(read_rows("input/builds.jsonl"), 1)), load_project()), 1):
        reports.append({"step": step, **report})
        rows += [{"step": step, "table": name, "row": row} for name in TABLES for row in state.get(name, [])]
        if report["database"] == "backfill":
            warehouse = state
    write_rows("builds/part-00000.jsonl", reports)
    write_rows("states/part-00000.jsonl", rows)
    if parameters["mode"] == "story":
        for name in TABLES:
            write_rows(f"{name}/part-00000.jsonl", warehouse[name])


if __name__ == "__main__":
    main()
