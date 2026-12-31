"""Work out the cohorts from the raw rows, and compare reports with them and with each other.

This is plain Python. It uses neither dbt nor any SQL of the project, and no library that knows time zones: the UTC day of
a moment is the beginning of its text.
"""

import csv
import io
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from ingestion.reconcile import deliveries
from warehouse.reconcile import variants

NUMBERS = ("players", "awards", "gross_points", "refunded_points", "net_points")
COLUMNS = ("cohort_day", "day_number", *NUMBERS, "build")
# How many minutes the clocks of the export jobs are ahead of UTC. None of them changes between summer and winter.
AHEAD = {"utc": 0, "istanbul": 180, "kiritimati": 840, "kolkata": 330, "pago_pago": -660}
MOMENT = "%Y-%m-%dT%H:%M:%SZ"


def day_of(moment, ahead=0):
    """Return the UTC day of a moment, or the day on a clock that is ahead of UTC. Only an unsafe design looks at that."""
    return moment[:10] if not ahead else str((datetime.strptime(moment, MOMENT) + timedelta(minutes=ahead)).date())


def days_between(first, second):
    return (date.fromisoformat(second) - date.fromisoformat(first)).days


def whole(number):
    """Return a number as the supervisor writes it, so that 15.0 is 15."""
    return int(number) if number == int(number) else number


def accepted(pages):
    """Return the awards that count, by their ID."""
    return {award["event_id"]: award for award in variants(deliveries(pages), "event_id", {"ingested_at"})[0]}


def judged_refunds(refunds, awards):
    """Say for each different content of a refund whether it counts."""
    sure, contradictions = variants(refunds, "refund_id", {"ingested_at", "load"})
    return [{**refund, "state": state(refund)}
            for rows, state in ((sure, lambda refund: "counts" if refund["event_id"] in awards else "no award"),
                                (contradictions, lambda refund: "contradiction")) for refund in rows]


def expected(pages, refunds, ahead=0):
    """Return the tables that these raw rows must lead to."""
    awards = accepted(pages)
    judged, taken_back = judged_refunds(refunds, awards), Counter()
    for refund in judged:
        if refund["state"] == "counts":
            taken_back[refund["event_id"]] += refund["points"]
    cohorts, earned = {}, defaultdict(list)
    for award in awards.values():
        day = day_of(award["event_time"], ahead)
        cohorts[award["player"]] = min(day, cohorts.get(award["player"], day))
    for award in awards.values():
        earned[cohorts[award["player"]], day_of(award["event_time"], ahead)].append(award)

    def numbers(rows, players):
        gross, refunded = sum(row["points"] for row in rows), sum(taken_back[row["event_id"]] for row in rows)
        return dict(zip(NUMBERS, (len(players), len(rows), gross, refunded, gross - refunded)))

    totals = []
    for cohort in sorted(set(cohorts.values())):
        players = {player for player, day in cohorts.items() if day == cohort}
        total = numbers([row for (day, _), rows in earned.items() if day == cohort for row in rows], players)
        totals.append({"cohort_day": cohort, **total, "net_points_per_player": whole(total["net_points"] / len(players))})
    return {"cohort_day": [{"cohort_day": cohort, "day_number": days_between(cohort, day),
                            **numbers(rows, {row["player"] for row in rows})} for (cohort, day), rows in sorted(earned.items())],
            "cohort_total": totals,
            "refund": [{name: refund[name] for name in ("refund_id", "event_id", "points", "state")} for refund in judged]}


def with_raw_rows(steps, pages, refunds):
    """Add to the reports of each build the raw rows that the warehouse has read by then."""
    read = set()
    for build, report, files in steps:
        fresh = set(range(build["first_load"], build["last_load"] + 1))
        read = fresh if build["full_refresh"] else read | fresh
        yield build, report, files, *([row for row in rows if row["load"] in read] for rows in (pages, refunds))


def judge(steps, pages, refunds):
    """Return for each build what both reports must show and what stands in each file, and the rows that lead there at last.

    `arrived` also holds the awards that have counted for a while, until another delivery contradicted them.
    """
    builds, counted = [], {}
    for _, _, files, *seen in with_raw_rows(steps, pages, refunds):
        counted |= accepted(seen[0])
        found = []
        for (clock, export), file in files.items():
            try:
                rows, problem = read_export(file["text"]), None
            except ValueError as error:
                rows, problem = None, str(error)
            found.append({"clock": clock, "export": export, "rows": rows, "problem": problem})
        right = expected(*seen)
        builds.append({"cohort_day": right["cohort_day"], "cohort_total": right["cohort_total"], "files": found})
    awards, first = accepted(seen[0]), {}
    for page in seen[0]:
        for row in deliveries([page]):
            first[row["event_id"]] = min(page["load"], first.get(row["event_id"], page["load"]))

    def arrival(refund):
        """Say when a refund came for the first time."""
        come = min((row for row in seen[1] if all(row[name] == refund[name] for name in refund)), key=lambda row: row["load"])
        return {"load": come["load"], "ingested_at": come["ingested_at"]}

    def shown(awards):
        return [{**{field: award[field] for field in ("event_id", "player", "points", "event_time")}, "date_key": award["event_time"][:10],
                 "load": first[name]} for name, award in awards.items() if name in first]

    return {"builds": builds, "fct_award": shown(awards), "arrived": shown(counted),
            "refund": [{**refund, **arrival({name: value for name, value in refund.items() if name != "state"})}
                       for refund in judged_refunds(seen[1], awards)]}


