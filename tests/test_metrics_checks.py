"""Break the metrics project in many ways, and require the acceptance check that is meant to notice.

The SQL of the project, its export job and its supervisor really run. Only dbt is replaced, see metrics_builds.py.
STUDIO_TEST_PART=2/2 judges the second half of the projects, so that two machines can share the work.
"""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from metrics import acceptance as checks
from metrics.lab import project_files
from tests.metrics_support import LocalCase, local, slow
from tests.test_warehouse_checks import shared

DAY, TOTAL, REFUND = "models/metrics/cohort_day.sql", "models/metrics/cohort_total.sql", "models/metrics/refund.sql"
STAGING, DAY_OF, EXPORT = "models/metrics/stg_refund.sql", "macros/day_of.sql", "export.py"
RECONCILE, MAIN = "reconcile.sql", "main.py"
ADD_UP, STARTED, SHOWS, RATIOS, STAY = (f"tests/{name}.sql" for name in (
    "cohorts_add_up", "cohorts_start_with_the_first_award", "each_day_shows_its_awards", "ratios_come_from_the_totals",
    "refunds_stay_on_the_day_of_their_award"))

DESIGN = {"designs": [{"mode": "every_refund", **checks.SAFE}]}
HISTORY = {"histories": [{"mode": "story", "seed": 2}]}  # One clock is enough to show a mistake in SQL.
CLOCKS, ZONES = {"histories": [{"mode": "every_clock", "seed": 2}]}, {"histories": checks.PLAN["histories"][-1:]}
REPEAT, BLOCKED = {**DESIGN, "repeats": checks.PLAN["repeats"]}, {"blocked": checks.PLAN["blocked"]}
STORY = {"stories": checks.PLAN["stories"]}
SESSION, ARRIVAL, JOINED, DROPPED = ({"designs": [{"mode": "every_refund", **checks.SAFE, name: value}]} for name, value in (
    ("day", "session"), ("refunds", "arrival_day"), ("refunds", "join_first"), ("refunds", "drop_award")))
COMPLETE, AGREE, RIGHT, LATE = checks.every_run_is_complete, checks.both_reports_agree, checks.both_reports_match_the_raw_rows, checks.late_refund_changes_only_the_day_of_its_award
UTC, PREDICTED, NAMES = checks.days_do_not_follow_the_clock, checks.every_design_ends_as_predicted, checks.reconciliation_names_every_difference
NOTICED, LARGER, INGESTED = (checks.every_wrong_report_is_noticed, checks.larger_feeds_are_right_after_every_build,
                             checks.points_match_the_ingestion)
ORDER, STOPPED = checks.order_and_repetition_change_nothing, checks.problem_publishes_nothing

COUNTS = "    where state = 'counts'\n    group by event_id\n"
SUMMED = "    select event_id, sum(points) as points\n"
FIRST = "    select player, min(award_day) as cohort_day\n"
AWARD_DAY = "{{ day_of('event_time') }} as award_day"
STATES = """        when count(*) over (partition by refund_id) > 1 then 'contradiction'
        when award.event_id is null then 'no award'
"""
HAPPENED = """left join (
    select award.player, cast(refund.refunded_at as date) as award_day, sum(refund.points) as points
    from {{ ref('refund') }} as refund
    join award using (event_id)
    where refund.state = 'counts'
    group by all
) as taken_back using (player, award_day)
"""
WHEN_IT_COMES = """{{ config(materialized='incremental', incremental_strategy='append') }}
with content as (
    select refund_id, event_id, points, refunded_at, min(ingested_at) as ingested_at
    from {{ ref('stg_refund') }}
    where {{ in_range() }}
"""
ROWS = "    path, rows = Path(path), [dict(zip(COLUMNS, row)) for row in found]\n"
APPENDED = "        rows = [*old, *(row for row in rows if day_of(row) > newest)]\n"
WRITER = '        writer = csv.DictWriter(file, COLUMNS, lineterminator="\\n")\n'
UPSERT = """    if path.exists():
        with path.open(encoding="utf-8", newline="") as file:
            merged = {(row["cohort_day"], row["day_number"]): row for row in csv.DictReader(file)}
        merged.update({(str(row["cohort_day"]), str(row["day_number"])): row for row in rows})
        rows = list(merged.values())
"""
LOCAL_DAY = """    from datetime import UTC, datetime
    rows = [{**row, "cohort_day": datetime(*row["cohort_day"].timetuple()[:3], tzinfo=UTC).astimezone().date()} for row in rows]
"""
BOTH_DAYS = "    AND sql.day_number IS NOT DISTINCT FROM file.day_number\n"
FILE_DAYS = """    SELECT 'file', cohort_day, day_number, players, awards, gross_points, refunded_points, net_points
    FROM exported
"""
SQL_TOTALS = """    SELECT 'sql', cohort_day, NULL, players, awards, gross_points, refunded_points, net_points
    FROM rewards.cohort_total

    UNION ALL
"""
JOBS = "        starts = self.export(jobs)\n"
DAY_NUMBER = "cast(award.award_day - cohort.cohort_day as integer) as day_number"
RATIO = "sum(net_points) / sum(players) filter (where day_number = 0) as net_points_per_player"
WRITE = "        writer.writerows(rows)\n"
NO_COHORT = (TOTAL, "group by cohort_day\n", """group by cohort_day
union all
select date '2026-01-06', null, null, null, null, null, null
where not exists (select 1 from {{ ref('cohort_day') }} where cohort_day = date '2026-01-06')
""")
NO_AWARD = [(DAY, "group by cohort.cohort_day, award.award_day\n", """group by cohort.cohort_day, award.award_day
union all
select date '2026-01-04', 1, null, null, null, null, null, {{ var('build') }}
"""), (EXPORT, "FROM rewards.cohort_day ORDER BY", "FROM rewards.cohort_day WHERE awards > 0 ORDER BY")]

