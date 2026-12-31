"""Check the calculation that judges the cohorts, and that the larger feeds hold every difficult case."""

import difflib
import json
import unittest
from collections import defaultdict

import duckdb

from ingestion.reconcile import deliveries
from metrics import acceptance, lab
from metrics.larger_feed import BORDERS, EMPTY, larger_history, larger_input
from metrics.reconcile import (
    COLUMNS, NUMBERS, accepted, day_of, differences, expected, failing_tests, judge, judged_refunds, read_export, whole)
from warehouse.reconcile import variants
from workspace_runner.manifest import canonical


def award(event_id, player, moment, points=10, load=1):
    return load, {"event_id": event_id, "player": player, "points": points, "event_time": moment, "ingested_at": moment,
                  "schema_version": 1, "source_partition": 0}


def pages(*awards):
    return [{"load": load, "body": canonical({"deliveries": [row]})} for load, row in awards]


def refund(refund_id, event_id, points, moment="2026-01-09T12:00:00Z", load=1):
    return {"load": load, "refund_id": refund_id, "event_id": event_id, "points": points, "refunded_at": moment,
            "ingested_at": moment}


def left(raw, refunds):
    """Return the points that are left on each day of each cohort."""
    return {(row["cohort_day"], row["day_number"]): row["net_points"] for row in expected(raw, refunds)["cohort_day"]}


class CalculationTest(unittest.TestCase):
    def test_the_exercise_ends_as_on_paper(self):
        tables = expected(*lab.raw_rows(lab.project_files(), dict.fromkeys(lab.SURPRISES, True)))
        found = defaultdict(dict)
        for row in tables["cohort_day"]:
            found[row["cohort_day"]][row["day_number"]] = row["net_points"]
        self.assertEqual(found, acceptance.LEFT)
        self.assertEqual([(row["cohort_day"], row["players"], row["awards"], row["gross_points"], row["refunded_points"],
                           row["net_points"], row["net_points_per_player"]) for row in tables["cohort_total"]],
                         [("2026-01-04", 1, 3, 13, 5, 8, 8), ("2026-01-05", 2, 5, 35, 5, 30, 15), ("2026-01-07", 1, 1, 7, 0, 7, 7)])

    def test_the_awards_on_paper_are_those_of_the_project(self):
        raw, refunds = lab.raw_rows(lab.project_files(), dict.fromkeys(lab.SURPRISES, True))
        loads = {row["event_id"]: page["load"] for page in reversed(raw) for row in deliveries([page])}
        self.assertEqual({name: (loads[name], row["player"], int(row["event_time"][8:10]), row["points"])
                          for name, row in accepted(raw).items()}, acceptance.AWARDS)
        self.assertEqual([(row["load"], row["event_id"], row["points"]) for row in refunds],
                         [(9, "F", 1), (10, "H", 3), (10, "H", 2), (11, "D", 4)])

    def test_a_day_begins_at_midnight_in_utc(self):
        self.assertEqual(day_of("2026-01-05T23:59:59Z"), "2026-01-05")
        self.assertEqual(day_of("2026-01-06T00:00:00Z"), "2026-01-06")
        self.assertEqual(day_of("2026-01-04T21:00:00Z", 180), "2026-01-05")
        self.assertEqual(day_of("2026-01-04T20:59:59Z", 180), "2026-01-04")
        self.assertEqual(day_of("2026-01-05T10:59:59Z", -660), "2026-01-04")
        raw = pages(award("A", 1, "2026-01-05T23:59:59Z"), award("B", 1, "2026-01-06T00:00:00Z"))
        self.assertEqual(left(raw, []), {("2026-01-05", 0): 10, ("2026-01-05", 1): 10})

    def test_day_numbers_count_calendar_days_and_not_hours(self):
        """One minute lies between these awards, and also between day 0 and day 1."""
        raw = pages(award("A", 1, "2026-01-31T23:59:30Z"), award("B", 1, "2026-02-01T00:00:30Z"))
        self.assertEqual(sorted(left(raw, [])), [("2026-01-31", 0), ("2026-01-31", 1)])

    def test_a_refund_never_moves_a_player_into_another_cohort(self):
        raw = pages(award("A", 1, "2026-01-05T10:00:00Z"), award("B", 1, "2026-01-07T10:00:00Z"))
        self.assertEqual(left(raw, [refund("R1", "A", 10)]), {("2026-01-05", 0): 0, ("2026-01-05", 2): 10})
        self.assertEqual(expected(raw, [refund("R1", "A", 10)])["cohort_total"][0]["players"], 1)

    def test_a_refund_counts_as_long_as_its_award_does(self):
        early = [refund("R1", "A", 4)]
        self.assertEqual([refund["state"] for refund in judged_refunds(early, accepted([]))], ["no award"])
        self.assertEqual(expected([], early)["cohort_day"], [])
        raw = pages(award("A", 1, "2026-01-05T10:00:00Z"), award("B", 1, "2026-01-05T11:00:00Z"))
        self.assertEqual(left(raw, early), {("2026-01-05", 0): 16})
        contradicted = [*raw, *pages(award("A", 1, "2026-01-05T10:00:00Z", points=11))]
        self.assertEqual(left(contradicted, early), {("2026-01-05", 0): 10})

    def test_parts_count_each_and_repeats_once_and_contradictions_never(self):
        raw = pages(award("A", 1, "2026-01-05T10:00:00Z"))
        for refunds, wanted in (
                ([refund("R1", "A", 3), refund("R2", "A", 3)], 4),
                ([refund("R1", "A", 3), {**refund("R1", "A", 3, load=2), "ingested_at": "2026-01-10T00:00:00Z"}], 7),
                ([refund("R1", "A", 3), refund("R1", "A", 4)], 10),
                ([refund("R1", "A", 3), refund("R1", "A", 3, "2026-01-09T12:00:01Z")], 10),
                ([refund("R1", "A", 3), refund("r1", "A", 3)], 4)):
            self.assertEqual(left(raw, refunds), {("2026-01-05", 0): wanted}, refunds)

    def test_a_late_award_takes_its_player_into_an_earlier_cohort(self):
        raw = pages(award("B", 1, "2026-01-07T10:00:00Z"), award("A", 1, "2026-01-05T10:00:00Z", load=2))
        self.assertEqual(sorted(left(raw[:1], [])), [("2026-01-07", 0)])
        self.assertEqual(sorted(left(raw, [])), [("2026-01-05", 0), ("2026-01-05", 2)])


