"""The pictures of the local Studio draw the numbers that its pipeline answers, and its links lead to the right place."""

import json
import socket
import subprocess
import threading
import unittest
from http.client import HTTPConnection
from itertools import product
from urllib.parse import urlencode

from pipeline.incident import POLICIES
from pipeline.recovery import CHOICES
from pipeline.revenue import SOURCE_FILES
from pipeline.traffic import ROUTING_WEIGHTS
from web.server import ASSETS, MISSIONS, PUBLIC, ROOT, Handler, Studio, numbers

PUBLIC_SITE = "https://arslanmit.github.io/data-engineering-studio"
WORKERS = range(1, 5)


class QuietHandler(Handler):
    def log_message(self, format_string, *args):
        pass


class MissionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = Studio(("127.0.0.1", 0), QuietHandler)
        cls.addClassCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)
        cls.port = server.server_port
        cls.drawn = {name: cls.module(name) for name in ("mission-fixtures", "fixture")}

    @classmethod
    def ask(cls, address):
        connection = HTTPConnection("127.0.0.1", cls.port, timeout=30)
        try:
            connection.request("GET", address)
            response = connection.getresponse()
            return response, response.read()
        finally:
            connection.close()

    @classmethod
    def module(cls, name):
        """Read a module that the server writes. The browser gets the same bytes."""
        response, body = cls.ask(f"/{name}.js")
        assert response.status == 200 and response.headers["Content-Type"].startswith("text/javascript"), name
        return json.loads(body.decode().removeprefix("export default ").rstrip(";\n"))

    def run_mission(self, address, **choice):
        response, body = self.ask(f"{address}?{urlencode(choice)}")
        self.assertEqual(response.status, 200, choice)
        return json.loads(body)

    def test_a_picture_draws_what_the_run_answers(self):
        """Each case is a real run. The picture may know more, for example how busy a worker was, but nothing else."""
        missions = self.drawn["mission-fixtures"]
        choices = [
            *(("traffic", f"{workers} workers · {routing}", "/api/traffic", {"workers": workers, "routing": routing})
              for workers, routing in product(WORKERS, ROUTING_WEIGHTS)),
            *(("recovery", restore, "/api/recovery", {"restore": restore}) for restore in CHOICES),
            *(("revenue", f"{archive} · {action}", "/api/revenue", {"archive": archive, "action": action})
              for archive, action in product(SOURCE_FILES, ("audit", "restore"))),
            *(("incident", f"{workers} workers · {routing} · {policy} · {restore}", "/api/incident",
               {"workers": workers, "routing": routing, "policy": policy, "restore": restore})
              for workers, routing, policy, restore in product(WORKERS, ROUTING_WEIGHTS, POLICIES, CHOICES)),
        ]
        for mission in ("traffic", "recovery", "revenue", "incident"):
            self.assertEqual({case for name, case, *_ in choices if name == mission}, set(missions[mission]), mission)
        for mission, case, address, choice in choices:
            with self.subTest(mission=mission, case=case):
                answer, picture = self.run_mission(address, **choice), missions[mission][case]
                shared = answer.keys() & picture.keys()
                self.assertEqual({key: answer[key] for key in shared}, {key: picture[key] for key in shared})
                self.assertLessEqual(answer.keys() - shared, {"sql", "source", "code"})
                self.assertLessEqual(picture.keys() - shared, {"busy", "archive_rows", "late"})

    def test_the_packets_and_the_deliveries_are_the_same_ones(self):
        packets = self.drawn["mission-fixtures"]["packets"]
        answer = self.run_mission("/api/packets", accepted="1,4")
        self.assertEqual(sorted((row for rows in packets.values() for row in rows), key=lambda row: row["line"]), answer["decisions"])
        cents = [row["cents"] for row in self.drawn["fixture"]]
        report = self.run_mission("/api/report", selected="0,1,2")
        self.assertEqual((report["raw_cents"], report["selected_cents"], len(cents)), (sum(cents), sum(cents), 3))
        self.assertEqual(report["sales"], len({row["transaction_id"] for row in self.drawn["fixture"]}))

    def test_packets_that_never_arrive_have_a_name(self):
        """The picture of the four checks shows them as waiting and not as lost."""
        for case, run in self.drawn["mission-fixtures"]["incident"].items():
            with self.subTest(case=case):
                self.assertEqual(len(run["late"]), run["expected_payloads"] - run["delivered_payloads"])
                self.assertLessEqual({name for name in run["late"] if name.startswith("sale-")}, set(run["missing_ids"]))
                self.assertEqual(sum(name.startswith("invalid-") for name in run["late"]) + len(run["quarantine"]) + run["discarded"], 2)

    def test_the_links_of_the_map_lead_to_the_missions_here(self):
        cases = {"/missions.html": "/", "/missions.html?mission=unknown": "/", "/architecture.html": "/architecture",
                 "/learn.html?lesson=sql": PUBLIC_SITE + "/learn.html?lesson=sql", "/lakehouse.html": PUBLIC_SITE + "/lakehouse.html",
                 **{f"/missions.html?mission={name}": address for name, address in MISSIONS.items()}}
        for address, target in cases.items():
            with self.subTest(address=address):
                response, _ = self.ask(address)
                self.assertEqual((response.status, response.headers["Location"]), (302, target))
        for address in MISSIONS.values():
            self.assertIn(address, ASSETS)
        self.assertEqual(PUBLIC & (ASSETS.keys() | {"/index.html", "/missions.html"}), set())

    def test_the_map_knows_which_stops_are_here(self):
        """Progress and next stop keep to the stops of this Studio. web/home.js names them, the server decides."""
        script = """Promise.all([import('./site/stops.js'), import('./web/home.js')]).then(([{stops}, {offered}]) =>
          console.log(JSON.stringify(stops.map(stop => [stop.href, offered(stop)]))))"""
        listed = json.loads(subprocess.run(["node", "-e", script], cwd=ROOT.parent, check=True, capture_output=True, text=True).stdout)
        self.assertEqual((len(listed), sum(here for _, here in listed)), (39, 17))
        for href, here in listed:
            with self.subTest(href=href):
                response, _ = self.ask(href.removeprefix(".").split("#")[0])
                self.assertEqual(not response.headers.get("Location", "").startswith(PUBLIC_SITE), here)

    def test_a_silent_connection_keeps_nobody_waiting(self):
        """Browsers open connections in advance. The Studio used to wait for the first word of each of them."""
        with socket.create_connection(("127.0.0.1", self.port)), socket.create_connection(("127.0.0.1", self.port)):
            for address in ("/studio.css", "/api/recovery?restore=committed"):
                connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
                self.addCleanup(connection.close)
                connection.request("GET", address)
                self.assertEqual(connection.getresponse().status, 200)

    def test_every_file_of_the_studio_is_there(self):
        for address, (name, _) in ASSETS.items():
            with self.subTest(address=address):
                self.assertTrue((ROOT / name).is_file())
        self.assertIs(numbers(), numbers(), "the missions run again for each page")


if __name__ == "__main__":
    unittest.main()
