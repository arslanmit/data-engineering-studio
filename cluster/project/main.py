"""The worker: take one delivery after another, write the award down first, and confirm the delivery only then."""

import json
import os
import signal
import sys
import time
import urllib.request
from pathlib import Path

SOURCE, LEDGER = os.environ["SOURCE"], Path(os.environ["LEDGER"])


def ask(body=None):
    """Ask the source for the next delivery, or tell it which one is safe."""
    request = urllib.request.Request(SOURCE, headers={"Authorization": f"Bearer {os.environ['PASSWORD']}"},
                                     data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.load(answer)


def write_down(award):
    """A file gets its name only when it is complete. The name is the ID, so the same event twice is one award."""
    draft = LEDGER / "draft"
    with draft.open("w", encoding="utf-8") as file:
        json.dump(award, file)
        file.flush()
        os.fsync(file.fileno())
    draft.replace(LEDGER / f"{award['event_id']}.json")


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # Kubernetes asks before it kills.
    LEDGER.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            found = ask()
            if "delivery" in found:
                write_down(found["delivery"])
                ask({"number": found["number"]})
                continue
        except OSError as error:
            print(f"The source does not answer: {error}", flush=True)
        time.sleep(0.2)


if __name__ == "__main__":
    main()
