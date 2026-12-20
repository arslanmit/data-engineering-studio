import unittest

from lakehouse.grading import grade


class NotebookGrade(unittest.TestCase):
    def test_private_cases(self):
        sql = "SELECT player, SUM(points) total FROM events WHERE points > 0 GROUP BY player ORDER BY player"
        self.assertTrue(grade(sql)["passed"])
        self.assertTrue(grade(sql.replace("SUM(points) total", "COUNT(*) awards"), "count")["passed"])
        self.assertFalse(grade(sql, "count")["passed"])
        self.assertFalse(grade(sql.replace("SUM(points)", "SUM(DISTINCT points)"))["passed"])
        self.assertFalse(grade(sql.replace("WHERE points > 0", ""))["passed"])

    def test_one_read_only_statement(self):
        for code in ["DROP TABLE events", "SELECT 1; SELECT 2", "SELECT * FROM read_csv('README.md')"]:
            with self.assertRaises(ValueError):
                grade(code)


class PerformanceEvidence(unittest.TestCase):
    def test_recorded_benchmark(self):
        import json
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "lakehouse/performance/evidence.json"
        report = json.loads(path.read_text())
        self.assertEqual(report["execution"], "local_spark")
        for key, operator in [("baseline", "SortMergeJoin"), ("optimized", "BroadcastHashJoin")]:
            run = report["runs"][key]
            self.assertIn(operator, run["plan"])
            self.assertEqual(len(run["samples"]), 3)
            for sample in run["samples"]:
                self.assertGreater(sample["elapsed_ms"], 0)
                self.assertLessEqual(sample["task_p50_ms"], sample["task_p95_ms"])
                self.assertLessEqual(sample["task_p95_ms"], sample["task_p99_ms"])
                for field in ["task_count", "shuffle_read_bytes", "shuffle_write_bytes",
                              "memory_spill_bytes", "disk_spill_bytes"]:
                    self.assertEqual(sample[field], sum(s[field] for s in sample["stages"]))
        delta = report["delta_exercise"]
        self.assertLess(delta["files_after"], delta["files_before"])
        self.assertEqual([r["operation"] for r in delta["history"]], ["MERGE", "OPTIMIZE", "WRITE"])
        self.assertEqual([r["version"] for r in delta["transactions"]], [0, 1, 2])