def read_export(text):
    """Read an exported file as any program does that knows CSV. Its rows and its columns may come in any order.

    Raise a ValueError that says what is wrong with a file that nobody could read this way.
    """
    if {*re.findall(r"\r\n?|\n", text)} not in (set(), {"\n"}, {"\r\n"}):
        raise ValueError("Its lines end neither all in LF nor all in CRLF.")
    lines = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        names, *rows = lines
    except (csv.Error, ValueError) as error:
        raise ValueError(f"It is no CSV file with a first line. {error}") from None
    if sorted(names) != sorted(COLUMNS):
        raise ValueError(f"Its columns are {', '.join(names)}.")
    found = []
    for values in rows:
        row = dict(zip(names, values))
        if len(values) != len(names) or not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", row["cohort_day"]) or not all(
                re.fullmatch("-?[0-9]+", row[name]) for name in COLUMNS[1:]):
            raise ValueError(f"It holds the row {','.join(values)}.")
        date.fromisoformat(row["cohort_day"])  # It raises a ValueError for a day like 30 February.
        found.append({"cohort_day": row["cohort_day"], **{name: int(row[name]) for name in COLUMNS[1:]}})
    if len({(row["cohort_day"], row["day_number"]) for row in found}) < len(found):
        raise ValueError("It holds a day of a cohort twice.")
    return found


def numbers_of(days, totals=None):
    """List the numbers of a report by their cohort, their day and their metric. The total of a cohort has no day.

    SQL reports its totals itself. A file holds none, so its readers add up the days. An empty value is no number, so the
    other report has one more. A day that stands in two rows has two numbers.
    """
    found, sums = defaultdict(list), Counter()
    for row in days:
        for metric in NUMBERS:
            if row[metric] is None:
                continue
            found[row["cohort_day"], row["day_number"], metric].append(row[metric])
            if totals is None and (metric != "players" or row["day_number"] == 0):  # Players of several days must not be added up.
                sums[row["cohort_day"], None, metric] += row[metric]
    for row in totals or ():
        for metric in NUMBERS:
            if row[metric] is not None:
                found[row["cohort_day"], None, metric].append(row[metric])
    return {**found, **{key: [value] for key, value in sums.items()}}


def differences(report, file):
    """Name every number in which the SQL report and the rows of a file differ, as reconcile.sql of the project must do."""
    report, file = numbers_of(report["cohort_day"], report["cohort_total"]), numbers_of(file)
    return [{"cohort_day": cohort, "day_number": day, "metric": metric, "in_sql": one, "in_file": other}
            for cohort, day, metric in report.keys() | file.keys()
            for one in report.get((cohort, day, metric), [None]) for other in file.get((cohort, day, metric), [None]) if one != other]


def failing_tests(report, right):
    """Name the tests of the project that must find a problem in an SQL report. Most of them compare it with the star schema.

    A changed project can report empty values. As in SQL, a result that needs one of them is empty as well.
    """
    def total(rows, metric):
        return sum(row[metric] or 0 for row in rows)

    def left(row):
        return None if None in (row["gross_points"], row["refunded_points"]) else row["gross_points"] - row["refunded_points"]

    def each(row):
        return whole(row["net_points"] / row["players"]) if row["players"] and row["net_points"] is not None else None

    def place(row):
        return row["cohort_day"], row["day_number"]

    def differ(numbers, nothing=None, only=None):
        """Compare the numbers of each day, or only those of one day number. A day that one side does not have shows `nothing` there."""
        shown, wanted = ([(place(row), numbers(row)) for row in rows if only in (None, row["day_number"])] for rows in (days, right))
        wanted = dict(wanted)
        return any(found != wanted.get(name, nothing) for name, found in shown) or any(
            wanted[name] != nothing for name in wanted.keys() - {name for name, _ in shown})

    days, right = report["cohort_day"], right["cohort_day"]
    return [name for name, failed in {
        "cohorts_add_up": any(total(days, metric) != total(right, metric) for metric in NUMBERS[1:]),
        "cohorts_start_with_the_first_award": differ(lambda row: row["players"], only=0),
        "each_day_has_one_row": len({place(row) for row in days}) < len(days),
        "each_day_shows_its_awards": differ(lambda row: [row[metric] for metric in NUMBERS[:3]]),
        "ratios_come_from_the_totals": any(
            row["net_points_per_player"] is None or row["net_points_per_player"] != each(row) for row in report["cohort_total"]),
        "refunds_stay_on_the_day_of_their_award": differ(lambda row: row["refunded_points"] or 0, 0) or any(
            row["net_points"] != left(row) for row in days),
    }.items() if failed]
