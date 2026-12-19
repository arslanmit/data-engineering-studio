"""Verify measurement boundaries at the Studio API and static release."""

import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

from scripts.build_site import build
from web.server import Handler


class OperationsDelivery(unittest.TestCase):
    def test_static_build_rejects_simulation_as_measurement(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "site"
            evidence = {"measured": {"source": "simulation"}, "simulations": {}}
            with patch("pipeline.operations.run", return_value=evidence):
                with self.assertRaisesRegex(ValueError, "mislabeled operations"):
                    build(target)
            self.assertFalse((target / "operations.json").exists())

    def test_only_fixed_same_origin_workload_can_run(self):
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            origin = f"http://127.0.0.1:{server.server_port}"
            try:
                with patch("web.server.run_operations", side_effect=RuntimeError("private detail")) as run:
                    for site, body, expected in [
                        ("https://example.org", "{}", 403),
                        (origin, '{"events": 1000000}', 400),
                        (origin, "{}", 500),
                    ]:
                        conn = HTTPConnection(*server.server_address, timeout=5)
                        try:
                            conn.request("POST", "/api/operations", body,
                                         {"Origin": site, "Content-Type": "application/json"})
                            response = conn.getresponse()
                            self.assertEqual(response.status, expected)
                            self.assertNotIn(b"private detail", response.read())
                        finally:
                            conn.close()
                    run.assert_called_once_with()
            finally:
                server.shutdown()
                worker.join(5)
