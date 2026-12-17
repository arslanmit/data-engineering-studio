import unittest

from pipeline.sql_lab import STARTER, evaluate


class SqlLabTest(unittest.TestCase):
    def test_grouping_and_window_solutions(self):
        for query in (
            "SELECT transaction_id, MIN(cents) AS cents FROM bronze GROUP BY transaction_id",
            """WITH ranked AS (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY transaction_id ORDER BY delivery_index) AS rn FROM bronze
            ) SELECT transaction_id, cents FROM ranked WHERE rn = 1""",
        ):
            self.assertTrue(evaluate(query)["passed"])

    def test_replay_and_literal_answers_fail(self):
        self.assertFalse(evaluate(STARTER)["passed"])
        self.assertFalse(evaluate(
            "SELECT 'A' AS transaction_id, 499 AS cents UNION ALL SELECT 'B', 499"
        )["passed"])

    def test_non_read_or_out_of_scope_statements_are_denied(self):
        for query in ("DROP TABLE bronze", "ATTACH DATABASE ':memory:' AS other",
                      "PRAGMA database_list", "SELECT * FROM sqlite_master",
                      "SELECT * FROM bronze; SELECT * FROM bronze"):
            with self.subTest(query=query):
                self.assertIn("error", evaluate(query))

    def test_structure_and_size_are_checked(self):
        for query in ("", "X" * 8193, "SELECT cents FROM bronze",
                      "SELECT transaction_id, 1.1 AS cents FROM bronze"):
            with self.subTest(query=query):
                self.assertIn("error", evaluate(query))

    def test_replay_exercise_requires_group_filter_across_both_fixtures(self):
        query = """SELECT transaction_id, MIN(cents) AS cents FROM bronze
                   GROUP BY transaction_id HAVING COUNT(*) > 1"""
        result = evaluate(query, "replays")
        self.assertTrue(result["passed"])
        self.assertEqual(result["rows"], [("A", 499)])
        self.assertFalse(evaluate(query, "sales")["passed"])
        self.assertFalse(evaluate(
            "SELECT 'A' AS transaction_id, 499 AS cents", "replays"
        )["passed"])
