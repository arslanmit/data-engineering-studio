"""Break the warehouse project in many ways, and require the acceptance check that is meant to notice.

STUDIO_TEST_PART=2/3 judges the second third of the projects, so that several machines can share the work.
"""

import functools
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from tests.warehouse_support import LocalCase, dbt_python, needs_dbt
from tests.workspace_support import ROOT
from warehouse import acceptance as checks
from warehouse.lab import project_files

MAIN, MACROS, PROJECT = "main.py", "macros/increments.sql", "dbt_project.yml"
PLAYER, AWARD, NEWS = "models/dim_player.sql", "models/fct_award.sql", "models/news.sql"
DELIVERY, MOVE, VARIANT = "models/stg_delivery.sql", "models/stg_move.sql", "models/award_variant.sql"
TEAMS, QUARANTINE, DATES = "models/team_points.sql", "models/quarantine.sql", "models/dim_date.sql"

LEAD = "lead(valid_from, 1, timestamp '9999-12-31') over (partition by player order by valid_from)"
SOUND = """(valid_from < valid_to) is not true
    or valid_from is distinct from expected_from
    or valid_to is distinct from expected_to"""

STORY = {"mode": "story", **checks.SAFE}
DESIGN, HISTORY = {"designs": [STORY]}, {"histories": checks.PLAN["histories"][1:2]}
MERGE = {"designs": [{**STORY, "awards": "merge", "versions": "close_current"}]}
WITHDRAWN = {"designs": [{**STORY, "late_award": False}]}  # Player 5 loses the only award.
KILLS = {"kills": [{"mode": "crash_map", "first_kill": 37, "last_kill": 47}]}  # the end of the build
REPEAT = {**DESIGN, "repeats": checks.PLAN["repeats"]}
BLOCKED, INGESTION = {"blocked": checks.PLAN["blocked"]}, {**DESIGN, "ingestion": checks.PLAN["ingestion"]}
AGREE, LARGER, TOUCH = (checks.full_refresh_and_backfill_agree, checks.larger_feeds_agree_after_every_build,
                        checks.builds_touch_only_what_is_new)
VERSIONS, KEYS, TOTALS = checks.versions_follow_each_other, checks.awards_have_valid_keys, checks.totals_match_the_ingestion
PREDICTED, NOTICED = checks.every_design_ends_as_predicted, checks.every_wrong_warehouse_is_noticed
REPAIRED = checks.killed_builds_are_repaired_by_repeating_them

