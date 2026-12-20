"""Test the localhost notebook API using real disposable Spark cells."""

import functools
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import subprocess
import tempfile
from threading import Thread
import unittest

from lakehouse.runner.server import NotebookHandler, run_cell


class NotebookSmoke(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(NotebookHandler, directory=self.directory.name)
        )
        self.addCleanup(self.server.server_close)
        worker = Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.server.shutdown)

    def post(self, language, code, *, path="/api/cell", origin=None, host=None):
        local = f"127.0.0.1:{self.server.server_port}"
        connection = HTTPConnection(local, timeout=240)
        try:
            connection.request("POST", path, json.dumps({"language": language, "code": code}), {
                "Content-Type": "application/json", "Origin": origin or f"http://{local}",
                "Host": host or local,
            })
            response = connection.getresponse()
            body = response.read()
            return response.status, json.loads(body) if response.status != 403 else None
        finally:
            connection.close()

    def test_origins_and_invalid_language(self):
        self.assertEqual(self.post("scala", "123", origin="http://localhost")[0], 403)
        self.assertEqual(self.post("scala", "123", host="localhost")[0], 403)
        self.assertEqual(self.post("bash", "123")[0], 400)

    def test_local_runtime(self):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        try:
            connection.request("GET", "/api/runtime")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), {"spark": True})
        finally:
            connection.close()

    def test_private_sql_grading(self):
        path = "/api/grade"
        status, passed = self.post(
            "sql", "SELECT player, sum(points) AS total FROM events "
            "WHERE points > 0 GROUP BY player ORDER BY player", path=path,
        )
        self.assertEqual(status, 200)
        self.assertTrue(passed["passed"])
        status, failed = self.post(
            "sql", "SELECT player, sum(points) AS total FROM events GROUP BY player ORDER BY player",
            path=path,
        )
        self.assertEqual(status, 200)
        self.assertFalse(failed["passed"])
        status, counted = self.post(
            "sql-count", "SELECT player, count(*) AS awards FROM events "
            "WHERE points > 0 GROUP BY player ORDER BY player", path=path,
        )
        self.assertEqual(status, 200)
        self.assertTrue(counted["passed"])

    def test_all_three_languages(self):
        examples = {
            "sql": "SELECT sum(id) AS total FROM range(8)",
            "pyspark": "spark.range(8).selectExpr('sum(id) AS total').show()",
            "scala": 'spark.range(8).selectExpr("sum(id) AS total").show()',
        }
        for language, code in examples.items():
            with self.subTest(language=language):
                status, result = self.post(language, code)
                self.assertEqual(status, 200)
                self.assertEqual(result.get("exitCode"), 0, result)
                self.assertRegex(result["output"], r"\|\s*28\s*\|")

    def test_timeout_releases_the_container(self):
        def cells():
            return set(subprocess.check_output([
                "docker", "ps", "--all", "--quiet", "--filter", "label=studio.spark-notebook=true",
            ], text=True).splitlines())

        before = cells()
        result = run_cell("pyspark", "while True: pass", timeout=1)
        self.assertEqual(result["error"], "Cell timed out.", result)
        self.assertLessEqual(cells(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
