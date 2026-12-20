import csv
import json
import unittest
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta

import duckdb

from pipeline.analytics import SEEDS, build


def read_seed(name):
    with (SEEDS / f"{name}.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class AnalyticsLabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = build()
        cls.events = read_seed("events")
        cls.players = read_seed("players")
        cls.exercises = {record["id"]: record for record in cls.fixture["exercises"]}

    def test_browser_payload_has_unique_ids_and_bounded_data(self):
        fixture = json.loads(json.dumps(self.fixture, allow_nan=False))
        self.assertEqual(len(fixture["exercises"]), len(self.exercises))
        self.assertEqual(set(self.exercises), {
            "actives", "churn", "economy", "experiment", "funnel", "monetization",
            "optimize", "retention", "segments", "sessions", "windows",
        })
        with closing(duckdb.connect(config={"enable_external_access": "false"})) as connection:
            connection.execute(fixture["setup"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events").fetchone(), (len(self.events),))
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM players").fetchone(), (len(self.players),))
            for exercise in fixture["exercises"]:
                with self.subTest(exercise=exercise["id"]):
                    for key in ("title", "question", "hint", "explanation", "starter", "solution"):
                        self.assertTrue(exercise[key].strip(), key)
                    connection.execute(exercise["starter"]).fetchall()
                    self.assertGreater(len(exercise["rows"]), 0)
                    self.assertTrue(all(len(row) == len(exercise["columns"]) for row in exercise["rows"]))

    def test_rolling_activity_matches_distinct_player_sets(self):
        anchor = date(2026, 2, 15)
        expected = [
            len({row["player_id"] for row in self.events
                 if anchor - timedelta(days=days - 1) <= date.fromisoformat(row["event_at"][:10]) <= anchor})
            for days in (1, 7, 30)
        ]
        self.assertEqual(self.exercises["actives"]["rows"], [expected])

    def test_sessions_preserve_all_events_and_use_30_minute_boundary(self):
        by_player = defaultdict(list)
        for row in self.events:
            by_player[row["player_id"]].append((datetime.fromisoformat(row["event_at"]), row["event_id"]))
        expected = []
        for player, events in sorted(by_player.items()):
            counts = []
            last = None
            for stamp, _ in sorted(events):
                if last is None or stamp - last > timedelta(minutes=30):
                    counts.append(0)
                counts[-1] += 1
                last = stamp
            expected.extend([player, index, count] for index, count in enumerate(counts, 1))
        self.assertEqual(self.exercises["sessions"]["rows"], expected)

    def test_cohort_counts_use_deduplicated_activity_and_censoring(self):
        cutoff = date(2026, 2, 15)
        activity = {(row["player_id"], date.fromisoformat(row["event_at"][:10])) for row in self.events}
        expected_eligible = Counter()
        expected_returned = Counter()
        for player in self.players:
            signup = date.fromisoformat(player["signup_date"])
            cohort = (signup - timedelta(days=signup.weekday())).isoformat()
            for offset in (1, 7, 30):
                target = signup + timedelta(days=offset)
                if target <= cutoff:
                    key = cohort, offset
                    expected_eligible[key] += 1
                    expected_returned[key] += (player["player_id"], target) in activity
        actual = {tuple(row[:2]): tuple(row[2:4]) for row in self.exercises["retention"]["rows"]}
        self.assertEqual(actual, {key: (n, expected_returned[key]) for key, n in expected_eligible.items()})

    def test_optimization_preserves_results_and_profiles_real_sql(self):
        exercise = self.exercises["optimize"]
        with closing(duckdb.connect(config={"enable_external_access": "false"})) as connection:
            connection.execute(self.fixture["setup"])
            starter = connection.execute(exercise["starter"]).fetchall()
            solution = connection.execute(exercise["solution"]).fetchall()
            self.assertEqual(starter, solution)
            plan = connection.execute("EXPLAIN ANALYZE " + exercise["solution"]).fetchall()
            self.assertEqual(plan[0][0], "analyzed_plan")
            self.assertIn("event_at >=", plan[0][1])
            self.assertIn("Total Time", plan[0][1])

    def test_funnel_economy_and_segments_reconcile(self):
        (funnel,) = self.exercises["funnel"]["rows"]
        self.assertEqual(funnel, sorted(funnel, reverse=True))
        self.assertGreater(funnel[0], funnel[-1])
        economy = self.exercises["economy"]["rows"]
        final_issuance = economy[-1][-1]
        self.assertEqual(final_issuance, sum(int(row["coins"]) for row in self.events))
        self.assertTrue(all(earned - spent == net for _, earned, spent, net, _ in economy))
        segments = self.exercises["segments"]["rows"]
        self.assertEqual(sum(row[1] for row in segments), len(self.players))
        self.assertEqual(sum(row[2] for row in segments),
                         sum(int(row["amount_cents"]) for row in self.events if row["event_type"] == "purchase"))


if __name__ == "__main__":
    unittest.main()
