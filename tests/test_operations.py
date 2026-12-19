"""Verify real local observations independently of modeled incident windows."""

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from pipeline.operations import EVENTS, latency_percentiles, measure, run, simulations
from pipeline.synthetic import consume


class OperationsTest(unittest.TestCase):
    def test_measured_checkpoint_samples_and_latency(self):
        result = run()
        measured = result["measured"]
        self.assertEqual(measured["source"], "measured")
        self.assertEqual(measured["events"], EVENTS)
        self.assertEqual(measured["attempts"], EVENTS)
        self.assertEqual(measured["samples"], EVENTS)
        self.assertEqual(measured["peak_lag"], EVENTS)
        self.assertEqual(measured["lag"], 0)
        self.assertEqual(measured["error_rate"], 0)
        self.assertGreater(measured["elapsed_s"], 0)
        self.assertEqual(measured["throughput_eps"], round(EVENTS / measured["elapsed_s"], 2))
        self.assertEqual(datetime.fromisoformat(measured["captured_at"]).utcoffset(), timedelta(0))
        self.assertGreaterEqual(measured["freshness_s"], 0)
        for latency in (measured["latency_ms"], *measured["stages_ms"].values()):
            self.assertGreaterEqual(latency["p50"], 0)
            self.assertLessEqual(latency["p50"], latency["p95"])
            self.assertLessEqual(latency["p95"], latency["p99"])
            for key in ("p50", "p95", "p99"):
                self.assertLessEqual(latency[key], measured["latency_ms"][key])
        json.dumps(result, allow_nan=False)

    def test_measurement_cleans_temp_files(self):
        with tempfile.TemporaryDirectory() as test_directory:
            def workspace(**kwargs):
                return tempfile.TemporaryDirectory(dir=test_directory, **kwargs)

            with patch("pipeline.operations.TemporaryDirectory", side_effect=workspace):
                measure()
                self.assertEqual(list(Path(test_directory).iterdir()), [])

    def test_failed_transaction_is_not_reported_as_processed_or_timed(self):
        calls = 0

        def fail_one(db, size):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise sqlite3.OperationalError("Test transaction failure")
            return consume(db, size)

        with patch("pipeline.operations.consume", side_effect=fail_one):
            measured = measure()
        self.assertEqual(measured["events"], EVENTS - 1)
        self.assertEqual(measured["samples"], EVENTS - 1)
        self.assertEqual(measured["lag"], 1)
        self.assertEqual(measured["error_rate"], 1 / EVENTS)
        self.assertEqual(measured["health"], "critical")
        self.assertIn("One or more consumer commits failed", measured["alerts"])

    def test_slow_consumer_has_backlog_and_recovers_but_fails_window_slo(self):
        report = simulations()
        self.assertNotIn("measured", report)
        self.assertEqual(report, simulations())
        incident = report["simulations"]["slow_consumer"]
        self.assertEqual(incident["source"], "simulation")
        timeline = incident["timeline"]
        self.assertEqual([sample["lag"] for sample in timeline], [0, 0, 4, 8, 12, 6, 0, 0])
        self.assertEqual(timeline[-1]["health"], "healthy")
        self.assertEqual(timeline[-1]["alerts"], [])
        self.assertEqual(incident["slo"]["good"], 4)
        self.assertEqual(incident["slo"]["eligible"], 8)
        self.assertFalse(incident["slo"]["met"])
        self.assertTrue(incident["sla"]["met"])
        previous_lag = 0
        for window in timeline:
            self.assertEqual(window["lag"], previous_lag + window["arrivals"] - window["throughput_eps"])
            self.assertLessEqual(window["throughput_eps"], window["capacity"])
            previous_lag = window["lag"]

    def test_stale_source_alerts_with_zero_lag(self):
        incident = simulations()["simulations"]["stale_source"]
        timeline = incident["timeline"]
        self.assertTrue(all(window["lag"] == 0 for window in timeline))
        self.assertEqual(timeline[4]["health"], "degraded")
        self.assertEqual(timeline[5]["health"], "critical")
        self.assertEqual(timeline[5]["throughput_eps"], 0)
        self.assertIsNone(timeline[5]["latency_ms"]["p95"])
        self.assertEqual(timeline[-1]["freshness_s"], 1)
        self.assertEqual(timeline[-1]["health"], "healthy")
        self.assertFalse(incident["sla"]["met"])

    def test_nearest_rank_percentiles_and_missing_samples(self):
        self.assertEqual(latency_percentiles(range(1, 101)), {"p50": 50, "p95": 95, "p99": 99})
        self.assertEqual(latency_percentiles([]), {"p50": None, "p95": None, "p99": None})
