"""Serve the synthetic mission and its fixed SQL report on loopback."""

import argparse
import inspect
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pipeline.incident import POLICIES, run_incident
from pipeline.packets import FIXTURE as PACKET_FIXTURE
from pipeline.packets import route_packets
from pipeline.purchases import QUALITY_SQL, SQL, run_mission
from pipeline.recovery import CHOICES, STREAM, advance_checkpoint, run_demo
from pipeline.revenue import REPORT_SQL, SOURCE_FILES, run_demo as run_revenue
from pipeline.traffic import simulate

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/incident": ("incident.html", "text/html; charset=utf-8"),
    "/incident.js": ("incident.js", "text/javascript; charset=utf-8"),
    "/revenue": ("revenue.html", "text/html; charset=utf-8"),
    "/revenue.js": ("revenue.js", "text/javascript; charset=utf-8"),
    "/recovery": ("recovery.html", "text/html; charset=utf-8"),
    "/recovery.js": ("recovery.js", "text/javascript; charset=utf-8"),
    "/packets": ("packets.html", "text/html; charset=utf-8"),
    "/packets.js": ("packets.js", "text/javascript; charset=utf-8"),
    "/traffic": ("traffic.html", "text/html; charset=utf-8"),
    "/traffic.js": ("traffic.js", "text/javascript; charset=utf-8"),
    "/": ("index.html", "text/html; charset=utf-8"),
    "/studio.css": ("studio.css", "text/css; charset=utf-8"),
    "/studio.js": ("studio.js", "text/javascript; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ASSETS:
            filename, content_type = ASSETS[url.path]
            self.respond(content_type, (ROOT / filename).read_bytes())
        elif url.path == "/fixtures/packets":
            self.respond("text/plain; charset=utf-8", PACKET_FIXTURE.read_bytes())
        elif url.path == "/api/incident":
            self.incident(url.query)
        elif url.path == "/api/revenue":
            self.revenue(url.query)
        elif url.path == "/api/recovery":
            self.recovery(url.query)
        elif url.path == "/api/packets":
            self.packets(url.query)
        elif url.path == "/api/traffic":
            self.traffic(url.query)
        elif url.path == "/api/report":
            self.report(url.query)
        else:
            self.send_error(404)

    def incident(self, query):
        params = parse_qs(query, keep_blank_values=True)
        if (len(query) > 128 or set(params) != {"workers", "routing", "policy", "restore"}
                or any(len(values) != 1 for values in params.values())):
            self.send_error(400)
            return
        workers, routing, policy, restore = (params[key][0] for key in ("workers", "routing", "policy", "restore"))
        if workers not in {"1", "2", "3", "4"} or policy not in POLICIES or restore not in CHOICES:
            self.send_error(400)
            return
        try:
            report = run_incident(int(workers), routing, policy, restore)
        except ValueError:
            self.send_error(400)
            return
        self.respond("application/json", json.dumps(report).encode())

    def revenue(self, query):
        params = parse_qs(query, keep_blank_values=True)
        archive = params.get("archive", [])
        action = params.get("action", [])
        if (len(query) > 64 or set(params) != {"archive", "action"} or len(archive) != 1
                or archive[0] not in SOURCE_FILES or action not in (["audit"], ["restore"])):
            self.send_error(400)
            return
        report = run_revenue(archive[0], recover=action == ["restore"])
        report["sql"] = REPORT_SQL.strip()
        self.respond("application/json", json.dumps(report).encode())

    def recovery(self, query):
        params = parse_qs(query, keep_blank_values=True)
        choices = params.get("restore", [])
        if len(query) > 64 or set(params) != {"restore"} or len(choices) != 1 or choices[0] not in CHOICES:
            self.send_error(400)
            return
        report = run_demo(choices[0])
        report["source"] = [{"id": event_id, "cents": cents} for event_id, cents in STREAM]
        report["code"] = inspect.getsource(advance_checkpoint)
        self.respond("application/json", json.dumps(report).encode())

    def packets(self, query):
        params = parse_qs(query, keep_blank_values=True)
        choices = params.get("accepted", [])
        if len(query) > 64 or set(params) != {"accepted"} or len(choices) != 1:
            self.send_error(400)
            return

        with PACKET_FIXTURE.open(encoding="utf-8") as source:
            decisions = route_packets(source)
        selected = choices[0].split(",") if choices[0] else []
        lines = {str(row["line"]) for row in decisions}
        if len(selected) != len(set(selected)) or not set(selected) <= lines:
            self.send_error(400)
            return
        expected = {str(row["line"]) for row in decisions if row["status"] == "accepted"}
        report = {
            "accepted": len(expected),
            "quarantined": len(decisions) - len(expected),
            "correct": set(selected) == expected,
            "decisions": decisions,
            "code": inspect.getsource(route_packets),
        }
        self.respond("application/json", json.dumps(report).encode())

    def traffic(self, query):
        params = parse_qs(query, keep_blank_values=True)
        workers = params.get("workers", [])
        routing = params.get("routing", [])
        if (len(query) > 64 or set(params) != {"workers", "routing"}
                or len(workers) != 1 or len(routing) != 1 or workers[0] not in {"1", "2", "3", "4"}):
            self.send_error(400)
            return
        try:
            result = simulate(int(workers[0]), routing[0])
        except ValueError:
            self.send_error(400)
            return
        self.respond("application/json", json.dumps(result).encode())

    def report(self, query):
        params = parse_qs(query, keep_blank_values=True)
        values = params.get("selected", [""])
        if len(query) > 64 or len(values) != 1:
            self.send_error(400)
            return
        selected = values[0].split(",") if values[0] else []
        if len(selected) != len(set(selected)) or not set(selected) <= {"0", "1", "2"}:
            self.send_error(400)
            return

        rows, report = run_mission()
        choices = [rows[int(index)] for index in selected]
        unique_ids = {row["transaction_id"] for row in choices}
        report.update(
            engine="DuckDB",
            source="synthetic",
            correct=len(choices) == report["sales"] == len(unique_ids),
            selected_cents=sum(row["cents"] for row in choices),
            sql=SQL.strip(),
            quality_sql=QUALITY_SQL.strip(),
        )
        self.respond("application/json", json.dumps(report).encode())

    def respond(self, content_type, body):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=18765, type=int)
    args = parser.parse_args()
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Data Odyssey available at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