# Each entry: what the project does wrong, the edits, the part of the plan that shows it and the check that must notice.
BROKEN = {
    "takes the last award for the first one": ([(DAY, FIRST, FIRST.replace("min(", "max("))], DESIGN, RIGHT),
    "looks for the first award only among those with points": (
        [(DAY, FIRST + "    from award\n", FIRST + "    from award\n    where points > 0\n")], HISTORY, LARGER),
    "lets a day begin one second late": ([(DAY, AWARD_DAY, "cast(event_time - interval 1 second as date) as award_day")], DESIGN, RIGHT),
    "lets a day begin one second early": ([(DAY, AWARD_DAY, "cast(event_time + interval 1 second as date) as award_day")], HISTORY, LARGER),
    "takes the day of Istanbul on every clock": ([(DAY, AWARD_DAY, "cast(event_time + interval 3 hour as date) as award_day")], DESIGN, RIGHT),
    "takes the day of London": (
        [(DAY, AWARD_DAY, "cast(event_time at time zone 'UTC' at time zone 'Europe/London' as date) as award_day")], HISTORY, LARGER),
    "asks the session for its day": (
        [(DAY_OF, "cast({{ moment }} as date)", "cast({{ moment }} at time zone 'UTC' as date)")], CLOCKS, UTC),
    "counts periods of 24 hours instead of days": (
        [(DAY, FIRST, "    select player, min(award_day) as cohort_day, min(event_time) as first_time\n"),
         (DAY, "    select event_id, player, points,", "    select event_id, player, points, event_time,"),
         (DAY, "cast(award.award_day - cohort.cohort_day as integer) as day_number",
          "cast(floor(date_diff('minute', cohort.first_time, award.event_time) / 1440) as integer) as day_number"),
         (DAY, "group by cohort.cohort_day, award.award_day", "group by all")], DESIGN, RIGHT),
    "subtracts the days of two months": ([(DAY, DAY_NUMBER, "cast(day(award.award_day) - day(cohort.cohort_day) as integer) as day_number")], HISTORY, LARGER),
    "forgets the awards after a month": (
        [(DAY, "group by cohort.cohort_day, award.award_day\n", "group by cohort.cohort_day, award.award_day\nhaving award.award_day - cohort.cohort_day <= 30\n")],
        HISTORY, LARGER),
    "books a refund on the day on which it happened": (
        [(DAY, "left join taken_back using (event_id)\n", HAPPENED)], HISTORY, LARGER),
    "takes a refund back from every award of its day": (
        [(DAY, "    cast(coalesce(sum(taken_back.points), 0) as bigint) as refunded_points,", "    cast(coalesce(max(taken_back.points), 0) as bigint) as refunded_points,")],
        HISTORY, LARGER),
    "stops a day at zero points": (
        [(DAY, "    cast(sum(award.points) - coalesce(sum(taken_back.points), 0) as bigint) as net_points,",
          "    cast(greatest(sum(award.points) - coalesce(sum(taken_back.points), 0), 1) as bigint) as net_points,")], DESIGN, RIGHT),
    "removes an award that is refunded completely": (
        [(DAY, "left join taken_back using (event_id)\n", "left join taken_back using (event_id)\nwhere award.points > coalesce(taken_back.points, 0)\n")],
        DESIGN, LATE),
    "counts only the largest part of a refund": ([(DAY, SUMMED, SUMMED.replace("sum(", "max("))], DESIGN, LATE),
    "loses awards that nobody has refunded": ([(DAY, "left join taken_back", "join taken_back")], DESIGN, RIGHT),
    "forgets cohorts that have nothing left": (
        [(DAY, "group by cohort.cohort_day, award.award_day\n", "group by cohort.cohort_day, award.award_day\nhaving net_points > 0\n")], DESIGN, RIGHT),
    "counts a player once for each award": ([(DAY, "count(distinct award.player)", "count(award.player)")], DESIGN, RIGHT),
    "no longer counts players whose awards are refunded, except for the last one": (
        [(DAY, "count(distinct award.player) as players",
          "greatest(count(distinct award.player) filter (where award.points > coalesce(taken_back.points, 0)), 1) as players")], HISTORY, LARGER),
    "counts refunds that contradict themselves": ([(REFUND, STATES.splitlines(True)[0], "")], HISTORY, LARGER),
    "believes the last content of a contradictory refund": (
        [(REFUND, "        when count(*) over (partition by refund_id) > 1 then", "        when row_number() over (partition by refund_id order by refunded_at desc, content.points desc, event_id) > 1 then")],
        HISTORY, LARGER),
    "sees contradictions only in the points": (
        [(REFUND, "    select refund_id, event_id, points, refunded_at, min", "    select refund_id, min(event_id) as event_id, points, min(refunded_at) as refunded_at, min"),
         (REFUND, "    group by refund_id, event_id, points, refunded_at\n", "    group by refund_id, points\n")], HISTORY, LARGER),
    "overlooks a refund that differs by one second": (
        [(STAGING, "    strptime(refunded_at, '%Y-%m-%dT%H:%M:%SZ') as refunded_at,",
          "    date_trunc('minute', strptime(refunded_at, '%Y-%m-%dT%H:%M:%SZ')) as refunded_at,")], HISTORY, LARGER),
    "takes a repeated refund for a contradiction": (
        [(REFUND, "    group by refund_id, event_id, points, refunded_at\n", "    group by refund_id, event_id, points, refunded_at, load\n")], HISTORY, LARGER),
    "counts a repeated refund twice": (
        [(REFUND, "    group by refund_id, event_id, points, refunded_at\n", "    group by refund_id, event_id, points, refunded_at, load\n"),
         (REFUND, STATES.splitlines(True)[0], "")], HISTORY, LARGER),
    "counts two parts that look alike once": ([(DAY, SUMMED, SUMMED.replace("sum(", "sum(distinct "))], HISTORY, LARGER),
    "ignores the case of a refund ID": ([(STAGING, "    refund_id,\n", "    lower(refund_id) as refund_id,\n")], HISTORY, LARGER),
    "judges a refund only when it arrives": (
        [(REFUND, "with content as (\n    select refund_id, event_id, points, refunded_at, min(ingested_at) as ingested_at\n    from {{ ref('stg_refund') }}\n", WHEN_IT_COMES)],
        HISTORY, LARGER),
    "counts refunds that wait for their award as if it were there": (
        [(REFUND, "        when award.event_id is null then 'no award'\n", "")], HISTORY, LARGER),
    "reads every refund in every build": ([(STAGING, "where {{ in_range() }}", "where load > 0")], HISTORY, LARGER),
    "forgets the refunds of earlier builds": ([(STAGING, "materialized='incremental'", "materialized='table'")], DESIGN, RIGHT),
    "keeps the old refunds when it starts again": (
        [(STAGING, "materialized='incremental',", "materialized='incremental', full_refresh=false,")], HISTORY, LARGER),
    "keeps only one refund for each award": ([(STAGING, "unique_key='load'", "unique_key='event_id'")], HISTORY, LARGER),
    "adds up the players of several days": (
        [(TOTAL, "    cast(sum(players) filter (where day_number = 0) as bigint) as players,", "    cast(sum(players) as bigint) as players,")], DESIGN, RIGHT),
    "averages the ratios of the days": (
        [(TOTAL, "sum(net_points) / sum(players) filter (where day_number = 0) as", "avg(net_points / players) as")], DESIGN, RIGHT),
    "reports a cohort that does not exist, without a number": ([NO_COHORT], DESIGN, RIGHT),
    "overlooks a cohort without a number": ([NO_COHORT, (RATIOS, "net_points_per_player is null\n    or ", "")], DESIGN, NOTICED),
    "reports a day without awards, without a number": (NO_AWARD, DESIGN, RIGHT),
    "overlooks a day without a number": ([*NO_AWARD, (SHOWS, "earned.awards is null\n    or ", "")], DESIGN, NOTICED),
    "counts the days from 1": ([(DAY, DAY_NUMBER, "cast(award.award_day - cohort.cohort_day + 1 as integer) as day_number")], DESIGN, RIGHT),
    "stops a ratio at zero": ([(TOTAL, RATIO, RATIO.replace("sum(net_points)", "greatest(sum(net_points), 0)"))], HISTORY, LARGER),
    "has no ratio for a cohort that has nothing left": ([(TOTAL, RATIO, RATIO.replace("sum(net_points)", "nullif(sum(net_points), 0)"))], HISTORY, LARGER),
    "reports other totals than its days": (
        [(TOTAL, "cast(sum(net_points) as bigint) as net_points", "cast(sum(gross_points) as bigint) as net_points")], DESIGN, RIGHT),
    "rounds the ratio": ([(TOTAL, "sum(net_points) / sum(players) filter (where day_number = 0) as",
                           "round(sum(net_points) / sum(players) filter (where day_number = 0), 2) as")], HISTORY, LARGER),
    "counts points in 32 bits": ([(DAY, "cast(sum(award.points) as bigint) as gross_points", "cast(least(sum(award.points), 2147483647) as bigint) as gross_points")],
                                 HISTORY, INGESTED),
    "says that every row is from the first build": ([(DAY, "{{ var('build') }} as build", "1 as build")], DESIGN, RIGHT),

    "writes the names of the columns only": ([(EXPORT, "        writer.writerows(rows)\n", "")], DESIGN, AGREE),
    "exports only cohorts that are new": ([(EXPORT, 'if export == "append" and path.exists():', "if path.exists():"),
                                           (EXPORT, "newest = max(map(day_of, old), default=date.min)", 'newest = max((row["cohort_day"] for row in old), default="")'),
                                           (EXPORT, "if day_of(row) > newest)]", 'if str(row["cohort_day"]) > newest)]')], DESIGN, AGREE),
    "keeps rows of cohorts that no longer exist": ([(EXPORT, ROWS, ROWS + UPSERT)], HISTORY, LARGER),
    "exports the day of the computer": ([(EXPORT, ROWS, ROWS + LOCAL_DAY)], CLOCKS, UTC),
    "exports only days with points left": ([(EXPORT, ROWS, ROWS + '    rows = [row for row in rows if row["net_points"]]\n')], DESIGN, AGREE),
    "exports no points below zero": (
        [(EXPORT, ROWS, ROWS + '    rows = [{**row, "net_points": max(0, row["net_points"])} for row in rows]\n')], ARRIVAL, PREDICTED),
    "exports only the days of the older calendar": (
        [(EXPORT, "FROM rewards.cohort_day ORDER BY", "FROM rewards.cohort_day WHERE cohort_day + day_number < DATE '2026-02-01' ORDER BY")], HISTORY, AGREE),
    "loses the last row": ([(EXPORT, "        writer.writerows(rows)\n", "        writer.writerows(rows[:-1])\n")], DESIGN, AGREE),
    "swaps two columns": ([(EXPORT, ROWS, ROWS + '    rows = [{**row, "gross_points": row["net_points"], "net_points": row["gross_points"]} for row in rows]\n')],
                          DESIGN, AGREE),
    "reads a file in any form": ([(MAIN, "            check_form(file)\n", ""), (EXPORT, WRITER, WRITER.replace("\\n", "\\r"))], DESIGN, AGREE),
    "reads a file without the names of its columns": (
        [(EXPORT, "        writer.writeheader()\n", '        file.write("a,b,c,d,e,f,g,h\\n")\n'), (MAIN, "            check_form(file)\n", ""),
         (MAIN, "header = true, ", "header = true, names = ['cohort_day', 'day_number', 'players', 'awards', 'gross_points', 'refunded_points', 'net_points', 'build'], ")],
        HISTORY, LARGER),
    "does not write again while a file is there": ([(EXPORT, "    path, rows = Path(path),", "    if Path(path).exists():\n        return\n    path, rows = Path(path),")],
                                                   DESIGN, AGREE),
    "writes the wrong month when it appends": (
        [(EXPORT, APPENDED, APPENDED + '        rows = [{**row, "cohort_day": str(row["cohort_day"]).replace("-01-", "-02-")} for row in rows]\n')], DESIGN, PREDICTED),
    "never appends anything": ([(EXPORT, APPENDED, "        rows = old\n")], DESIGN, PREDICTED),
    "says for old rows that they are from this build": (
        [(EXPORT, APPENDED, APPENDED + '        rows = [{**row, "build": found[0][-1]} for row in rows]\n')], DESIGN, PREDICTED),

    "compares only the totals": ([(RECONCILE, "WHERE sql.value IS DISTINCT FROM file.value", "WHERE sql.value IS DISTINCT FROM file.value AND coalesce(sql.day_number, file.day_number) IS NULL")], DESIGN, NAMES),
    "compares only the days": ([(RECONCILE, "WHERE sql.value IS DISTINCT FROM file.value", "WHERE sql.value IS DISTINCT FROM file.value AND coalesce(sql.day_number, file.day_number) IS NOT NULL")], DESIGN, NAMES),
    "forgets the totals of SQL": ([(RECONCILE, SQL_TOTALS, "")], DESIGN, NAMES),
    "compares only the points that are left": (
        [(RECONCILE, "metric IN (players, awards, gross_points, refunded_points, net_points)", "metric IN (net_points)")], DESIGN, NAMES),
    "overlooks what only the file holds": ([(RECONCILE, "FULL JOIN", "LEFT JOIN")], SESSION, NAMES),
    "overlooks what only SQL holds": ([(RECONCILE, "FULL JOIN", "RIGHT JOIN")], SESSION, NAMES),
    "never compares totals, because they have no day": ([(RECONCILE, BOTH_DAYS, "    AND sql.day_number = file.day_number\n")], DESIGN, NAMES),
    "accepts small differences": ([(RECONCILE, "WHERE sql.value IS DISTINCT FROM file.value", "WHERE abs(coalesce(sql.value, 0) - coalesce(file.value, 0)) > 4")], DESIGN, NAMES),
    "overlooks a number that is missing": ([(RECONCILE, "WHERE sql.value IS DISTINCT FROM file.value", "WHERE sql.value <> file.value")], SESSION, NAMES),
    "adds up players of several days in the comparison": ([(RECONCILE, "sum(players) FILTER (WHERE day_number = 0)", "sum(players)")], SESSION, NAMES),

    "tests only the number of awards": (
        [(ADD_UP, "where reported.awards <> earned.awards\n", "where false\n"), (ADD_UP, "    or reported.gross_points <> earned.points\n", ""),
         (ADD_UP, "    or reported.net_points <> earned.points - taken_back.points\n", "")], JOINED, NOTICED),
    "tests the cohorts against themselves": (
        [(STARTED, "    from (select player, min(date_key) as cohort_day from {{ ref('fct_award') }} group by player)\n    group by cohort_day\n",
          "    from (select cohort_day, unnest(range(players)) from {{ ref('cohort_day') }} where day_number = 0)\n    group by cohort_day\n")], DROPPED, NOTICED),
    "no longer tests the awards of each day": (
        [(SHOWS, "    group by cohort_day, date_key\n)\n", "    group by cohort_day, date_key\n    having false\n)\n"), (SHOWS, "full join", "join")], DROPPED, NOTICED),
    "tests refunds only as a total": ([(STAY, "select cohort_day, day_number\nfrom taken_back\n", "select 1 where (select sum(points) from taken_back) <> (select sum(refunded_points) from {{ ref('cohort_day') }})\n-- "),
                                       (STAY, "full join {{ ref('cohort_day') }} as reported using (cohort_day, day_number)\nwhere coalesce(taken_back.points, 0) <> coalesce(reported.refunded_points, 0)\n    or reported.net_points", "-- reported.net_points")], ARRIVAL, NOTICED),
    "leaves out a test": ([("models/metrics/metrics.yml", "        data_tests: [unique, not_null]\n", "        data_tests: [unique]\n")], DESIGN, NOTICED),

    "starts every job on the clock of the warehouse": ([(MAIN, '"TZ": CLOCKS[clock]', '"TZ": "UTC"')], ZONES, UTC),
    "starts the jobs of the design on one clock": ([(MAIN, '"TZ": CLOCKS[clock]', '"TZ": "UTC"')], SESSION, PREDICTED),
    "exports before it builds": (
        [(MAIN, JOBS, ""), (MAIN, "        tests = warehouse.test_results(", "        starts = self.export(jobs) if self.path.exists() and number > 1 else Counter()\n        tests = warehouse.test_results("),
         (MAIN, "        status, said = warehouse.apart(read,", "        starts = starts or self.export(jobs)\n        status, said = warehouse.apart(read,")], DESIGN, AGREE),
    "shows the file of another job": ([(MAIN, '"text": self.file((clock, export)).read_bytes()', '"text": self.file((clock, "replace")).read_bytes()')], DESIGN, NAMES),
    "lets every refund arrive, whatever was chosen": ([(MAIN, 'if row["refund_id"] not in never]', "if row]")], DESIGN, RIGHT),
    "keeps the raw rows in one order": (
        [(MAIN, "OFFERED = {", "warehouse.seed = 42\nOFFERED = {")], REPEAT, ORDER),
    "does not start a job twice": ([(MAIN, 'range(1 + parameters["start_twice"])', "range(1)")], REPEAT, COMPLETE),
    "shows the first file again when it tells one story": (
        [(MAIN, '        yield {}, place.build(number, [(parameters["clock"], parameters["export"])], **build)\n', """        said = place.build(number, [(parameters["clock"], parameters["export"])], **build)
        first = said[2][0]["text"] if number == 1 else first
        said[2][0]["text"] = first
        yield {}, said
""")], BLOCKED, AGREE),
    "shows only what one computer has exported": ([(MAIN, "        exports += [{\"step\": step, **file} for file in files]\n", "        exports += [{\"step\": step, **file} for file in files[:2]]\n")], ARRIVAL, COMPLETE),
    "starts again in an empty warehouse": ([(MAIN, '"full_refresh": full_refresh}\n', '"full_refresh": True}\n')], DROPPED, COMPLETE),
    "publishes the reports of the first build": ([(MAIN, "reports[-1][name]", "reports[0][name]")], BLOCKED, STOPPED),
    "shows the differences of the first file": ([(MAIN, 'exports[-1]["differences"]', 'exports[0]["differences"]')], STORY, COMPLETE),
    "tells a single story always on the same clock": (
        [(MAIN, '[(parameters["clock"], parameters["export"])]', '[("istanbul", parameters["export"])]')], STORY, COMPLETE),
    "lets every refund arrive in a single story": (
        [(MAIN, """    place = Reports("story", project)
    place.fill(arrived(parameters))
    for number, build in plan:
        yield {}, place.build(number, [(parameters["clock"]""", """    place = Reports("story", project)
    place.fill(arrived(dict.fromkeys(SURPRISES, True)))
    for number, build in plan:
        yield {}, place.build(number, [(parameters["clock"]""")], STORY, COMPLETE),
    "shows the last report beside every kind of run": ([(MAIN, '    if parameters["mode"] == "story":\n', "    if True:\n")], DESIGN, COMPLETE),
    "publishes if the last file is right": (
        [(MAIN, 'sum(len(file["differences"]) for file in files)', 'len(files[-1]["differences"])')], BLOCKED, STOPPED),
    "publishes although the reports differ": (
        [(MAIN, 'if parameters["stop_on_failed_test"] and (wrong :=', "if (wrong := 0 *")], BLOCKED, STOPPED),
    "adds up the totals of SQL itself": (
        [(RECONCILE, SQL_TOTALS, """    SELECT 'sql', cohort_day, NULL, sum(players) FILTER (WHERE day_number = 0), sum(awards), sum(gross_points),
        sum(refunded_points), sum(net_points)
    FROM rewards.cohort_day
    GROUP BY cohort_day

    UNION ALL
""")], BLOCKED, STOPPED),
    "reads a file that holds a day twice": ([(MAIN, ", PRIMARY KEY (cohort_day, day_number))", ")")], BLOCKED, STOPPED),
    "looks at the last build only before it publishes": (
        [(MAIN, 'if parameters["stop_on_failed_test"] and (wrong :=', 'if number == 4 and parameters["stop_on_failed_test"] and (wrong :=')], BLOCKED, STOPPED),
    "only warns if the sums differ": ([(ADD_UP, "-- The cohorts hold every award", "{{ config(severity='warn') }}\n-- The cohorts hold every award")], BLOCKED, STOPPED),
    "stops for a failed test of the last build only": (
        [("warehouse_builds.py", 'if failed := sorted(name for name, result, _ in results if result == "fail"):',
          'if (failed := sorted(name for name, result, _ in results if result == "fail")) and build == "Build 4":')], BLOCKED, STOPPED),
    "reads the numbers of a file with their types": ([(MAIN, "            check_form(file)\n", "")], BLOCKED, STOPPED),
    "publishes although a test has failed": ([("warehouse_builds.py", 'if failed := sorted(name for name, result, _ in results if result == "fail"):',
                                               'if failed := sorted(name for name, result, _ in results if result == "never"):')], BLOCKED, STOPPED),
}
# Programs whose numbers nobody can read, although a reader that is less careful would accept most of them. The run must end there.
UNREADABLE = {
    "counts no player whose awards are refunded": (
        [(DAY, "count(distinct award.player) as players",
          "count(distinct award.player) filter (where award.points > coalesce(taken_back.points, 0)) as players")], HISTORY, "not JSON compliant: nan"),
    "forgets that a year can have 366 days": (
        [(DAY, DAY_NUMBER, "cast(365 * (year(award.award_day) - year(cohort.cohort_day)) + dayofyear(award.award_day) - dayofyear(cohort.cohort_day) as integer) as day_number")],
        HISTORY, 'duplicate key "2024-12-31, 0"'),
    "gives each player a row of its own": ([(DAY, "group by cohort.cohort_day, award.award_day\n", "group by cohort.cohort_day, award.award_day, award.player\n")], DESIGN, "duplicate key"),
    "exports a row twice": ([(EXPORT, WRITE, "        writer.writerows([*rows, *rows[:1]])\n")], DESIGN, "duplicate key"),
    "appends the newest day again at every start": ([(EXPORT, "day_of(row) > newest", "day_of(row) >= newest")], REPEAT, "duplicate key"),
    "writes half a point": ([(EXPORT, WRITE, WRITE.replace("rows)", '{**row, "net_points": f"{row[\'net_points\']}.4"} for row in rows)'))], DESIGN, "holds the row '2026-01-04,0,1,1,4,0,4.4,1'"),
    "writes points with a decimal point": (
        [(EXPORT, WRITE, WRITE.replace("rows)", '{**row, "net_points": float(row["net_points"])} for row in rows)'))], DESIGN, "holds the row '2026-01-04,0,1,1,4,0,4.0,1'"),
    "leaves out the zeros": ([(EXPORT, WRITE, WRITE.replace("rows)", '{**row, "refunded_points": row["refunded_points"] or None} for row in rows)'))], DESIGN, "holds the row '2026-01-04,0,1,1,4,,4,1'"),
    "writes a row without numbers": ([(EXPORT, WRITE, WRITE + "        writer.writerows({**row, **dict.fromkeys(COLUMNS[2:7])} for row in rows[:1])\n")], DESIGN, "holds the row '2026-01-04,0,,,,,,1'"),
    "writes the time of a day": ([(EXPORT, WRITE, WRITE.replace("rows)", '{**row, "cohort_day": f"{row[\'cohort_day\']} 23:59:59"} for row in rows)'))], DESIGN, "holds the row '2026-01-04 23:59:59,0,"),
    "names a column twice": (
        [(EXPORT, WRITER, '        writer = csv.writer(file, lineterminator="\\n")\n'), (EXPORT, "        writer.writeheader()\n", '        writer.writerow([*COLUMNS, "net_points"])\n'),
         (EXPORT, WRITE, "        writer.writerows([*row.values(), 0] for row in rows)\n")], DESIGN, "The first line of the file is"),
    "ends its lines in CR": ([(EXPORT, WRITER, WRITER.replace("\\n", "\\r"))], DESIGN, "neither all in LF nor all in CRLF"),
    "leaves a line empty": ([(EXPORT, WRITE, '        file.write("\\n")\n' + WRITE)], DESIGN, "holds the row ''"),
    "begins its file with a byte order mark": ([(EXPORT, 'unfinished.open("w", encoding="utf-8", newline="")', 'unfinished.open("w", encoding="utf-8-sig", newline="")')], DESIGN, "The first line of the file is"),
    "adds a column to the file": ([(EXPORT, WRITER, '        writer = csv.DictWriter(file, [*COLUMNS, "note"], lineterminator="\\n")\n')], DESIGN, "The first line of the file is"),
    "puts a title above the columns": ([(EXPORT, "        writer.writeheader()\n", '        file.write("Cohorts\\n")\n        writer.writeheader()\n')], DESIGN, "The first line of the file is 'Cohorts'"),
}
COPY = """def write(database, path, export):
    unfinished = Path(path).with_suffix(".unfinished")
    with duckdb.connect(database, read_only=True) as db:
        if export == "append" and Path(path).exists():
            columns = {name: "DATE" if name == "cohort_day" else "BIGINT" for name in COLUMNS}
            old = f"read_csv('{path}', header = true, columns = {columns})"
            newest = f"(SELECT max(cohort_day + day_number::INTEGER) FROM {old})"
            query = f"FROM {old} UNION ALL FROM (SELECT {', '.join(COLUMNS)} FROM rewards.cohort_day WHERE cohort_day + day_number > {newest})"
        else:
            query = f"SELECT {', '.join(COLUMNS)} FROM rewards.cohort_day"
        db.execute(f"COPY ({query}) TO '{unfinished}' (HEADER, DELIMITER ',')")
    os.replace(unfinished, path)


def write_by_hand(database, path, export):
"""
# Projects whose cohorts are right, but the choice `session` can no longer make them wrong. The README names the rule.
BLAMED = {
    "names the zone of its session": [(EXPORT, "    with duckdb.connect(database, read_only=True) as db:\n", "    with duckdb.connect(database, read_only=True) as db:\n        db.execute(\"SET TimeZone = 'UTC'\")\n")],
    "writes the cast itself": [(DAY, AWARD_DAY, "cast(event_time as date) as award_day")],
    "takes the day from the star schema": [(DAY, AWARD_DAY, "date_key as award_day")],
    "stores the cohorts in a table": [
        (DAY, "-- One row for each cohort and each day", "{{ config(materialized='table') }}\n-- One row for each cohort and each day"),
        (REFUND, "-- One row for each different content", "{{ config(materialized='table') }}\n-- One row for each different content")],
}
# Projects that say the same in another way. Every check must still pass, with the whole plan.
HARMLESS = {
    "names the zone twice": [(DAY_OF, "cast({{ moment }} as date)", "cast({{ moment }} at time zone 'UTC' at time zone 'UTC' as date)")],
    "writes its functions in capitals": [
        (DAY, SUMMED, SUMMED.replace("sum(", "SUM(")), (DAY, "count(distinct award.player)", "COUNT(DISTINCT award.player)"), (TOTAL, "sum(net_points) / sum(players) filter (where day_number = 0)", "SUM(net_points) / SUM(players) FILTER (WHERE day_number = 0)")],
    "counts the days with a function": [(DAY, DAY_NUMBER, "cast(date_diff('day', cohort.cohort_day, award.award_day) as integer) as day_number")],
    "finds the first award with a window": [
        (DAY, FIRST + "    from award\n    group by player\n", "    select distinct player, first_value(award_day) over (partition by player order by award_day, event_id) as cohort_day\n    from award\n")],
    "adds up refunds before it looks for awards": [
        (DAY, "    from {{ ref('refund') }}\n" + COUNTS, "    from (select distinct refund_id, event_id, points from {{ ref('refund') }} where state = 'counts')\n    group by event_id\n")],
    "keeps a refund twice in the staging table": [(STAGING, "'delete+insert', unique_key='load'", "'append'")],
    "adds a column to the cohorts": [(DAY, "    {{ var('build') }} as build\n", "    {{ var('build') }} as build,\n    date_trunc('week', cohort.cohort_day) as cohort_week\n")],
    "has one more model and one more test": [
        ("models/metrics/cohort_week.sql", "", "select date_trunc('week', cohort_day) as cohort_week, sum(net_points) as net_points\nfrom {{ ref('cohort_day') }}\ngroup by all\n"),
         ("tests/weeks_add_up.sql", "", "select 1 where (select sum(net_points) from {{ ref('cohort_week') }}) <> (select sum(net_points) from {{ ref('cohort_day') }})\n")],
    "writes the file in another form": [
        (EXPORT, WRITER, '        writer = csv.DictWriter(file, COLUMNS[::-1], lineterminator="\\r\\n", quoting=csv.QUOTE_ALL)\n'),
         (EXPORT, "        writer.writerows(rows)\n", "        writer.writerows(rows[::-1])\n")],
    "lets DuckDB write the file": [(EXPORT, "def write(database, path, export):\n", COPY)],
    "writes in the place of the file": [(EXPORT, "    os.replace(unfinished, path)\n", "    path.write_bytes(unfinished.read_bytes())\n")],
    "adds up the rows of a day before it compares them": [  # There is only one row for each day.
        (RECONCILE, FILE_DAYS, """    SELECT 'file', cohort_day, day_number, sum(players), sum(awards), sum(gross_points), sum(refunded_points), sum(net_points)
    FROM exported
    GROUP BY cohort_day, day_number
""")],
    "publishes one more table": [(MAIN, "    write_rows(\"builds/part-00000.jsonl\", builds)\n",
                                    "    write_rows(\"builds/part-00000.jsonl\", builds)\n    write_rows(\"notes/part-00000.jsonl\", [{\"note\": \"All builds are done.\"}])\n")],
    "compares in another order": [(RECONCILE, "ORDER BY ALL\n", "ORDER BY metric DESC, cohort_day DESC\n")],
    "compares missing days as well": [
        (RECONCILE, "FULL JOIN (SELECT * FROM number WHERE report = 'file') AS file\n", "FULL JOIN (SELECT * FROM number WHERE report <> 'sql') AS file\n"),
         (RECONCILE, BOTH_DAYS, "    AND coalesce(sql.day_number, -1) = coalesce(file.day_number, -1)\n")],
}


