"""Check the calculation that judges a warehouse, and the feeds that it is judged on. Nothing here needs dbt."""

import json
import unittest

from ingestion.reconcile import deliveries, refresh
from tests.workspace_support import ROOT
from warehouse import acceptance
from warehouse.lab import SURPRISES, project_files, raw_rows
from warehouse.larger_feed import larger_history, larger_input
from warehouse.reconcile import FIRST, LAST, audit, differences, expected, failing_tests, history, judge, resolve

ALL = dict.fromkeys(SURPRISES, True)


def move(number, team, moved_at):
    return {"move_id": f"M{number}", "team": team, "moved_at": moved_at}


def keyed(tables, build=1):
    """Give right tables the keys that a database would store."""
    keys = {(row["player"], row["valid_from"]): f"key-{number}" for number, row in enumerate(tables["dim_player"])}
    return {**tables, "dim_player": [{**row, "player_key": keys[row["player"], row["valid_from"]], "build": build}
                                     for row in tables["dim_player"]],
            "fct_award": [{**{name: value for name, value in row.items() if name not in ("team", "valid_from")}, "build": build,
                           "player_key": keys[row["player"], row["valid_from"]]} for row in tables["fct_award"]]}


class ExpectedTest(unittest.TestCase):
    def test_versions_follow_the_moves_in_the_order_in_which_they_happened(self):
        teams = lambda *moves: [(row["team"], row["valid_from"][:10], row["valid_to"][:10]) for row in history(7, moves)]
        self.assertEqual(teams(), [("Unknown", "1900-01-01", "9999-12-31")])
        first, second, late = move(1, "Fox", "2026-01-01"), move(2, "Owl", "2026-01-05"), move(3, "Elk", "2026-01-03")
        self.assertEqual(teams(second, late, first), [
            ("Unknown", "1900-01-01", "2026-01-01"), ("Fox", "2026-01-01", "2026-01-03"),
            ("Elk", "2026-01-03", "2026-01-05"), ("Owl", "2026-01-05", "9999-12-31")])
        # A move into the same team changes nothing, also if a late move has made it one.
        self.assertEqual(teams(first, second, {**late, "team": "Owl"})[1:], [
            ("Fox", "2026-01-01", "2026-01-03"), ("Owl", "2026-01-03", "9999-12-31")])
        # Of two moves in one moment, the higher ID counts, in whatever order they arrive.
        for moves in ((first, move(9, "Elk", "2026-01-01")), (move(9, "Elk", "2026-01-01"), first)):
            self.assertEqual(teams(*moves)[1:], [("Elk", "2026-01-01", "9999-12-31")])

    def test_the_exercise_ends_as_on_paper(self):
        right = expected(*raw_rows(project_files(), ALL))
        self.assertEqual({(row["date_key"], row["team"]): row["points"] for row in right["team_points"]}, acceptance.TEAM_POINTS)
        self.assertEqual({row["event_id"]: row["team"] for row in right["fct_award"]}, {"A": "Elk", "B": "Owl", "D": "Owl", "E": "Owl"})
        self.assertEqual(sorted(row["points"] for row in right["quarantine"]), [9, 90])
        calm = expected(*raw_rows(project_files(), dict.fromkeys(SURPRISES, False)))
        self.assertEqual({row["event_id"]: row["team"] for row in calm["fct_award"]}, {"A": "Fox", "B": "Owl", "C": "Owl", "E": "Owl"})

    def test_awards_and_quarantine_equal_those_of_the_ingestion_stage(self):
        for seed in range(20):
            pages, moves = larger_input(seed)
            mine, theirs = expected(pages, moves), refresh(deliveries(pages))
            names = ("event_id", "player", "points", "event_time")
            self.assertEqual(sorted(tuple(row[name] for name in names) for row in mine["fct_award"]),
                             sorted(tuple(row[name] for name in names) for row in theirs["awards"]), seed)
            self.assertEqual(sorted(map(json.dumps, map(dict, map(sorted, map(dict.items, mine["quarantine"]))))),
                             sorted(map(json.dumps, map(dict, map(sorted, map(dict.items, theirs["quarantine"]))))), seed)

    def test_an_empty_source_gives_an_empty_warehouse(self):
        empty = expected([], [])
        self.assertEqual({name: len(rows) for name, rows in empty.items() if rows}, {"dim_date": 31})
        self.assertEqual(audit(empty, [], []), {"versions": [], "keys": [], "totals": []})


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.pages, self.moves = raw_rows(project_files(), ALL)
        self.right = keyed(expected(self.pages, self.moves))

    def changed(self, change):
        state = json.loads(json.dumps(self.right))
        change(state, {row["event_id"]: row for row in state["fct_award"]},
               {(row["player"], row["team"]): row for row in state["dim_player"]})
        return state

    def test_right_tables_raise_no_question(self):
        self.assertEqual(judge(self.right, keyed(expected(self.pages, self.moves), build=2), self.pages, self.moves), {
            "differ": [], "expected": resolve(self.right)["team_points"],
            **{name: {"versions": [], "keys": [], "totals": [], "wrong": []} for name in ("backfill", "refresh")}})
        self.assertEqual(failing_tests(self.right, self.pages, self.moves), [])

    def test_every_question_notices_what_it_is_meant_to_notice(self):
        fit, match, unique = "awards_fit_their_keys", "awards_match_the_deliveries", "unique_fct_award_event_id"
        follow, add_up, moves = "versions_follow_each_other", "team_points_add_up", "versions_follow_the_moves"
        changes = {
            "gap": (lambda s, awards, versions: versions[7, "Elk"].update(valid_to="2026-01-05T10:00:30Z"),
                    {"versions": [7]}, [follow]),
            "overlap": (lambda s, awards, versions: versions[7, "Fox"].update(valid_to="2026-01-05T09:30:00Z"),
                        {"versions": [7]}, [follow, moves]),
            "version without length": (lambda s, awards, versions: s["dim_player"].append({
                **versions[2, "Owl"], "player_key": "other", "valid_from": LAST}), {"versions": [2]}, [follow, moves]),
            "late start": (lambda s, awards, versions: s["dim_player"].remove(versions[5, "Unknown"]), {"versions": [5]}, [follow]),
            "lost move": (lambda s, awards, versions: (s["dim_player"].remove(versions[5, "Unknown"]), versions[5, "Owl"].update(
                valid_from="1900-01-01T00:00:00Z", team="Unknown")), {"versions": [5]}, [moves]),
            "invented version": (lambda s, awards, versions: (versions[5, "Owl"].update(valid_to="2026-01-20T00:00:00Z"), s["dim_player"].append(
                {**versions[5, "Owl"], "player_key": "other", "team": "Yak", "valid_from": "2026-01-20T00:00:00Z", "valid_to": LAST})),
                                 {"versions": [5]}, [moves]),
            "shared key": (lambda s, awards, versions: versions[2, "Unknown"].update(player_key=versions[2, "Owl"]["player_key"]),
                           {"versions": [2], "keys": ["E"]}, [fit, follow]),
            "old version": (lambda s, awards, versions: awards["A"].update(player_key=versions[7, "Fox"]["player_key"]),
                            {"keys": ["A"]}, [fit]),
            "version of another player": (lambda s, awards, versions: awards["D"].update(
                player_key=versions[2, "Owl"]["player_key"]), {"keys": ["D"]}, [fit]),
            "end that is included": (lambda s, awards, versions: awards["B"].update(player_key=versions[7, "Elk"]["player_key"]),
                                     {"keys": ["B"]}, [fit]),
            "unknown key": (lambda s, awards, versions: awards["E"].update(player_key=None), {"keys": ["E"]}, [fit]),
            "wrong day": (lambda s, awards, versions: awards["D"].update(date_key="2026-01-05"), {"keys": ["D"]}, [fit]),
            "day outside the calendar": (lambda s, awards, versions: s["dim_date"].clear(), {"keys": ["A", "B", "D", "E"]}, [fit]),
            "lost award": (lambda s, awards, versions: s["fct_award"].remove(awards["D"]), {"totals": ["player 5"]}, [match]),
            "award that is there twice": (lambda s, awards, versions: s["fct_award"].append(awards["E"]),
                                          {"totals": ["player 2"]}, [unique]),
            "other points": (lambda s, awards, versions: awards["E"].update(points=7), {"totals": ["player 2"]}, [match]),
            "lost team": (lambda s, awards, versions: s["team_points"].pop(), {"totals": ["teams"]}, [add_up]),
        }
        calm = {"versions": [], "keys": [], "totals": []}
        for name, (change, found, tests) in changes.items():
            with self.subTest(change=name):
                state = self.changed(change)
                self.assertEqual(audit(state, self.pages, self.moves), {**calm, **found})
                self.assertEqual(failing_tests(state, self.pages, self.moves), sorted(tests))
                self.assertTrue(differences(self.right, state))

    def test_an_empty_value_is_found_by_the_question_that_needs_it(self):
        questions = {"dim_player": {"versions"}, "fct_award": {"keys"}, "team_points": {"totals"}}
        # An award without points has the right keys. Without its player, it is also missing in the total of that player.
        # The number of the build, the day and the team concern no question here. The comparison of all rows finds them.
        special = {("fct_award", "points"): {"totals"}, ("fct_award", "player"): {"keys", "totals"},
                   **{(table, "build"): set() for table in ("dim_player", "fct_award")},
                   **{("team_points", column): set() for column in ("date_key", "team", "players")}}
        for table, question in questions.items():
            for column in self.right[table][0]:
                with self.subTest(table=table, column=column):
                    state = self.changed(lambda state, *_: state[table][0].update({column: None}))
                    found = judge(state, self.right, self.pages, self.moves)["backfill"]
                    named = {name for name in ("versions", "keys", "totals") if found[name]}
                    if table == "dim_player" and column != "build":  # Its awards may point to nothing now.
                        named -= {"keys"}
                    self.assertEqual(named, special.get((table, column), question), found)
                    self.assertNotIn(None, found["versions"] + found["keys"] + found["totals"])
                    if not named and column != "build":
                        self.assertTrue(found["wrong"])

    def test_keys_and_build_numbers_may_have_any_value(self):
        state = keyed(expected(self.pages, self.moves), build=9)
        state = json.loads(json.dumps(state).replace("key-", "other-"))
        self.assertEqual(differences(resolve(state), resolve(self.right)), [])
        self.assertEqual(differences(state, self.right, without=("build",)), ["dim_player", "fct_award"])


