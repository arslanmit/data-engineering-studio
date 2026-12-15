import unittest

from pipeline.incident import EXPECTED_IDS, PAYLOADS, run_incident
from pipeline.traffic import simulate


class IncidentTest(unittest.TestCase):
    def test_combined_success_accounts_for_payloads_and_preserves_exact_revenue(self):
        result = run_incident(2, "balanced", "quarantine", "committed")
        self.assertTrue(all(result["gates"].values()))
        self.assertEqual((result["traffic"]["drain_second"], result["traffic"]["cost_units"]), (10, 24))
        self.assertEqual((result["accepted"], result["delivered_payloads"]), (len(EXPECTED_IDS), len(PAYLOADS)))
        self.assertEqual(result["traffic"]["timeline"][3]["processed"], 0)
        self.assertEqual({row["reason"] for row in result["quarantine"]}, {"invalid_json", "invalid_amount"})
        self.assertEqual({row["offset"]: row["raw"] for row in result["quarantine"]},
                         {250: PAYLOADS[250], 1100: PAYLOADS[1100]})
        self.assertEqual(result["replayed_ids"], ["sale-103"])
        self.assertEqual(result["checkpoint_after"], 5)
        self.assertEqual((result["sales"], result["revenue_cents"]), (5, 2095))
        self.assertTrue(result["release"])

    def test_trace_cannot_deliver_during_pause_or_before_arrival(self):
        result = simulate(2, "balanced", pause_second=4, trace_offsets=range(1, 1681))
        deliveries = result["traced_deliveries"]
        self.assertEqual(len(deliveries), result["records_processed"])
        self.assertEqual({tick["offset"] for tick in deliveries}, set(range(1, 1681)))
        for tick in result["timeline"]:
            self.assertEqual(tick["processed"], sum(item["second"] == tick["second"] for item in deliveries))
        self.assertTrue(all(item["second"] != 4 for item in deliveries))
        self.assertTrue(all(
            sum(tick["arrivals"] for tick in result["timeline"][:item["second"]]) >= item["offset"]
            for item in deliveries
        ))

    def test_slow_consumers_produce_a_real_incomplete_sample(self):
        result = run_incident(1, "skewed", "quarantine", "committed")
        self.assertFalse(result["gates"]["capacity"])
        self.assertLess(result["delivered_payloads"], len(PAYLOADS))
        self.assertEqual(result["missing_ids"], ["sale-103", "sale-104"])
        self.assertIsNone(result["revenue_cents"])

    def test_silent_drop_blocks_release_even_when_sales_match(self):
        result = run_incident(2, "balanced", "discard", "committed")
        self.assertEqual(result["discarded"], 2)
        self.assertTrue(result["gates"]["revenue_reconciliation"])
        self.assertFalse(result["gates"]["packet_accounting"])
        self.assertFalse(result["release"])

    def test_skipping_offset_blocks_recovery_and_revenue(self):
        result = run_incident(2, "balanced", "quarantine", "optimistic")
        self.assertFalse(result["gates"]["durable_replay"])
        self.assertFalse(result["gates"]["revenue_reconciliation"])
        self.assertEqual(result["missing_ids"], ["sale-104"])
        self.assertIsNone(result["revenue_cents"])

    def test_budget_blocks_otherwise_complete_run(self):
        result = run_incident(4, "balanced", "quarantine", "committed")
        self.assertFalse(result["traffic"]["within_budget"])
        self.assertEqual(result["traffic"]["cost_units"], 48)
        self.assertTrue(result["gates"]["revenue_reconciliation"])
        self.assertFalse(result["release"])

    def test_rewind_preserves_revenue(self):
        result = run_incident(2, "balanced", "quarantine", "beginning")
        self.assertEqual(len(result["replayed_ids"]), 3)
        self.assertEqual(result["revenue_cents"], 2095)