# The gate says the same sentences, but its error has a file of its own.
HARMLESS["keeps its error in another file"] = [
    ("gate.py", "", "class NotPublished(RuntimeError):\n    pass\n"), (MAIN, "import warehouse_builds as warehouse\n", "import gate\nimport warehouse_builds as warehouse\n"),
    (MAIN, 'raise RuntimeError(f"{name} is not published, because', 'raise gate.NotPublished(f"{name} is not published, because')]


def edited(edits):
    """Replace a text that a file contains once, or add a file that the project does not have."""
    files = project_files()
    for file, old, new in edits:
        if not old:
            files[file] = files.get(file, b"") + new.encode()
            continue
        if files[file].count(old.encode()) != 1:
            raise AssertionError(f"{file} does not contain this once: {old!r}")
        files[file] = files[file].replace(old.encode(), new.encode())
    return files


class EditTest(unittest.TestCase):
    def test_every_check_has_a_project_to_notice(self):
        self.assertEqual({check for _, _, check in BROKEN.values()}, {*checks.CHECKS})

    def test_every_edit_still_fits_the_project(self):
        for name, edits in {**{name: edits for name, (edits, *_) in {**BROKEN, **UNREADABLE}.items()}, **HARMLESS, **BLAMED}.items():
            with self.subTest(project=name):
                self.assertNotEqual(edited(edits), project_files())


