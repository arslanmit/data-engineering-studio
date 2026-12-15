import unittest

from pipeline.traffic import PARTITIONS, ROUTING_WEIGHTS, WORKER_CAPACITY, simulate


class TrafficTest(unittest.TestCase):
    def test_conservation_and_capacity_throughout_each_configuration(self):
        for workers in range(1, PARTITIONS + 1):
            for routing in ROUTING_WEIGHTS:
                with self.subTest(workers=workers, routing=routing):
                    report = simulate(workers, routing)
                    previous = 0
                    self.assertEqual(sorted(sum(report["assignments"], [])), list(range(PARTITIONS)))
                    for tick in report["timeline"]:
                        self.assertLessEqual(tick["processed"], workers * WORKER_CAPACITY)
                        self.assertEqual(previous + tick["arrivals"], tick["processed"] + tick["lag"])
                        self.assertEqual(sum(tick["partition_lag"]), tick["lag"])
                        self.assertTrue(all(lag >= 0 for lag in tick["partition_lag"]))
                        previous = tick["lag"]
                    self.assertEqual(report["unaccounted_records"], 0)

    def test_default_capacity_misses_recovery_target(self):
        report = simulate(1, "skewed")
        self.assertEqual((report["peak_lag"], report["final_lag"]), (900, 600))
        self.assertIsNone(report["drain_second"])
        self.assertFalse(report["passed"])

    def test_balanced_two_workers_restore_freshness_within_budget(self):
        report = simulate(2, "balanced")
        self.assertEqual((report["peak_lag"], report["drain_second"], report["cost_units"]), (360, 9, 24))
        self.assertEqual((report["records_arrived"], report["records_processed"], report["final_lag"]), (1680, 1680, 0))
        self.assertTrue(report["passed"])

    def test_hot_partition_cannot_use_another_workers_capacity(self):
        report = simulate(3, "skewed")
        self.assertGreater(report["timeline"][-1]["partition_lag"][0], 0)
        self.assertEqual(report["timeline"][-1]["partition_lag"][1:], [0, 0, 0])
        self.assertFalse(report["passed"])

    def test_four_balanced_workers_exceed_cost_budget(self):
        report = simulate(4, "balanced")
        self.assertTrue(report["met_deadline"])
        self.assertEqual(report["cost_units"], 48)
        self.assertFalse(report["passed"])

    def test_invalid_configuration(self):
        for workers, routing in [(0, "balanced"), (5, "balanced"), (True, "balanced"), (2, "unknown")]:
            with self.subTest(workers=workers, routing=routing), self.assertRaises(ValueError):
                simulate(workers, routing)
