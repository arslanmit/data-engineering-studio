"""Stand in for dbt in the tests of the metrics stage.

metrics_support.py puts this text behind the supervisor of the warehouse stage. The star schema then comes from the plain
Python calculation of that stage. The SQL of the metrics stage and its tests really run, but only the few parts of Jinja
that they use are known here. tests/test_metrics_lab.py compares the result with the recorded runs of the real dbt.
"""

import re
import traceback

from warehouse.reconcile import expected as star_schema

MACRO = re.compile(r"\{%-?\s*macro\s+(\w+)\(([^)]*)\)\s*-?%\}(.*?)\{%-?\s*endmacro\s*-?%\}", re.DOTALL)
OLDER_TESTS = 15  # of the warehouse stage, which has checks of its own


def render(text, names):
    """Replace each expression in braces by its value. Python understands the ones that the models use."""
    text = re.sub(r"\{#.*?#\}", "", text, flags=re.DOTALL)
    return re.sub(r"\{\{-?(.*?)-?\}\}", lambda found: str(eval(found[1].strip(), {}, names)), text, flags=re.DOTALL)


def macros(names):
    """Return each macro of the project as a function."""
    found = {}
    for path in sorted(Path("macros").glob("*.sql")):
        for name, parameters, body in MACRO.findall(path.read_text()):
            wanted = [parameter.strip() for parameter in parameters.split(",") if parameter.strip()]
            found[name] = lambda *values, wanted=wanted, body=body: render(body, {**names, **dict(zip(wanted, values))}).strip()
    return found


def column_tests(text):
    """Read which columns must not be empty or repeated. The file has one line for each of these lists."""
    model = column = None
    for line in text.split("\nmodels:", 1)[1].splitlines():
        if found := re.match(r"  - name: (\w+)", line):
            model = found[1]
        elif found := re.match(r"      - name: (\w+)", line):
            column = found[1]
        elif found := re.match(r"        data_tests: \[(.*)\]", line):
            for test in found[1].split(", "):
                yield f"{test}_{model}_{column}", {
                    "not_null": f"SELECT 1 FROM rewards.{model} WHERE {column} IS NULL",
                    "unique": f"SELECT 1 FROM rewards.{model} GROUP BY {column} HAVING count(*) > 1"}[test]


def replace_table(db, name, query):
    db.execute(f"DROP VIEW IF EXISTS rewards.{name}") if name in views(db) else None
    db.execute(f"CREATE OR REPLACE TABLE rewards.{name} AS {query}")


def views(db):
    return {name for name, in db.execute("SELECT view_name FROM duckdb_views() WHERE schema_name = 'rewards'").fetchall()}


def dbt(say, project, loads):
    """Build the star schema for the loads that the warehouse has read by now, then the models and tests of this stage."""
    with closing(duckdb.connect(os.environ["WAREHOUSE"])) as db:
        db.execute("CREATE SCHEMA IF NOT EXISTS rewards")
        db.execute("CREATE TABLE IF NOT EXISTS rewards.read_load (load INTEGER)")
        if loads["full_refresh"]:
            db.execute("DELETE FROM rewards.read_load")
        db.execute("INSERT INTO rewards.read_load SELECT unnest(range($first_load, $last_load + 1))",
                   {name: loads[name] for name in ("first_load", "last_load")})

        def raw(name):
            cursor = db.execute(f"SELECT * FROM ingestion.{name} WHERE load IN (SELECT load FROM rewards.read_load)")
            columns = [column[0] for column in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

        db.execute("CREATE OR REPLACE TABLE rewards.fct_award (event_id VARCHAR, player INTEGER, points BIGINT, "
                   "event_time TIMESTAMP, date_key DATE, build INTEGER)")
        awards = star_schema(raw("raw_pages"), raw("raw_moves"))["fct_award"]
        names = ("event_id", "player", "points", "event_time", "date_key")
        if awards:
            db.execute(f"INSERT INTO rewards.fct_award SELECT unnest($event_id), unnest($player), unnest($points), "
                       "replace(unnest($event_time), 'Z', '')::TIMESTAMP, unnest($date_key)::DATE, $build",
                       {**{name: [award[name] for award in awards] for name in names}, "build": loads["build"]})

        results, options = [], {}
        names = {"true": True, "false": False, "var": lambda name, default=None: loads.get(name, default),
                 "source": lambda _, name: f"ingestion.{name}",
                 "ref": lambda name: f"rewards.{name}", "config": lambda **chosen: options.update(chosen) or ""}
        names.update(macros(names))
        models = {path.stem: path.read_text() for path in sorted(Path("models/metrics").glob("*.sql"))}
        done = {"fct_award"}

        def build(name):
            """Build a model after those that it reads."""
            for needed in re.findall(r"ref\('(\w+)'\)", models[name]):
                if needed not in done:
                    build(needed)
            options.clear()
            query, chosen = render(models[name], names), {"materialized": "view", **options}
            there = db.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'rewards' AND table_name = ?",
                               [name]).fetchone()[0]
            if chosen["materialized"] in ("view", "ephemeral"):
                db.execute(f"CREATE OR REPLACE VIEW rewards.{name} AS {query}")
            elif chosen["materialized"] == "table" or not there or loads["full_refresh"] and chosen.get("full_refresh", True):
                replace_table(db, name, query)
            else:
                db.execute(f"CREATE OR REPLACE TEMP TABLE news AS {query}")
                if key := chosen.get("unique_key"):
                    db.execute(f"DELETE FROM rewards.{name} WHERE {key} IN (SELECT {key} FROM news)")
                db.execute(f"INSERT INTO rewards.{name} SELECT * FROM news")
            done.add(name)
            results.append([name, "success", ""])

        try:
            for name in models:
                if name not in done:
                    build(name)
            tests, severity = dict(column_tests(Path("models/metrics/metrics.yml").read_text())), {}
            for path in sorted(Path("tests").glob("*.sql")):
                if set(re.findall(r"ref\('(\w+)'\)", path.read_text())) <= done:
                    options.clear()
                    tests[path.stem], severity[path.stem] = render(path.read_text(), names), options.get("severity")
            for name, query in tests.items():
                found, usual = db.execute(f"SELECT count(*) FROM ({query})").fetchone()[0], "error" if parameters["stop_on_failed_test"] else "warn"
                results.append([name, ("fail" if (severity.get(name) or usual) == "error" else "warn") if found else "pass", ""])
        except duckdb.Error as error:
            results.append(["a model or a test", "error", str(error)])
        say({"results": [*results, *([f"older_{number}", "pass", ""] for number in range(OLDER_TESTS))]})


def offer(say, path, tables):
    """Fill the raw tables in the same order as the real supervisor, but each of them at once."""
    with closing(duckdb.connect(path)) as db:
        db.execute("CREATE SCHEMA IF NOT EXISTS ingestion")
        for name, rows in tables.items():
            columns, rows = [column.split()[0] for column in RAW[name].split(", ")], random.Random(seed).sample(rows, len(rows))
            db.execute(f"CREATE OR REPLACE TABLE ingestion.{name} ({RAW[name]})")
            if rows:
                db.execute(f"INSERT INTO ingestion.{name} SELECT {', '.join(f'unnest(${column})' for column in columns)}",
                           {column: [row[column] for row in rows] for column in columns})


def load_project():
    return None


def apart(task, *arguments):
    """Nothing here needs a process of its own, because no engine stays open. A task that fails ends as its process would."""
    said = []
    try:
        task(said.append, *arguments)
    except Exception:
        traceback.print_exc()
        return 1, said
    return 0, said