ROW = {"cohort_day": "2026-01-04", "day_number": 0, "players": 1, "awards": 2, "gross_points": 9, "refunded_points": 4,
       "net_points": 5, "build": 3}


def file_of(*rows, names=COLUMNS, end="\n"):
    return "".join(",".join(map(str, values)) + end for values in (names, *([row[name] for name in names] for row in rows)))


def report_of(*days, **changes):
    """An SQL report with these days, and with totals that fit them unless somebody changes the last one."""
    totals = []
    for cohort in dict.fromkeys(row["cohort_day"] for row in days):
        rows = [row for row in days if row["cohort_day"] == cohort]
        sums = {name: sum(row[name] or 0 for row in rows) for name in NUMBERS[1:]}
        players = sum(row["players"] for row in rows if row["day_number"] == 0) or None
        totals.append({"cohort_day": cohort, "players": players, **sums,
                       "net_points_per_player": players and whole(sums["net_points"] / players)})
    if changes:
        totals[-1].update(changes)
    return {"cohort_day": [*days], "cohort_total": totals}


class ExportTest(unittest.TestCase):
    def test_every_form_that_the_readme_allows_says_the_same(self):
        later = {**ROW, "day_number": 2}
        for name, text in {"plain": file_of(ROW, later), "other order": file_of(later, ROW, names=COLUMNS[::-1]),
                           "CRLF": file_of(ROW, later, end="\r\n"), "no end": file_of(ROW, later)[:-1], "CRLF without an end": file_of(ROW, later, end="\r\n")[:-2],
                           "quotes": file_of(ROW, later).replace("2026-01-04", '"2026-01-04"')}.items():
            with self.subTest(form=name):
                self.assertCountEqual(read_export(text), [ROW, later])
        self.assertEqual(read_export(file_of()), [])

    def test_other_files_are_named(self):
        for text, problem in ((file_of(ROW, names=COLUMNS[:-1]), "Its columns are"), (file_of(ROW, names=(*COLUMNS, "build")), "Its columns are"),
                              ("", "no CSV file"), ("\ufeff" + file_of(ROW), "Its columns are"), (file_of(ROW).replace(",", ";"), "Its columns are"),
                              (file_of({**ROW, "net_points": 5.5}), "the row"), (file_of({**ROW, "net_points": "5.0"}), "the row"),
                              (file_of({**ROW, "net_points": ""}), "the row"), (file_of({**ROW, "cohort_day": "04.01.2026"}), "the row"),
                              (file_of(ROW) + "2026-01-05,0\n", "the row"), (file_of(ROW, {**ROW, "build": 4}), "twice"),
                              (file_of(ROW).replace("2026-01-04", '"2026-01-04'), "no CSV file"), (file_of(ROW, end="\r"), "neither all in LF"),
                              (file_of(end="\r\n") + file_of(ROW)[len(file_of()):], "neither all in LF"), (file_of({**ROW, "cohort_day": "2026-02-30"}), "day"),
                              ("\n" + file_of(ROW), "Its columns are"), (file_of(ROW) + "\n", "the row"), (file_of({**ROW, "awards": "٢"}), "the row"),
                              (file_of({**ROW, "net_points": "+5"}), "the row"), (file_of({**ROW, "gross_points": '"9,000"'}), "the row")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, problem):
                read_export(text)

    def test_the_comparison_names_every_number_that_differs(self):
        later = {**ROW, "day_number": 2, "players": 1}
        self.assertEqual(differences(report_of(ROW, later), [later, {**ROW, "build": 9}]), [])
        changed = {**ROW, "refunded_points": 0, "net_points": 9}
        self.assertCountEqual([(row["day_number"], row["metric"], row["in_sql"], row["in_file"]) for row in differences(report_of(ROW, later), [changed, later])], [
            (0, "refunded_points", 4, 0), (0, "net_points", 5, 9), (None, "refunded_points", 8, 4), (None, "net_points", 10, 14)])
        # Without day 0, nobody can tell how many players the cohort has.
        self.assertCountEqual([(row["day_number"], row["metric"], row["in_sql"], row["in_file"]) for row in differences(report_of(later), [])], [
            (day, metric, later[metric], None) for day in (2, None) for metric in COLUMNS[2:7] if (day, metric) != (None, "players")])
        self.assertTrue(differences(report_of(ROW), [ROW, ROW]))
        # Two rows that add up to a day are still not this day.
        nothing = dict.fromkeys(NUMBERS, 0)
        halves = [{**ROW, "gross_points": 0, "refunded_points": 0, "net_points": 0}, {**ROW, **nothing, "gross_points": 9, "refunded_points": 4, "net_points": 5}]
        self.assertEqual({row["day_number"] for row in differences(report_of(ROW), halves)}, {0})
        # SQL reports its totals itself, so they can be wrong although every day is right.
        self.assertEqual(differences(report_of(ROW, later, net_points=18), [ROW, later]), [
            {"cohort_day": "2026-01-04", "day_number": None, "metric": "net_points", "in_sql": 18, "in_file": 10}])

    def test_the_sql_of_the_project_names_the_same_numbers(self):
        later, empty = {**ROW, "day_number": 2, "players": 1}, {**ROW, "cohort_day": "2026-01-05", "net_points": None}
        query = lab.project_files()["reconcile.sql"].decode()
        for number, (report, file) in enumerate((
                (report_of(ROW, later), [later, {**ROW, "build": 9}]), (report_of(ROW, later), [{**ROW, "net_points": 9}, later]),
                (report_of(later), []), (report_of(), [ROW]), (report_of(ROW), [ROW, ROW]), (report_of(ROW, empty), [ROW]),
                (report_of(ROW), [{**ROW, "gross_points": 0, "net_points": 0}, {**ROW, "players": 0, "awards": 0, "refunded_points": 0}]),
                (report_of(ROW, empty, net_points=None), [{**empty, "net_points": 5}, {**ROW, "players": 3}]),
                (report_of(ROW, later, net_points=18), [ROW, later]), (report_of(ROW, later, players=2), [ROW, later]),
                ({**report_of(ROW, later), "cohort_total": []}, [ROW, later]))):
            with self.subTest(case=number), duckdb.connect() as db:
                db.execute("CREATE SCHEMA rewards")
                for table, names, rows in (
                        ("rewards.cohort_day", COLUMNS, report["cohort_day"]), ("rewards.cohort_total", ("cohort_day", *NUMBERS), report["cohort_total"]),
                        ("exported", COLUMNS, file)):
                    db.execute(f"CREATE TABLE {table} (cohort_day DATE, {', '.join(f'{name} BIGINT' for name in names[1:])})")
                    for row in rows:
                        db.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(names))})", [row[name] for name in names])
                cursor = db.execute(query)
                names = [column[0] for column in cursor.description]
                self.assertCountEqual([dict(zip(names, row)) for row in cursor.fetchall()], differences(report, file))

    def test_each_question_of_the_project_notices_its_own_mistake(self):
        right = [ROW, {**ROW, "day_number": 2, "refunded_points": 0, "net_points": 9}]
        moved = [{**right[0], "refunded_points": 0, "net_points": 9}, {**right[1], "refunded_points": 4, "net_points": 5}]
        for report, tests in ((right, []), (moved, ["refunds_stay_on_the_day_of_their_award"]),
                              ([{**right[0], "gross_points": 18, "net_points": 14}, right[1]], ["cohorts_add_up", "each_day_shows_its_awards"]),
                              ([{**right[0], "net_points": 14}, {**right[1], "net_points": 0}], ["refunds_stay_on_the_day_of_their_award"]),
                              ([{**right[0], "players": 2}, right[1]], ["cohorts_start_with_the_first_award", "each_day_shows_its_awards"]),
                              ([{**right[0], "awards": right[0]["awards"] + right[1]["awards"], "gross_points": 18, "net_points": 14}], ["each_day_shows_its_awards"]),
                              ([*right, {**right[1], "day_number": 3, **dict.fromkeys(NUMBERS, 0)}], ["each_day_shows_its_awards"])):
            self.assertEqual(failing_tests(report_of(*report), report_of(*right)), tests)
        self.assertEqual(failing_tests(report_of(*right, net_points_per_player=7), report_of(*right)), ["ratios_come_from_the_totals"])


