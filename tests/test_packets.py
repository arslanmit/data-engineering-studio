import json
import unittest

from pipeline.packets import FIXTURE, route_packets, run_fixture


class PacketsTest(unittest.TestCase):
    def test_fixture_routes_every_line_once(self):
        report = run_fixture()
        self.assertEqual([row["line"] for row in report], list(range(1, 8)))
        self.assertEqual([row["event"]["event_id"] for row in report if row["status"] == "accepted"],
                         ["evt-101", "evt-104"])
        self.assertEqual([row.get("reason") for row in report], [
            None, "missing_field", "unsupported_schema", None, "invalid_level", "invalid_json", "duplicate_key",
        ])
        for row in report:
            if row["status"] == "quarantined":
                self.assertEqual(row["raw"], FIXTURE.read_text().splitlines()[row["line"] - 1])
                self.assertNotIn("event", row)

    def test_unsupported_types_fail_closed(self):
        rows = route_packets([
            "[]", "null", "", '{"level":NaN}', '{"level":Infinity}',
            '{"event_id":"evt-2","schema_version":true,"event_type":"level_started","level":2}',
            '{"event_id":"evt-2","schema_version":1,"event_type":[],"level":2}',
            '{"event_id":"evt-2","schema_version":1,"event_type":"level_started","level":true}',
        ])
        self.assertEqual([row["reason"] for row in rows], [
            "not_object", "not_object", "invalid_json", "invalid_json", "invalid_json",
            "unsupported_schema", "invalid_event_type", "invalid_level",
        ])

    def test_schema_field_and_identifier_boundaries(self):
        base = {"event_id": "evt-2", "schema_version": 1, "event_type": "level_started", "level": 2}
        cases = [
            ({"level": 1}, None), ({"level": 999}, None), ({"level": 0}, "invalid_level"),
            ({"level": 1000}, "invalid_level"), ({"level": 1.0}, "invalid_level"),
            ({"event_id": []}, "invalid_event_id"), ({"event_id": "evt-a"}, "invalid_event_id"),
            ({"surplus": 1}, "unexpected_field"),
        ]
        for changes, reason in cases:
            with self.subTest(changes=changes):
                row, = route_packets([json.dumps(base | changes)])
                self.assertEqual(row.get("reason"), reason)
                self.assertEqual(row["status"], "accepted" if reason is None else "quarantined")

    def test_empty_stream_has_no_decisions(self):
        self.assertEqual(route_packets([]), [])
