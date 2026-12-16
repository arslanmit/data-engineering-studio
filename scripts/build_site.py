"""Build the public static site from an explicit list of source files."""

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "index.html", "site.css", "site.js", "missions.html", "missions.js",
    "learn.html", "learn.css", "learn.js", "curriculum.js", "topics.js", "labs.js", "capstone.js",
)
FIXTURE = ROOT / "pipeline" / "purchase_deliveries.jsonl"


def build(output):
    from scripts.public_missions import build_missions

    rows = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
    output.mkdir(parents=True)
    for name in FILES:
        shutil.copyfile(ROOT / "site" / name, output / name)
    (output / "mission-fixtures.js").write_text(
        "export default " + json.dumps(build_missions(), separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    (output / "fixture.js").write_text(
        "export default " + json.dumps(rows, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output)
