import json
import unittest

from pipeline.revenue import FIXTURE, fingerprint, read_rows, reconcile, run_demo


class RevenueTest(unittest.TestCase):
    def test_read_only_audit_identifies_verified_empty_and_recoverable_gap(self):
        result = run_demo("available")
        self.assertEqual([hour["status"] for hour in result["hours"]],
                         ["verified", "recoverable", "verified", "verified_empty"])
        self.assertIsNone(result["revenue_cents"])
        self.assertEqual(result["restored_rows"], [])

    def test_valid_backfill_restores_exact_source_rows(self):
        result = run_demo("available", recover=True)
        self.assertEqual(result["restored_rows"], read_rows(FIXTURE / "archive.jsonl"))
        self.assertEqual(result["hours"][1]["restored_ids"], ["rev-101", "rev-102"])
        self.assertEqual((result["verified"], result["sales"], result["revenue_cents"]), (True, 4, 1696))

    def test_absent_and_mismatched_archives_never_release_revenue(self):
        for archive, reason in [("unavailable", "source_missing"), ("mismatch", "source_mismatch")]:
            with self.subTest(archive=archive):
                result = run_demo(archive, recover=True)
                self.assertEqual(result["hours"][1]["status"], reason)
                self.assertFalse(result["verified"])
                self.assertIsNone(result["revenue_cents"])
                self.assertEqual(result["restored_rows"], [])

    def test_equal_counts_and_totals_do_not_prove_integrity(self):
        original = read_rows(FIXTURE / "archive.jsonl")
        corrupt = read_rows(FIXTURE / "archive_mismatch.jsonl")
        self.assertEqual(len(original), len(corrupt))
        self.assertEqual(sum(row["cents"] for row in original), sum(row["cents"] for row in corrupt))
        self.assertNotEqual(fingerprint(original), fingerprint(corrupt))

    def test_backfill_replay_does_not_append_duplicates(self):
        manifest = json.loads((FIXTURE / "manifest.json").read_text())
        target = read_rows(FIXTURE / "target.jsonl") + read_rows(FIXTURE / "archive.jsonl")
        result = reconcile(target, list(reversed(target)), manifest, recover=True)
        self.assertEqual(result["restored_rows"], [])
        self.assertEqual((result["sales"], result["revenue_cents"]), (4, 1696))

    def test_partial_target_is_preserved_and_blocked(self):
        manifest = json.loads((FIXTURE / "manifest.json").read_text())
        archive = read_rows(FIXTURE / "archive.jsonl")
        target = read_rows(FIXTURE / "target.jsonl") + archive[:1]
        result = reconcile(target, archive, manifest, recover=True)
        self.assertEqual(result["hours"][1]["status"], "target_conflict")
        self.assertIsNone(result["revenue_cents"])

    def test_target_rejects_boolean_amount(self):
        manifest = json.loads((FIXTURE / "manifest.json").read_text())
        with self.assertRaisesRegex(ValueError, "malformed"):
            reconcile([{"hour": next(iter(manifest)), "event_id": "rev-1", "cents": True}], [], manifest, recover=True)

    def test_archive_cannot_duplicate_an_id_already_in_target(self):
        manifest = json.loads((FIXTURE / "manifest.json").read_text())
        target = read_rows(FIXTURE / "target.jsonl")
        archive = read_rows(FIXTURE / "archive.jsonl")
        archive[0]["event_id"] = target[0]["event_id"]
        hour = archive[0]["hour"]
        manifest[hour]["sha256"] = fingerprint(archive)
        result = reconcile(target, archive, manifest, recover=True)
        self.assertEqual(result["hours"][1]["status"], "id_conflict")
        self.assertEqual(result["restored_rows"], [])
        self.assertIsNone(result["revenue_cents"])

    def test_empty_manifest_cannot_prove_zero_sales(self):
        with self.assertRaisesRegex(ValueError, "manifest hour"):
            reconcile([], [], {}, recover=True)
