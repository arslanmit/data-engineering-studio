"""Report the cohorts of the rewards warehouse twice, with SQL and with a file, and compare both after every build.

Original synthetic data only. This program supervises. dbt builds the star schema of the warehouse stage and the metrics
on top of it, the export job runs in a process with a clock of its own, and this program reads what both reports say.
warehouse_builds.py is the supervisor of the warehouse stage. It performs the builds here as well.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

os.environ["TZ"] = "UTC"  # DuckDB asks the computer for the zone of a session. The warehouse is in UTC, wherever this runs.

import duckdb

import warehouse_builds as warehouse
from workspace_io import parameters, read_rows, write_rows

# Which refunds belong to which surprise, and which file of the project an unsafe design replaces.
CHOICES = json.loads(Path("choices.json").read_text())
SURPRISES = CHOICES["surprises"]
CLOCKS = {"utc": "UTC", "istanbul": "Europe/Istanbul", "kiritimati": "Pacific/Kiritimati", "kolkata": "Asia/Kolkata",
          "pago_pago": "Pacific/Pago_Pago"}
NUMBERS = "players, awards, gross_points, refunded_points, net_points"
# The SQL report, and which refunds it counts.
REPORT = {
    "cohort_day": f"SELECT cohort_day::VARCHAR AS cohort_day, day_number, {NUMBERS}, build FROM rewards.cohort_day ORDER BY ALL",
    "cohort_total": f"SELECT cohort_day::VARCHAR AS cohort_day, {NUMBERS}, net_points_per_player FROM rewards.cohort_total ORDER BY ALL",
    "refund": "SELECT refund_id, event_id, points, state FROM rewards.refund ORDER BY ALL",
}
# How the file has to write its values, and what they are.
FORMS = {"cohort_day": (r"\d{4}-\d\d-\d\d", "DATE"),
         **{name: (r"-?\d+", "BIGINT") for name in ("day_number", *NUMBERS.split(", "), "build")}}
EXPORTED = f"""CREATE OR REPLACE TEMP TABLE exported (
    {", ".join(f"{name} {kind}" for name, (_, kind) in FORMS.items())}, PRIMARY KEY (cohort_day, day_number))"""
# DuckDB finds the columns by their names, so a file may bring them in any order.
LOAD_FILE = f"""INSERT INTO exported BY NAME SELECT * FROM read_csv($file, header = true, delim = ',', quote = '"',
    types = {({name: kind for name, (_, kind) in FORMS.items()})})"""
RECONCILE = Path("reconcile.sql").read_text()
JOB = "import json, sys, export\nfor arguments in json.loads(sys.argv[1]):\n    export.write(*arguments)"
# The calendar of the warehouse stage ends after one month. These cohorts may cross the end of a month and of a year.
CALENDAR = {"calendar_start": "2024-01-01", "calendar_end": "2027-01-01"}

warehouse.RAW["raw_refunds"] = ("load INTEGER, refund_id VARCHAR, event_id VARCHAR, points BIGINT, refunded_at VARCHAR, "
                                "ingested_at VARCHAR")
# The whole text of a raw row. Its load stands beside it.
OFFERED = {"pages": "concat_ws(' ', cursor, body)", "moves": "concat_ws(' ', move_id, player, team, moved_at, ingested_at)",
           "refunds": "concat_ws(' ', refund_id, event_id, points, refunded_at, ingested_at)"}


def check_form(file):
    """Raise a ValueError if a file has another form than the README allows.

    DuckDB would read 0.4 as 0 and an empty value as nothing, and it would overlook a second column with the same name.
    """
    text = Path(file).read_bytes().decode("utf-8")
    end, *more = {*re.findall(r"\r\n?|\n", text)} or {"\n"}
    if more or end == "\r":
        raise ValueError("The lines of the file end neither all in LF nor all in CRLF.")
    first, *rows = text.removesuffix(end).split(end)
    names = [re.sub(r'\A"(\w+)"\Z', r"\1", name) for name in first.split(",")]
    if sorted(names) != sorted(FORMS):
        raise ValueError(f"The first line of the file is {first!r}.")
    # Each value may stand in quotes.
    form = re.compile(",".join(rf'("?){FORMS[name][0]}\{place}' for place, name in enumerate(names, 1)), re.ASCII)
    for row in rows:
        if not form.fullmatch(row):
            raise ValueError(f"The file holds the row {row!r}.")


def read(say, database, files):
    """Read the SQL report on the clock of the warehouse, and compare it with each file."""
    with closing(duckdb.connect(database, read_only=True)) as db:
        def rows(query):
            cursor = db.execute(query)
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, map(warehouse.plain, row))) for row in cursor.fetchall()]

        # Without an order, DuckDB returns the raw rows as they lie there.
        say({name: [[load, warehouse.mark(text)] for load, text in db.execute(
            f"SELECT load, {content} FROM ingestion.raw_{name}").fetchall()] for name, content in OFFERED.items()})
        say({name: rows(query) for name, query in REPORT.items()})
        for file in files:
            check_form(file)
            db.execute(EXPORTED)
            db.execute(LOAD_FILE, {"file": file})
            say(rows(RECONCILE))


class Reports:
    """One warehouse, and the files that jobs have exported from it."""

    def __init__(self, name, project):
        # The database always has the same name, because dbt takes it from the name of the file.
        self.path, self.project = Path("databases", name, "warehouse.duckdb"), project

    def fill(self, tables):
        """Fill the raw tables with all loads. Each build reads only its own."""
        (self.path.parent / "files").mkdir(parents=True, exist_ok=True)
        if warehouse.apart(warehouse.offer, str(self.path), tables)[0]:
            raise RuntimeError("The raw tables could not be filled.")

    def copy(self, name):
        copied = Reports(name, self.project)
        shutil.copytree(self.path.parent, copied.path.parent)
        return copied

    def file(self, job):
        return self.path.parent / "files" / f"{'-'.join(job)}.csv"

    def export(self, jobs):
        """Start the jobs one after another, and count the starts. The jobs of one clock share a process."""
        starts = Counter()
        for clock, same in itertools.groupby(jobs, key=lambda job: job[0]):
            work = json.dumps([[str(self.path), str(self.file(job)), job[1]] for job in same])
            for _ in range(1 + parameters["start_twice"]):
                if subprocess.run([sys.executable, "-B", "-c", JOB, work], env={**os.environ, "TZ": CLOCKS[clock]}).returncode:
                    raise RuntimeError("The export job failed.")
                starts[clock] += 1
        return starts

    def build(self, number, jobs, *, first_load, last_load, full_refresh=False):
        """Perform one build, export its cohorts, and return what the build, the SQL report and each file say."""
        name, os.environ["WAREHOUSE"] = f"Build {number}", str(self.path)
        loads = {"build": number, "first_load": first_load, "last_load": last_load, "full_refresh": full_refresh}
        tests = warehouse.test_results(name, warehouse.finished(name, *warehouse.apart(warehouse.dbt, self.project, {**loads, **CALENDAR})))
        starts = self.export(jobs)
        status, said = warehouse.apart(read, str(self.path), [str(self.file(job)) for job in jobs])
        if status:
            raise RuntimeError(f"The reports after build {number} cannot be read.")
        offered, report, *found = said
        files = [{"clock": clock, "export": export, "starts": starts[clock], "differences": differences,
                  "text": self.file((clock, export)).read_bytes().decode("utf-8")}
                 for (clock, export), differences in zip(jobs, found, strict=True)]
        if parameters["stop_on_failed_test"] and (wrong := sum(len(file["differences"]) for file in files)):
            raise RuntimeError(f"{name} is not published, because the file and the SQL report differ in {wrong} number{'s' * (wrong > 1)}.")
        return {**loads, **tests, **offered}, report, files


def arrived(chosen):
    """Read the raw rows of a run. The refunds of a choice that nobody made have never arrived."""
    never = {refund for name, ways in SURPRISES.items() for way, refunds in ways.items()
             if json.loads(way) is not chosen[name] for refund in refunds}
    tables = {f"raw_{name}": read_rows(f"input/{file}.jsonl") for name, file in (
        ("pages", "raw_pages"), ("moves", "moves"), ("refunds", "refunds"))}
    return {**tables, "raw_refunds": [row for row in tables["raw_refunds"] if row["refund_id"] not in never]}


def story(plan, project):
    """Perform all builds in one warehouse. One job exports the cohorts."""
    place = Reports("story", project)
    place.fill(arrived(parameters))
    for number, build in plan:
        yield {}, place.build(number, [(parameters["clock"], parameters["export"])], **build)


def every_clock(plan, project):
    """Perform all builds in one warehouse, while computers in many time zones export the same cohorts."""
    place = Reports("story", project)
    place.fill(arrived(parameters))
    for number, build in plan:
        yield {}, place.build(number, [(clock, parameters["export"]) for clock in CLOCKS], **build)


def every_refund(plan, project):
    """Tell the story for each way in which the refunds can arrive. All of them share the first two builds.

    Two computers export the cohorts, and each of them in both ways.
    """
    jobs = list(itertools.product(CHOICES["clock"], CHOICES["export"]))
    begun = Reports("begun", project)
    begun.fill(arrived(dict.fromkeys(SURPRISES, True)))
    for number, build in plan[:2]:
        yield {}, begun.build(number, jobs, **build)
    for case, values in enumerate(itertools.product((True, False), repeat=len(SURPRISES))):
        chosen, place = dict(zip(SURPRISES, values)), begun.copy(f"case-{case}")
        place.fill(arrived(chosen))
        for number, build in plan[2:]:
            yield chosen, place.build(number, jobs, **build)


def main():
    for choice in ("day", "refunds", "fault"):
        for target, source in CHOICES[choice][parameters[choice]].items():
            shutil.copy(source, target)
    play = {"story": story, "every_refund": every_refund, "every_clock": every_clock}[parameters["mode"]]
    builds, reports, exports = [], [], []
    plan = list(enumerate(read_rows("input/builds.jsonl"), 1))
    for step, (facts, (build, sql, files)) in enumerate(play(plan, warehouse.load_project()), 1):
        builds.append({"step": step, **facts, **build})
        reports.append({"step": step, **sql})
        exports += [{"step": step, **file} for file in files]
    write_rows("builds/part-00000.jsonl", builds)
    write_rows("reports/part-00000.jsonl", reports)
    write_rows("exports/part-00000.jsonl", exports)
    if parameters["mode"] == "story":
        for name in REPORT:
            write_rows(f"{name}/part-00000.jsonl", reports[-1][name])
        write_rows("differences/part-00000.jsonl", exports[-1]["differences"])


if __name__ == "__main__":
    main()
