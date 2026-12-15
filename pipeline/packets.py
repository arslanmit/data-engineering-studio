"""Validate synthetic event packets while preserving each source line."""

import argparse
import json
import re
from pathlib import Path

FIXTURE = Path(__file__).with_name("event_packets.jsonl")
FIELDS = {"event_id", "schema_version", "event_type", "level"}
EVENT_TYPES = {"level_started", "level_finished"}


class DuplicateKeyError(ValueError):
    """A JSON object declared the same key twice."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(key)
        result[key] = value
    return result


def reject_constant(token):
    raise ValueError(f"Unsupported JSON constant: {token}")


def validate_record(record):
    if not isinstance(record, dict):
        return "not_object"
    if FIELDS - record.keys():
        return "missing_field"
    if record.keys() - FIELDS:
        return "unexpected_field"
    if type(record["schema_version"]) is not int or record["schema_version"] != 1:
        return "unsupported_schema"
    event_id = record["event_id"]
    if not isinstance(event_id, str) or not re.fullmatch(r"evt-[0-9]{1,12}", event_id):
        return "invalid_event_id"
    event_type = record["event_type"]
    if not isinstance(event_type, str) or event_type not in EVENT_TYPES:
        return "invalid_event_type"
    if type(record["level"]) is not int or not 1 <= record["level"] <= 999:
        return "invalid_level"
    return None


def route_packets(lines, *, validator=validate_record):
    decisions = []
    for line_number, line in enumerate(lines, start=1):
        raw = line.rstrip("\r\n")
        try:
            event = json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)
            issue = validator(event)
        except DuplicateKeyError:
            issue = "duplicate_key"
        except (ValueError, RecursionError):
            issue = "invalid_json"
        if issue is None:
            decisions.append({"line": line_number, "status": "accepted", "event": event})
        else:
            decisions.append({"line": line_number, "status": "quarantined", "reason": issue, "raw": raw})
    return decisions


def run_fixture():
    with FIXTURE.open(encoding="utf-8") as source:
        return route_packets(source)


def write_decisions(decisions, output_dir):
    """Create separate accepted and quarantine JSONL files in a new directory."""
    output_dir.mkdir()
    with ((output_dir / "accepted.jsonl").open("x", encoding="utf-8") as accepted,
          (output_dir / "quarantine.jsonl").open("x", encoding="utf-8") as quarantine):
        for row in decisions:
            destination = accepted if row["status"] == "accepted" else quarantine
            destination.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=FIXTURE, help="Synthetic JSONL file")
    parser.add_argument("--output-dir", type=Path, help="New directory for accepted and quarantine JSONL")
    args = parser.parse_args()
    with args.input.open(encoding="utf-8") as source:
        decisions = route_packets(source)
    if args.output_dir:
        write_decisions(decisions, args.output_dir)
    print(json.dumps(decisions, ensure_ascii=False, indent=2))