class FirstArrivalTest(unittest.TestCase):
    def test_the_first_load_of_an_award_does_not_depend_on_the_order_of_the_pages(self):
        twice = [*pages(award("A", 1, "2026-01-04T09:00:00Z", load=2)), *pages(award("A", 1, "2026-01-04T09:00:00Z", load=1))]
        build = {"first_load": 1, "last_load": 2, "full_refresh": False}
        for raw in (twice, twice[::-1]):
            self.assertEqual([row["load"] for row in judge([(build, {}, {})], raw, [])["fct_award"]], [1])


class LargerFeedTest(unittest.TestCase):
    def test_every_recorded_feed_holds_every_difficult_case(self):
        for seed in (request["seed"] for request in acceptance.PLAN["histories"]):
            raw, _, refunds = larger_input(seed)
            loads = {}
            for page in raw:
                for row in deliveries([page]):
                    loads.setdefault(row["event_id"], page["load"])
            awards, contents = accepted(raw), defaultdict(list)
            for row in refunds:
                contents[row["refund_id"]].append(row)
            sure = {row["refund_id"]: row for row in variants(refunds, "refund_id", {"ingested_at", "load"})[0]}
            arrival = {name: min(row["load"] for row in rows) for name, rows in contents.items()}
            known = {name: row for name, row in sure.items() if row["event_id"] in awards}
            whole = {row["event_id"] for row in known.values() if row["points"] == awards[row["event_id"]]["points"]}
            first = {}
            for name, row in sorted(awards.items(), key=lambda entry: entry[1]["event_time"]):
                first.setdefault(row["player"], name)
            several = {row["player"] for name, row in awards.items() if row["event_time"][:10] != awards[first[row["player"]]]["event_time"][:10]}
            parts = defaultdict(list)
            for row in known.values():
                parts[row["event_id"]].append((row["points"], row["refunded_at"]))
            different = {tuple(sorted(key for key in ("event_id", "points", "refunded_at") if len({row[key] for row in rows}) > 1))
                         for rows in contents.values()}
            right = expected(raw, refunds)
            totals, days = right["cohort_total"], {(row["cohort_day"], row["day_number"]) for row in right["cohort_day"]}
            cases = {
                "a refund before its award": any(arrival[name] < loads[row["event_id"]] for name, row in known.items()),
                "a refund that arrives a year after it happened": any(
                    int(row["ingested_at"][:4]) - int(row["refunded_at"][:4]) > 1 for row in refunds),
                "a refund long after its award": any(arrival[name] > loads[row["event_id"]] + 5 for name, row in known.items()),
                "a refund that was sent twice": any(len(contents[name]) > 1 for name in known),
                "a refund with other points": ("points",) in different,
                "a refund with another award": ("event_id",) in different,
                "a refund with another time": ("refunded_at",) in different,
                "a refund that contradicts itself later": any(
                    len({row["load"] for row in rows}) > 1 for name, rows in contents.items() if name not in sure),
                "a refund whose award never arrives": any(row["event_id"] not in loads for row in sure.values()),
                "a refund of an award that contradicts itself": any(
                    row["event_id"] in loads and row["event_id"] not in awards for row in sure.values()),
                "two parts that look alike": any(len(set(found)) < len(found) for found in parts.values()),
                "refund IDs that differ only in the case of a letter": any(
                    name != name.lower() and name.lower() in sure for name in sure),
                "a first award that was taken back completely": any(first[player] in whole for player in several),
                "more points than 32 bits hold": any(row["gross_points"] >= 2**31 for row in totals),
                "an award without points": any(row["points"] == 0 for row in awards.values()),
                "an award that takes points away": any(row["points"] < 0 for row in awards.values()),
                "a ratio that is no whole number": any(row["net_points_per_player"] % 1 for row in totals),
                "a cohort that has nothing left": any(row["net_points"] == 0 for row in totals),
                "a cohort that ends below zero": any(row["net_points"] < 0 for row in totals),
                "an award more than a year after the first one": any(number > 366 for _, number in days),
                "midnight in London in summer": ("2026-07-08", 0) in days and ("2026-07-08", 1) not in days,
                "the end of a leap year": ("2024-12-31", 1) in days, "the end of a February with 29 days": ("2024-02-29", 1) in days,
                "an empty page": not deliveries([page for page in raw if page["load"] == EMPTY]),
                "refunds beside the empty page": any(row["load"] == EMPTY for row in refunds),
                "awards in the last and in the first second of a day": all(
                    awards[f"B{number}b"]["event_time"] == moment for number, moment in enumerate(BORDERS))
                    and day_of(awards["B0a"]["event_time"]) < day_of(awards["B0b"]["event_time"]),
            }
            self.assertEqual([name for name, found in cases.items() if not found], [], f"seed {seed}")
            for event_id, found in parts.items():
                self.assertLessEqual(sum(points for points, _ in found), awards[event_id]["points"], event_id)

    def test_every_recorded_history_changes_what_earlier_reports_have_shown(self):
        for seed in (request["seed"] for request in acceptance.PLAN["histories"]):
            raw, _, refunds = larger_input(seed)
            read, seen, builds = set(), [], larger_history(seed, len(raw))
            kinds = set()
            for build in builds:
                fresh = set(range(build["first_load"], build["last_load"] + 1))
                kinds |= {kind for kind, found in {
                    "skips a load": read and min(fresh) > max(read) + 1, "comes back": read and fresh - read and min(fresh) < max(read),
                    "repeats": fresh <= read, "reads some loads again": fresh & read and fresh - read,
                    "starts again": build.get("full_refresh")}.items() if found}
                read = fresh if build.get("full_refresh") else read | fresh
                rows = [[row for row in rows if row["load"] in read] for rows in (raw, refunds)]
                awards = accepted(rows[0])
                cohorts = {}
                for row in awards.values():
                    cohorts[row["player"]] = min(row["event_time"][:10], cohorts.get(row["player"], "9"))
                seen.append((expected(*rows), cohorts, build.get("full_refresh")))
            self.assertEqual(read, set(range(1, len(raw) + 1)))
            self.assertEqual(kinds, {"skips a load", "comes back", "repeats", "reads some loads again", "starts again"})
            self.assertEqual(seen[0][0]["cohort_day"], [])
            steps = [(one, other) for one, other in zip(seen, seen[1:]) if not other[2]]
            self.assertTrue(any(other[1].get(player, day) < day for one, other in steps for player, day in one[1].items()),
                            "no player moves into an earlier cohort")
            self.assertTrue(any(other[1].get(player, "9") > day for one, other in steps for player, day in one[1].items()),
                            "no player loses the first award to a contradiction")
            for field in ("refunded_points", "gross_points"):
                before = [{(row["cohort_day"], row["day_number"]): row[field] for row in step[0]["cohort_day"]} for step in seen]
                self.assertTrue(any(other.get(place, value) != value for one, other in zip(before, before[1:])
                                    for place, value in one.items()), f"no build changes {field} of a day that was reported before")


class DesignTest(unittest.TestCase):
    def test_a_design_differs_from_the_safe_definition_only_in_its_decision(self):
        files = lab.project_files()
        surprises = json.loads(files["choices.json"])

        def changed(target, source):
            plain = [[line.strip() for line in files[name].decode().splitlines() if line.strip() and not line.strip().startswith(("--", "{#"))]
                     for name in (target, source)]
            return [line[2:] for line in difflib.ndiff(*plain) if line[0] in "+-"]

        for decision in ("day", "refunds"):
            for name, swaps in surprises[decision].items():
                for target, source in swaps.items():
                    with self.subTest(design=name):
                        lines = changed(target, source)
                        self.assertTrue(lines)
                        self.assertLess(len(lines), 40)
        self.assertEqual(changed("models/metrics/cohort_day.sql", "designs/join_first.sql"),
                         ["select event_id, sum(points) as points", "select event_id, points", "group by event_id"])


if __name__ == "__main__":
    unittest.main()