# Each entry: what the project does wrong, the edits, the part of the plan that shows it and the check that must notice.
BROKEN = {
    "reads every page in every build": (
        [(DELIVERY, "where {{ in_range() }}", "where load > 0")], HISTORY, LARGER),
    "reads every move in every build": (
        [(MOVE, "where {{ in_range() }}", "where load > 0")], HISTORY, LARGER),
    "reads one load too few": (
        [(MACROS, "{{ var('last_load') }}", "{{ var('last_load') }} - (load > 1)::int")], DESIGN, AGREE),
    "ignores the case of an event ID": (
        [(VARIANT, "select distinct event_id,", "select distinct lower(event_id) as event_id,")], HISTORY, LARGER),
    "shifts the time of an award into another zone": (
        [(DELIVERY, "'%Y-%m-%dT%H:%M:%SZ') as event_time", "'%Y-%m-%dT%H:%M:%SZ') + interval 3 hour as event_time")],
        DESIGN, AGREE),
    "takes the day of an award from another zone": (
        [(AWARD, "cast(award.event_time as date)", "cast(award.event_time + interval 3 hour as date)")], DESIGN, KEYS),
    "sees contradictions only in the points": (
        [(VARIANT, "select distinct event_id, player, points,", "select distinct on (event_id, points) event_id, player, points,")],
        HISTORY, LARGER),
    "skips awards without points": (
        [(VARIANT, "    from {{ ref('stg_delivery') }}\n)", "    from {{ ref('stg_delivery') }}\n    where points <> 0\n)")], HISTORY, LARGER),
    "skips awards that take points away": (
        [(VARIANT, "    from {{ ref('stg_delivery') }}\n)", "    from {{ ref('stg_delivery') }}\n    where points >= 0\n)")], HISTORY, LARGER),
    "reads an event only once from a page": (
        [(DELIVERY, "as event_time)\nfrom delivery", "as event_time)\nfrom delivery\nqualify row_number() over (partition by load, event_id "
          "order by points) = 1")], HISTORY, LARGER),
    "knows only contradictions between two deliveries": (
        [(AWARD, "where award.variants = 1", "where award.variants <> 2")], HISTORY, LARGER),
    "overlooks a contradiction about the partition": (
        [(VARIANT, "select distinct event_id,", "select distinct on (event_id, player, points, event_time, schema_version) event_id,")],
        HISTORY, LARGER),
    "overlooks a contradiction about the schema version": (
        [(VARIANT, "select distinct event_id,", "select distinct on (event_id, player, points, event_time, source_partition) event_id,")],
        HISTORY, LARGER),
    "takes every repeated delivery for a contradiction": (
        [(VARIANT, "count(*) over (partition by event_id) as variants",
          "(select count(*) from {{ ref('stg_delivery') }} as sent where sent.event_id = delivered.event_id) as variants"),
         (VARIANT, "from {{ ref('stg_delivery') }}\n)", "from {{ ref('stg_delivery') }}\n) as delivered")], DESIGN, AGREE),
    "believes the last delivery of a contradiction": (
        [(VARIANT, "count(*) over (partition by event_id) as variants",
          "row_number() over (partition by event_id order by points desc) as variants")], DESIGN, AGREE),
    "applies moves that contradict each other": (
        [(PLAYER, "    where variants = 1\n    qualify", "    qualify")], HISTORY, LARGER),
    "believes the last delivery of a contradictory move": (
        [(MOVE, "unique_key='load'", "unique_key='move_id'")], HISTORY, LARGER),
    "has no news about players who moved": (
        [(NEWS, "where move_id in (", "where 1 = 0 and move_id in (")], DESIGN, VERSIONS),
    "forgets the player whom an earlier delivery has named": (
        [(NEWS, "where event_id in (select event_id from {{ ref('stg_delivery') }} where {{ in_range() }})",
          "where {{ in_range() }}")], HISTORY, LARGER),
    "forgets the player whom an earlier move has named": (
        [(NEWS, "where move_id in (select move_id from {{ ref('stg_move') }} where {{ in_range() }})",
          "where {{ in_range() }}")], HISTORY, LARGER),
    "takes a repeated delivery for no news": (
        [(NEWS, "where event_id in (select event_id from {{ ref('stg_delivery') }} where {{ in_range() }})",
          "where event_id in (select event_id from {{ ref('stg_delivery') }} group by event_id having min(load) >= {{ var('first_load') }})")],
        HISTORY, LARGER),
    "reads only loads that are newer than the newest stored one": (
        [(DELIVERY, "where {{ in_range() }}", "where {{ in_range() }}{% if is_incremental() %} and load > (select max(load) "
          "from {{ this }}){% endif %}")], DESIGN, AGREE),
    "does not say which build wrote a row": (
        [(PLAYER, "{{ var('build') }} as build", "0 as build"), (AWARD, "{{ var('build') }} as build", "0 as build")], DESIGN, TOUCH),
    "lets a full refresh read more than its loads": (
        [(MACROS, "    load between", "    {% if flags.FULL_REFRESH %}load > 0 or {% endif %}load between")], HISTORY, LARGER),
    "keeps old rows in a full refresh": (
        [(AWARD, "materialized='incremental',", "materialized='incremental', full_refresh=false,")], HISTORY, LARGER),
    "looks into other pages to name the players of an event": (
        [(NEWS, "select player\nfrom {{ ref('stg_delivery') }}\nwhere event_id in (", "select player\nfrom (select unnest(from_json(body, "
          "'{\"deliveries\": [{\"event_id\": \"VARCHAR\", \"player\": \"INTEGER\"}]}').deliveries, recursive := true) "
          "from {{ source('ingestion', 'raw_pages') }})\nwhere event_id in (")], HISTORY, LARGER),
    "has news about everybody in every build": (
        [(NEWS, "where event_id in (select event_id from {{ ref('stg_delivery') }} where {{ in_range() }})", "")], HISTORY, TOUCH),
    "starts the versions of a player at the first move": (
        [(PLAYER, "    where player not in (select player from move where valid_from", "    where false and player not in (select player "
          "from move where valid_from")], DESIGN, VERSIONS),
    "starts with an unknown team although a move happened in the first moment": (
        [(PLAYER, "    where player not in (select player from move where valid_from = timestamp '1900-01-01')\n", "")], HISTORY, LARGER),
    "invents a version that no move has brought": (
        [(PLAYER, "    select player, team, valid_from from move\n", "    select player, team, valid_from from move\n    union all\n    select "
          "player, 'Yak', valid_from + interval 1 hour from move\n")], DESIGN, VERSIONS),
    "keeps a move into the same team": (
        [(PLAYER, "    qualify team is distinct from lag(team) over (partition by player order by valid_from)\n", "")], HISTORY, LARGER),
    "forgets the return to a former team": (
        [(PLAYER, "    qualify team is distinct from lag(team) over (partition by player order by valid_from)",
          "    qualify row_number() over (partition by player, team order by valid_from) = 1")], HISTORY, LARGER),
    "keeps the first of two moves in one moment": (
        [(PLAYER, "order by move_id desc) = 1", "order by move_id) = 1")], HISTORY, LARGER),
    "keeps both moves in one moment": (
        [(PLAYER, "    qualify row_number() over (partition by player, moved_at order by move_id desc) = 1\n", "")],
        HISTORY, VERSIONS),
    "ends a version one second early": (
        [(PLAYER, "over (partition by player order by valid_from) as valid_to",
          "over (partition by player order by valid_from) - interval 1 second as valid_to")], DESIGN, VERSIONS),
    "leaves the current version without an end": (
        [(PLAYER, "lead(valid_from, 1, timestamp '9999-12-31')", "lead(valid_from)")], DESIGN, KEYS),
    "gives a version another key in every build": (
        [(PLAYER, "md5(concat_ws('|', player, valid_from))", "md5(concat_ws('|', player, valid_from, {{ var('build') }}))")],
        DESIGN, AGREE),
    "identifies a version by its team": (
        [(PLAYER, "md5(concat_ws('|', player, valid_from))", "md5(concat_ws('|', player, team))")], HISTORY, VERSIONS),
    "never removes a version that a late move has replaced": (
        [(PLAYER, "incremental_strategy='replace_players'", "incremental_strategy='merge', unique_key='player_key'")],
        HISTORY, LARGER),
    "keeps a player who has lost the only award": (
        [(PLAYER, "incremental_strategy='replace_players'", "incremental_strategy='delete+insert', unique_key='player'")],
        HISTORY, LARGER),
    "keeps the awards of a player who has lost all of them": (
        [(AWARD, "incremental_strategy='replace_players'", "incremental_strategy='delete+insert', unique_key='player'")],
        WITHDRAWN, AGREE),
    "deletes only awards that come back": (
        [(AWARD, "incremental_strategy='replace_players'", "incremental_strategy='delete+insert', unique_key='event_id'")],
        DESIGN, TOTALS),
    "looks for the version at the start of the day": (
        [(AWARD, "{{ valid_at('award.event_time', 'version') }}", "{{ valid_at('cast(award.event_time as date)', 'version') }}")],
        DESIGN, KEYS),
    "looks only at the current version": (
        [(AWARD, "{{ valid_at('award.event_time', 'version') }}", "version.valid_to = timestamp '9999-12-31'")], DESIGN, KEYS),
    "leaves the start out of a version": (
        [("macros/valid_at.sql", "{{ moment }} >= {{ version }}.valid_from", "{{ moment }} > {{ version }}.valid_from")], DESIGN, KEYS),
    "includes the end of a version": (
        [("macros/valid_at.sql", "{{ moment }} < {{ version }}.valid_to", "{{ moment }} <= {{ version }}.valid_to")], DESIGN, TOTALS),
    "counts the points of the current team": (
        [(TEAMS, "as version using (player_key)", "as version on version.player = award.player "
          "and version.valid_to = timestamp '9999-12-31'")], DESIGN, AGREE),
    "counts a point too many when it builds a single load": (
        [(TEAMS, "sum(award.points)", "sum(award.points) + ({{ var('first_load') }} = {{ var('last_load') }})::int")], DESIGN, AGREE),
    "counts one and a half points for each": (
        [(AWARD, "    award.points,", "    award.points * 1.5 as points,")], DESIGN, AGREE),
    "counts versions as players": (
        [(TEAMS, "count(distinct award.player)", "count(distinct award.player_key)")], HISTORY, LARGER),
    "replaces only the days that still have points": (
        [(TEAMS, "materialized='table'", "materialized='incremental', incremental_strategy='delete+insert', unique_key='date_key'")],
        HISTORY, LARGER),
    "counts awards as players": (
        [(TEAMS, "count(distinct award.player)", "count(award.player)")], HISTORY, LARGER),
    "keeps a team that has lost its points": (
        [(TEAMS, "materialized='table'", "materialized='incremental', incremental_strategy='delete+insert', "
          "unique_key=['date_key', 'team']")], DESIGN, AGREE),
    "commits between a deletion and its insertion": (
        [(MACROS, "{{ ref('news') }});\n\n    insert", "{{ ref('news') }});\n    commit;\n    begin;\n\n    insert")], KILLS, REPAIRED),
    "has a calendar that ends too early": (
        [(PROJECT, 'calendar_end: "2026-02-01"', 'calendar_end: "2026-01-05"')], DESIGN, KEYS),
    "starts the week on a Sunday": (
        [(DATES, "cast(date_trunc('week', day) as date)", "cast(date_trunc('week', day + interval 1 day) - interval 1 day as date)")],
        DESIGN, AGREE),
    "keeps only one delivery of a contradiction": (
        [(QUARANTINE, "where variants > 1", "where variants > 1\nqualify row_number() over (partition by event_id order by points) = 1")],
        DESIGN, AGREE),
    "depends on the order of the raw rows": (
        [(QUARANTINE, "select * exclude (variants)", "select * exclude (variants) replace ((select first(load) from "
          "{{ source('ingestion', 'raw_pages') }}) as source_partition)")], REPEAT, checks.order_of_the_rows_changes_nothing),
    "uses other pages than the ingestion stage has published": (
        [("input/raw_pages.jsonl", '"cursor":"after-3"', '"cursor":"after-2"')], INGESTION, checks.input_comes_from_the_ingestion),
    "has a test that always passes": (
        [("tests/versions_follow_each_other.sql", SOUND, "false")], MERGE, NOTICED),
    "has a test that passes over a version without an end": (
        [(PLAYER, LEAD, f"nullif({LEAD}, timestamp '2026-01-01')"), ("tests/versions_follow_each_other.sql",
          SOUND, "valid_from >= valid_to or valid_from <> expected_from or valid_to <> expected_to")],
        DESIGN, NOTICED),
    "has an unsafe design that is wrong in another way": (
        [("designs/fct_award_merge.sql", "    award.points,", "    award.points + 1 as points,")], MERGE, PREDICTED),
    "has lost a test": (
        [("models/schema.yml", "          - relationships:\n              arguments: {to: ref('dim_player'), field: player_key}\n", "")],
        DESIGN, NOTICED),
    "has a test that blames a right warehouse": (
        [("tests/awards_fit_their_keys.sql", "award.event_time >= version.valid_to", "award.event_time >= version.valid_from")],
        DESIGN, NOTICED),
    "supervisor never comes back for the skipped loads": (
        [("input/builds.jsonl", '"first_load":4,"last_load":7', '"first_load":4,"last_load":4')], DESIGN, AGREE),
    "supervisor calls a full refresh a backfill": (
        [(MAIN, '"full_refresh": full_refresh}', '"full_refresh": number == 3 or full_refresh}')], DESIGN, AGREE),
    "supervisor shows the backfill twice": (
        [(MAIN, "self.path, self.project = Path(\"databases\", name,", "self.path, self.project = Path(\"databases\", "
          "name.replace('refresh', 'backfill'),"), (MAIN, "self.path.parent.mkdir(parents=True)",
                                                    "self.path.parent.mkdir(parents=True, exist_ok=True)"),
         (MAIN, "        for database in databases.values():\n            database.delete()\n",
          "        databases['backfill'].delete()\n")], MERGE, PREDICTED),
    "supervisor starts the full refresh from the backfilled database": (
        [(MAIN, "databases[build[\"database\"]] = Warehouse(build[\"database\"], project)", "databases[build[\"database\"]] = databases["
          "'backfill'].copy(build[\"database\"]) if databases else Warehouse(build[\"database\"], project)")], MERGE, PREDICTED),
    "supervisor puts no decoys beside the loads": (
        [(MAIN, 'return decoy(row) if parameters["decoys"] and', 'return decoy(row) if False and')], HISTORY, TOUCH),
    "supervisor puts no decoys among the moves": (
        [(MAIN, 'return {**row, "player": row["player"] + 1, "team": "Decoy"}', "return row")], HISTORY, TOUCH),
    "supervisor never asks dbt for a full refresh": (
        [(MAIN, '["--full-refresh"] if variables["full_refresh"] else []', "[]")], HISTORY, LARGER),
    "supervisor tests nothing in the larger feeds": (
        [(MAIN, 'dbt_arguments("build",', 'dbt_arguments("run" if parameters["decoys"] else "build",')], HISTORY, LARGER),
    "supervisor repeats a killed build in another copy": (
        [(MAIN, """        copied = begun.copy("backfill")
        yield from perform([(number, {**backfill, "stop_before": kill}), (number, backfill)], tables,
                           {"backfill": copied}, project, kill=kill)
        copied.delete()
""", """        for build in ({**backfill, "stop_before": kill}, backfill):
            copied = begun.copy("backfill")
            yield from perform([(number, build)], tables, {"backfill": copied}, project, kill=kill)
            copied.delete()
""")], KILLS, REPAIRED),
    "supervisor always offers the moves in the same order": (
        [(MAIN, "for row in random.Random(seed).sample(rows, len(rows)):",
          "for row in (rows if name == 'raw_moves' else random.Random(seed).sample(rows, len(rows))):")], REPEAT,
        checks.order_of_the_rows_changes_nothing),
    "supervisor loses the changes that a dead build has only logged": (
        [(MAIN, 'glob("warehouse.duckdb*")', 'glob("warehouse.duckdb")')], KILLS, REPAIRED),
    "supervisor lets every build live": (
        [(MAIN, "os.kill(os.getpid(), signal.SIGKILL)", "pass")], HISTORY, LARGER),
    "supervisor lets the builds of the crash map live": (
        [(MAIN, "os.kill(os.getpid(), signal.SIGKILL)", "pass")], KILLS, REPAIRED),
    "supervisor kills nothing and does not say so": (
        [(MAIN, 'range(parameters["first_kill"], parameters["last_kill"] + 1)', "range(0)")], KILLS, REPAIRED),
    "supervisor kills every build before its first change": (
        [(MAIN, "next(changes) == stop_before", "next(changes) == (stop_before and 1)")], KILLS, REPAIRED),
    "supervisor does not repeat a killed build": (
        [(MAIN, "for number, build in plan:\n", "for number, build in plan[:1] * len(plan) if 'stop_before' in plan[0][1] else plan:\n")],
        KILLS, REPAIRED),
    "supervisor looks before dbt has finished": (
        [(MAIN, "        status, said = apart(dbt, self.project, variables, stop_before)\n",
          "        state = dict(apart(look, str(self.path))[1])\n        status, said = apart(dbt, self.project, variables, stop_before)\n"),
         (MAIN, "status, said)))\n        state = dict(apart(look, str(self.path))[1])\n", "status, said)))\n")], DESIGN, AGREE),
    "supervisor builds everything again and calls it a backfill": (
        [(MAIN, '        variables = {"first_load": first_load,', '        if number == 3:\n            first_load, last_load, '
          'full_refresh = 1, 8, True\n        variables = {"first_load": first_load,')], DESIGN, AGREE),
    "supervisor lets dbt read more loads than it reports": (
        [(MAIN, "apart(dbt, self.project, variables, stop_before)",
          'apart(dbt, self.project, {**variables, "first_load": 1}, stop_before)')], DESIGN, TOUCH),
    "supervisor hides failed tests": (
        [(MAIN, 'if result == "warn")}', 'if result == "alarm")}')], MERGE, NOTICED),
    "supervisor publishes in spite of failed tests": (
        [(MAIN, '    if failed := sorted(', '    if False and sorted(')], BLOCKED, checks.failed_test_publishes_nothing),
    "supervisor publishes the full refresh in place of the backfill": (
        [(MAIN, 'if report["database"] == "backfill":', "if state:")], HISTORY, LARGER),
    "supervisor always offers the raw rows in the same order": (
        [(MAIN, "random.Random(seed).sample(rows, len(rows))", "rows")], REPEAT, checks.order_of_the_rows_changes_nothing),
    "stores a key that no version has": (
        [(AWARD, "left join {{ ref('dim_player') }}", "left join (select * replace (md5(player_key) as player_key) from "
          "{{ ref('dim_player') }})")], DESIGN, KEYS),
}
# Other ways to do the same. No check may object to them.
HARMLESS = {
    "keeps a repeated delivery twice in staging": [
        (DELIVERY, "incremental_strategy='delete+insert', unique_key='load'", "incremental_strategy='append'")],
    "joins an award to its version in another way": [
        (AWARD, "left join {{ ref('dim_player') }} as version\n    on version.player = award.player and {{ valid_at('award.event_time', 'version') }}",
         "asof join {{ ref('dim_player') }} as version\n    on version.player = award.player and award.event_time >= version.valid_from")],
    "makes other keys": [(PLAYER, "md5(concat_ws('|', player, valid_from))", "sha256(player || ' since ' || valid_from)")],
    "stores a view as a table": [(VARIANT, "-- What the deliveries say", "{{ config(materialized='table') }}\n-- What the deliveries say")],
    "deletes in another way": [(MACROS, "where player in (select player from {{ ref('news') }});",
                                "using {{ ref('news') }} as news\n    where {{ arguments.target_relation }}.player = news.player;")],
    "uses more threads": [("profiles.yml", "threads: 1", "threads: 4")],
    "keeps the team points in a view": [(TEAMS, "materialized='table'", "materialized='view'")],
    "reads the awards through a model that is no table": [
        (AWARD, "from {{ ref('award_variant') }} as award", "from {{ ref('accepted') }} as award"),
        (AWARD, "where award.variants = 1\n    and award.player", "where award.player"),
        ("models/accepted.sql", "", "{{ config(materialized='ephemeral') }}\nselect * from {{ ref('award_variant') }} where variants = 1\n")],
    "has another table, which DuckDB builds with two statements": [
        ("models/points_by_team.sql", "", "{{ config(materialized='table') }}\npivot (select date_key, team, points from "
         "{{ ref('team_points') }}) on team using sum(points) group by date_key\n")],
    "leaves a model out": [("models/unused.sql", "", "{{ config(enabled=false) }}\nselect 1 as one\n")],
    "counts points with decimals": [
        (AWARD, "    award.points,", "    cast(award.points as decimal(18, 2)) as points,"),
        (TEAMS, "cast(sum(award.points) as bigint)", "cast(sum(award.points) as double)")],
    "has fewer views, so a build can end before its kill": [
        (VARIANT, "-- What the deliveries say", "{{ config(materialized='ephemeral') }}\n-- What the deliveries say"),
        ("models/move_variant.sql", "select *, count(*)", "{{ config(materialized='ephemeral') }}\nselect *, count(*)")],
    "lets dbt put a comment in front of each statement": [("dbt_project.yml", "query-comment: null\n", "")],
}


