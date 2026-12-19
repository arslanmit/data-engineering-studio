"""A failed exercise must never be packaged as a verified public replay."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.build_site import build


class ReliabilityBuild(unittest.TestCase):
    def test_incomplete_proof_stops_build(self):
        for check in ("blocked", "recovered", "idempotent"):
            with self.subTest(check=check), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "site"
                result = dict(blocked=True, recovered=True, idempotent=True)
                result[check] = False
                with patch("pipeline.reliability.run", return_value=result):
                    with self.assertRaisesRegex(ValueError, "Unverified recovery"):
                        build(target)
                self.assertFalse((target / "reliability.json").exists())