class LargerInputTest(unittest.TestCase):
    """A feed that lacks a difficult case would let a broken project pass."""

    def test_every_recorded_feed_holds_every_difficult_case(self):
        for request in acceptance.PLAN["histories"]:
            pages, moves = larger_input(request["seed"])
            rows, right = deliveries(pages), expected(pages, moves)
            loads = {row["event_id"]: set() for row in rows}
            for page in pages:
                for row in deliveries([page]):
                    loads[row["event_id"]].add(page["load"])
            sent = {}
            for row in rows:
                sent.setdefault(row["event_id"], []).append(row)
            said = {}
            for row in moves:
                said.setdefault(row["move_id"], []).append(row)
            kept = [found[0] for found in said.values() if len({(m["player"], m["team"], m["moved_at"]) for m in found}) == 1]
            versions = {}
            for row in right["dim_player"]:
                versions.setdefault(row["player"], []).append(row["team"])
            movers = {row["player"] for row in moves}
            contradicted = {row["event_id"] for row in right["quarantine"]}
            starts = {(row["player"], row["valid_from"]) for row in right["dim_player"]}
            cases = {
                "repeated delivery in another load": any(len(found) > 1 for found in loads.values()),
                "late award": any(a["event_time"] > b["event_time"] for a, b in zip(rows, rows[10:])),
                "award in the moment of a move": any((row["player"], row["event_time"]) in starts for row in right["fct_award"]),
                "award at midnight": any(row["event_time"].endswith("T00:00:00Z") for row in right["fct_award"]),
                "award without points": any(row["points"] == 0 for row in right["fct_award"]),
                "award before the first move": any(row["team"] == "Unknown" and row["player"] in movers for row in right["fct_award"]),
                "player who never moves": any(row["player"] not in movers for row in right["fct_award"]),
                "player without an award": bool(movers - {row["player"] for row in rows}),
                **{f"contradiction about {name}": any(len({row[name] for row in found}) > 1 for found in sent.values())
                   for name in ("player", "points", "event_time", "schema_version", "source_partition")},
                "contradiction on one page": any(len({json.dumps({**row, "ingested_at": ""}) for row in deliveries([page])
                                                      if row["event_id"] == event_id}) > 1
                                                 for page in pages for event_id in contradicted),
                "event with three versions": any(len({json.dumps({**row, "ingested_at": ""}) for row in found}) > 2
                                                 for found in sent.values()),
                "award with negative points": any(row["points"] < 0 for row in right["fct_award"]),
                "empty page": any(not deliveries([page]) for page in pages),
                "day that loses its only award": bool({row["event_time"][:10] for row in right["quarantine"]}
                                                      - {row["date_key"] for row in right["team_points"]}),
                "two stays in one team on one day": any(
                    len({row["valid_from"] for row in right["fct_award"] if (row["player"], row["team"], row["date_key"]) == key}) > 1
                    for key in {(row["player"], row["team"], row["date_key"]) for row in right["fct_award"]}),
                "contradiction about a player with other awards": any(
                    len({row["player"] for row in found}) > 1 and found[0]["player"] < 1000 for found in sent.values()),
                "contradiction in the only award": bool({row["player"] for row in right["quarantine"]} - movers
                                                        - {row["player"] for row in right["fct_award"]}),
                "contradiction in another load": any(len(loads[event_id]) > 1 for event_id in contradicted),
                **{f"contradictory {name} of a move": any(len({m[name] for m in found}) > 1 for found in said.values())
                   for name in ("player", "team", "moved_at")},
                "two moves in one moment": len({(m["player"], m["moved_at"]) for m in kept}) < len(kept),
                "award in a team that began in the first moment": any(
                    row["team"] == "Yak" and row["valid_from"] == FIRST for row in right["fct_award"]),
                "move into the same team": len(right["dim_player"]) - len(versions) < len({(m["player"], m["moved_at"]) for m in kept}),
                "return to a former team": any(len(teams) > len(set(teams)) for teams in versions.values()),
                "late move": any(a["moved_at"] > b["moved_at"] and a["player"] == b["player"] and a["load"] < b["load"]
                                 for a in moves for b in moves),
                "IDs that differ only in case": len({event_id.lower() for event_id in sent}) < len(sent),
                "total that needs more than 32 bits": max(row["points"] for row in right["team_points"]) > 2**31,
            }
            self.assertEqual([name for name, found in cases.items() if not found], [], request)

    def test_every_recorded_history_is_wild(self):
        for request in acceptance.PLAN["histories"]:
            loads = len(larger_input(request["seed"])[0])
            builds = larger_history(request["seed"], loads)
            ranges = [(build["first_load"], build["last_load"]) for build in builds if build["database"] == "backfill"]
            newest = 0
            seen = {"skipped": False, "came back": False}
            for first, last in ranges:
                seen["skipped"] |= first > newest + 1
                seen["came back"] |= first <= newest and last <= newest
                newest = max(newest, last)
            self.assertEqual(seen, {"skipped": True, "came back": True}, request)
            self.assertTrue(any("stop_before" in build for build in builds), request)
            self.assertEqual(sum(build.get("full_refresh", False) and "stop_before" not in build for build in builds), 1, request)
            self.assertEqual(builds[-1], {"database": "refresh", "first_load": 1, "last_load": loads})
            for build, following in zip(builds, builds[1:]):
                if "stop_before" in build:  # The next build repeats the same loads.
                    self.assertEqual({name: value for name, value in build.items() if name != "stop_before"}, following)


class DesignFilesTest(unittest.TestCase):
    def test_a_design_differs_from_the_safe_model_only_in_its_decision(self):
        files = {name: body.decode() for name, body in project_files().items()}
        select = lambda name: files[name].split("\nselect\n", 1)[1].split("where award.variants = 1", 1)[0]
        for name in ("merge", "newer", "append"):
            self.assertEqual(select(f"designs/fct_award_{name}.sql"), select("models/fct_award.sql"))
        safe = files["models/dim_player.sql"].split("\n\n", 1)[1]
        self.assertEqual(files["designs/dim_player_close_current.sql"].split("{% else %}\n")[1].split("{% endif %}")[0], safe)

    def test_the_image_holds_the_versions_of_the_analytics_lab(self):
        locked = acceptance.locked_packages()
        for line in (ROOT / "analytics_dbt/requirements.txt").read_text().split():
            name, version = line.split("==")
            self.assertEqual(locked[name], version)


if __name__ == "__main__":
    unittest.main()