def shared(names):
    """Return the names that this machine has to judge."""
    part, parts = map(int, os.environ.get("STUDIO_TEST_PART", "1/1").split("/"))
    return list(names)[part - 1::parts]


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
    def test_the_parts_share_all_projects(self):
        parts = []
        for part in ("1/3", "2/3", "3/3"):
            with patch.dict(os.environ, {"STUDIO_TEST_PART": part}):
                parts += shared(BROKEN)
        self.assertEqual(sorted(parts), sorted(BROKEN))
        used = [plan for plan in (DESIGN, MERGE, WITHDRAWN, HISTORY, KILLS, REPEAT, BLOCKED, INGESTION)]
        self.assertEqual([name for name, (_, plan, _) in BROKEN.items() if not any(plan is chosen for chosen in used)], [])

    def test_every_edit_still_fits_the_project(self):
        for name, edits in {**{name: edits for name, (edits, _, _) in BROKEN.items()}, **HARMLESS}.items():
            with self.subTest(program=name):
                self.assertNotEqual(edited(edits), project_files())


@needs_dbt
class BrokenProgramTest(LocalCase):
    @classmethod
    def setUpClass(cls):
        dbt_python()

    @functools.cache
    def problems(self, plan):
        """Return what the checks say about the real project. A small part of the plan may lack something by itself."""
        return checks.assess(self.record(json.loads(plan)))

    def notice(self, names):
        """Require a new problem from the check that is meant to find this fault. A run that breaks off proves nothing."""
        def judge(name):
            edits, plan, check = BROKEN[name]
            found = check(self.record(plan, edited(edits)))
            return [problem for problem in found if problem not in self.problems(json.dumps(plan))[check.__name__]]

        with ThreadPoolExecutor(4) as pool:
            for name, problems in zip(names, pool.map(judge, names), strict=True):
                with self.subTest(program=name):
                    self.assertTrue(problems, "The check did not notice.")

    def named(self, *plans):
        return shared(name for name, (_, plan, _) in BROKEN.items() if any(plan is chosen for chosen in plans))

    def test_the_real_project_passes_the_same_checks(self):
        found = self.problems(json.dumps({**REPEAT, **HISTORY, **BLOCKED, **INGESTION}))
        self.assertEqual({name: problems for name, problems in found.items() if problems}, {})

    def test_other_correct_projects_pass_as_well(self):
        def judge(name):
            return checks.assess(self.record(HISTORY, edited(HARMLESS[name])))

        names = shared(HARMLESS)
        with ThreadPoolExecutor(4) as pool:
            for name, found in zip(names, pool.map(judge, names), strict=True):
                with self.subTest(project=name):
                    self.assertEqual({name: problems for name, problems in found.items() if problems}, {})

    def test_every_test_of_the_project_can_fail(self):
        """A test that looks at the wrong place passes forever. The recorded designs fail six, and this project the others."""
        broken = [(PLAYER, "md5(concat_ws('|', player, valid_from))", "nullif(md5(team), md5('Unknown'))"),
                  (DATES, "cast(day as date)", "nullif(cast(date_trunc('week', day) as date), date '2026-01-05')"),
                  (AWARD, "    award.event_id,", "    nullif(award.event_id, 'A') as event_id,"),
                  (AWARD, "version.player_key,", "case award.event_id when 'B' then null when 'E' then 'nobody' else version.player_key end "
                                                 "as player_key,"),
                  (AWARD, "cast(award.event_time as date)", "nullif(cast(award.event_time as date), date '2026-01-04')")]
        evidence = [*self.record(DESIGN, edited(broken))["designs"], *json.loads(
            (ROOT / "docs/evidence/warehouse.json").read_text())["designs"]]
        failed = {name for design in evidence for build in design["builds"] for name in build["failed_tests"]}
        self.assertEqual(len(failed), checks.TESTS, sorted(failed))

    def test_runs_with_the_same_choices_publish_the_same_digest(self):
        """This also holds for killed builds, although dbt puts the time into the names of temporary tables."""
        plan = {"kills": [{"mode": "crash_map", "first_kill": 37, "last_kill": 38}]}
        first, second = (self.record(plan)["kills"][0] for _ in range(2))
        self.assertIn("create temporary table", first["kills"][0]["killed_before"])
        self.assertEqual(*(run["attempt"]["manifest"]["output"]["digest"] for run in (first, second)))

    def test_only_a_build_of_the_plan_can_fail_a_test(self):
        """The supervisor first builds an empty warehouse, where a test that asks for rows must fail."""
        plan = {"designs": [{**STORY, "stop_on_failed_test": True}]}
        asks = ("tests/there_are_awards.sql", "", "select 1 where not exists (select 1 from {{ ref('fct_award') }})\n")
        builds = self.record(plan, edited([asks]))["designs"][0]["builds"]
        self.assertEqual([build["tests"] for build in builds], [checks.TESTS + 1] * 4)
        with self.assertRaisesRegex(RuntimeError, "status 1"):
            self.record(plan, edited([asks, (AWARD, "where award.variants = 1", "where false")]))

    def test_a_model_that_is_only_partly_built_stops_the_run(self):
        model = ("models/award_by_month.sql", "", "{{ config(materialized='incremental', incremental_strategy='microbatch', event_time="
                 "'event_time', begin='2025-11-01', batch_size='month') }}\nselect event_id, case when points = 4 then error('no value') "
                 "else points end as points, event_time from {{ ref('fct_award') }}\n")
        with self.assertRaisesRegex(RuntimeError, "status 1"):
            self.record(DESIGN, edited([(AWARD, "incremental_strategy='replace_players')", "incremental_strategy='replace_players', "
                                                "event_time='event_time')"), model]))

    def test_stories_show_their_faults(self):
        self.notice(self.named(DESIGN, MERGE, WITHDRAWN))

    def test_histories_show_their_faults(self):
        self.notice(self.named(HISTORY))

    def test_other_runs_show_their_faults(self):
        self.notice(self.named(KILLS, REPEAT, BLOCKED, INGESTION))


if __name__ == "__main__":
    unittest.main()