@slow
class BrokenProgramTest(LocalCase):
    def problems(self, plan, files=None):
        return {name: problems for name, problems in checks.assess(self.record(plan, files)).items() if problems}

    def each(self, judge, names):
        names = shared(names)
        with ThreadPoolExecutor(4) as pool:
            yield from zip(names, pool.map(judge, names), strict=True)

    def test_the_real_project_passes_the_same_checks(self):
        for plan in shared([REPEAT | HISTORY | BLOCKED, SESSION | CLOCKS | STORY, ZONES, ARRIVAL, JOINED, DROPPED]):
            self.assertEqual(self.problems(plan), {})

    def test_every_broken_project_is_noticed_by_its_check(self):
        """A run that breaks off proves nothing, so it is an error here."""
        def judge(name):
            edits, plan, check = BROKEN[name]
            try:
                return list(check(self.record(plan, edited(edits)))), None
            except RuntimeError as error:
                return [], error

        for name, (problems, error) in self.each(judge, list(BROKEN)):
            with self.subTest(project=name):
                self.assertIsNone(error)
                self.assertTrue(problems, "The check did not notice.")

    def test_a_run_ends_at_a_file_that_a_careless_reader_would_accept(self):
        def judge(name):
            edits, plan, _ = UNREADABLE[name]
            try:
                self.record(plan, edited(edits))
            except RuntimeError as error:
                return str(error)

        for name, said in self.each(judge, list(UNREADABLE)):
            with self.subTest(project=name):
                self.assertIn(UNREADABLE[name][2], said or "The run did not end.")

    def test_other_correct_projects_pass_as_well(self):
        """Judge them as the command does: with the whole plan, and with every rule for the evidence."""
        def recorded(name):
            with tempfile.TemporaryDirectory() as root:
                return checks.record(root, local, checks.PLAN, edited(HARMLESS[name]))

        for name, evidence in self.each(recorded, list(HARMLESS)):
            with self.subTest(project=name), patch.object(checks, "project_files", lambda: edited(HARMLESS[name])):
                checks.validate_evidence(evidence)

    def test_a_project_that_no_choice_makes_wrong_is_blamed_for_nothing_else(self):
        for name, found in self.each(lambda name: self.problems(checks.PLAN, edited(BLAMED[name])), list(BLAMED)):
            with self.subTest(project=name):
                self.assertEqual({*found}, {UTC.__name__, PREDICTED.__name__})


if __name__ == "__main__":
    unittest.main()
