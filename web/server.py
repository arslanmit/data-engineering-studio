"""Serve the synthetic mission and its fixed SQL report on loopback."""

import argparse
import csv
import io
import inspect
import ipaddress
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import time
from contextlib import ExitStack, closing, nullcontext
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit

import duckdb

from pipeline.bronze_report import PartitionError, available_ranges, report as bronze_report
from pipeline.incident import POLICIES, run_incident
from pipeline.packets import FIXTURE as PACKET_FIXTURE
from pipeline.packets import route_packets
from pipeline.purchases import QUALITY_SQL, SQL, run_mission
from pipeline.recovery import CHOICES, STREAM, advance_checkpoint, run_demo
from pipeline.operations import run as run_operations
from pipeline.reliability import SCENARIOS, run as run_reliability
from pipeline.revenue import REPORT_SQL, SOURCE_FILES, run_demo as run_revenue
from pipeline.python_lab import evaluate as evaluate_python
from pipeline.python_lab import load_private_cases
from pipeline.sql_lab import evaluate
from pipeline.traffic import simulate
from pipeline.visitor import grant, ingest, open_intake, revoke
from web.interview import Interview
from web.remote_exercises import RemoteExercises
from web.script_runner import run_script

ROOT = Path(__file__).resolve().parent
from scripts.analytics_assets import ASSETS as SQL_FILES, payload
from scripts.build_site import FILES, modules
from scripts.pictures import payload as pictures
from scripts.site_look import LABS, LOOK, SCENES

ASSETS = {
    **{"/" + name: ("../site/" + name, "text/css" if name.endswith(".css") else "text/javascript")
       for name in (*LOOK, *SCENES, *LABS, "curriculum.js", "topics.js", "site.css", "site.js")},
    # This Studio opens with a mission. The homepage of the public site with its map stands beside it.
    "/map": ("../site/index.html", "text/html; charset=utf-8"),
    "/home.js": ("home.js", "text/javascript; charset=utf-8"),
    "/mission.js": ("mission.js", "text/javascript; charset=utf-8"),
    "/whiteboard.html": ("../site/whiteboard.html", "text/html; charset=utf-8"),
    "/whiteboard.css": ("../site/whiteboard.css", "text/css"),
    "/board-canvas.css": ("../site/board-canvas.css", "text/css"),
    **{"/" + name: ("../site/" + name, "text/javascript")
       for name in ("flow-player.js", "board-review.js", "board-canvas.js", "whiteboard.js")},
    "/simulator.html": ("../site/simulator.html", "text/html; charset=utf-8"),
    "/simulator.css": ("../site/simulator.css", "text/css"),
    "/sim-stage.css": ("../site/sim-stage.css", "text/css"),
    **{"/" + name: ("../site/" + name, "text/javascript")
       for name in ("simulator.js", "sim-stage.js", "sim-data.js")},
    "/technical.html": ("../site/technical.html", "text/html; charset=utf-8"),
    "/technical.css": ("../site/technical.css", "text/css"),
    **{"/" + name: ("../site/" + name, "text/javascript")
       for name in ("technical.js", "delivery-nodes.js", "stream-nodes.js")},
    "/atlas.html": ("../site/atlas.html", "text/html; charset=utf-8"),
    **{"/" + name: ("../site/" + name, mime) for name, mime in SQL_FILES.items()},
    "/analytics": ("../site/analytics.html", "text/html"),
    "/architecture": ("../site/architecture.html", "text/html; charset=utf-8"),
    "/architecture.css": ("../site/architecture.css", "text/css; charset=utf-8"),
    "/architecture.js": ("../site/architecture.js", "text/javascript; charset=utf-8"),
    "/design-lessons.js": ("../site/design-lessons.js", "text/javascript; charset=utf-8"),
    "/resilience": ("../site/resilience.html", "text/html; charset=utf-8"),
    "/resilience.css": ("../site/resilience.css", "text/css; charset=utf-8"),
    "/resilience.js": ("../site/resilience.js", "text/javascript; charset=utf-8"),
    "/resilience.json": ("../docs/evidence/resilience.json", "application/json"),
    "/streaming": ("../site/streaming.html", "text/html; charset=utf-8"),
    "/streaming.css": ("../site/streaming.css", "text/css; charset=utf-8"),
    "/streaming.js": ("../site/streaming.js", "text/javascript; charset=utf-8"),
    "/streaming.json": ("../docs/evidence/streaming.json", "application/json"),
    "/operations": ("operations.html", "text/html; charset=utf-8"),
    "/operations.css": ("operations.css", "text/css; charset=utf-8"),
    "/operations.js": ("operations.js", "text/javascript; charset=utf-8"),
    "/bronze": ("bronze.html", "text/html; charset=utf-8"),
    "/bronze.js": ("bronze.js", "text/javascript; charset=utf-8"),
    "/guest": ("guest.html", "text/html; charset=utf-8"),
    "/interview.js": ("interview.js", "text/javascript; charset=utf-8"),
    "/presenter": ("presenter.html", "text/html; charset=utf-8"),
    "/presenter.js": ("presenter.js", "text/javascript; charset=utf-8"),
    "/remote-exercises": ("remote-exercises.html", "text/html; charset=utf-8"),
    "/remote-exercises.js": ("remote-exercises.js", "text/javascript; charset=utf-8"),
    "/python-interview": ("python-interview.html", "text/html; charset=utf-8"),
    "/python-interview.js": ("python-interview.js", "text/javascript; charset=utf-8"),
    "/python-script-lab": ("python-script-lab.html", "text/html; charset=utf-8"),
    "/python-script-lab.js": ("python-script-lab.js", "text/javascript; charset=utf-8"),
    "/python-lab": ("python-lab.html", "text/html; charset=utf-8"),
    "/sql-lab": ("sql-lab.html", "text/html; charset=utf-8"),
    "/sql-lab.js": ("sql-lab.js", "text/javascript; charset=utf-8"),
    '/consent': ('consent.html', 'text/html; charset=utf-8'),
    '/consent.js': ('consent.js', 'text/javascript; charset=utf-8'),
    "/incident": ("incident.html", "text/html; charset=utf-8"),
    "/incident.js": ("incident.js", "text/javascript; charset=utf-8"),
    "/revenue": ("revenue.html", "text/html; charset=utf-8"),
    "/revenue.js": ("revenue.js", "text/javascript; charset=utf-8"),
    "/reliability": ("reliability.html", "text/html; charset=utf-8"),
    "/reliability.js": ("reliability.js", "text/javascript; charset=utf-8"),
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
# These pages have a short address here. The links between the stops use the name of the public file.
SHORT = {"/" + name + ".html" for name in ("architecture", "streaming", "resilience", "operations", "reliability")}
# The missions run here for real, and each of them has a page. The links use the names of the public Mission Lab.
MISSIONS = {"purchase": "/", **{name: "/" + name for name in ("traffic", "packets", "recovery", "revenue", "incident")}}
# And these pages exist only on the public site.
PUBLIC = {"/" + name for name in FILES if name.endswith(".html")} - ASSETS.keys() - SHORT - {"/index.html", "/missions.html"}
NUMBERS = {"/mission-fixtures.js", "/fixture.js"}


@lru_cache
def numbers():
    """The pictures of the missions draw what the pipeline computes here. The last mission has every choice of its form."""
    return {"/" + name: text.encode() for name, text in modules(every_choice=True).items()}


class Studio(ThreadingHTTPServer):
    """A browser opens connections before it knows what to ask for. A silent one must not keep the others waiting."""
    request_queue_size = 64  # A page asks for many files at once. A short queue loses some of them, and the page then hangs.

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):  # Somebody has left a page that was still loading.
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    timeout = 30  # Seconds until a silent connection gets closed.
    turn = Lock()  # Files go out at once. Whatever computes, measures or stores takes turns.

    def origin(self):
        host, port = self.server.server_address
        return f"http://{host}:{port}"

    def redirect(self, address):
        self.send_response(302)
        self.send_header("Location", address)
        self.end_headers()

    def do_GET(self):
        with nullcontext() if urlsplit(self.path).path in ASSETS else self.turn:
            self.answer()

    def answer(self):
        url = urlsplit(self.path)
        if url.path in PUBLIC:
            self.redirect("https://arslanmit.github.io/data-engineering-studio" + url.path + (url.query and "?" + url.query))
        elif url.path in SHORT:
            self.redirect(url.path.removesuffix(".html"))
        elif url.path == "/missions.html":
            self.redirect(MISSIONS.get(parse_qs(url.query).get("mission", [""])[0], "/"))
        elif url.path == "/interview.js" and not getattr(self.server, "interview", None):
            self.respond("text/javascript", b"")
        elif url.path == "/guest" and not getattr(self.server, "interview", None):
            self.send_error(404)
        elif url.path in {"/presenter", "/presenter.js"} and not getattr(self.server, "presenter", False):
            self.send_error(404)
        elif url.path == "/api/bronze/ranges":
            root = getattr(self.server, "bronze_root", None)
            if root is None:
                self.send_error(404)
            else:
                self.respond("application/json", json.dumps(available_ranges(root)).encode())
        elif url.path in {"/api/bronze", "/api/bronze.csv"}:
            self.bronze(url.query, csv_export=url.path.endswith(".csv"))
        elif url.path == "/analytics.json":
            self.respond("application/json", payload())
        elif url.path == "/pictures.json":
            self.respond("application/json", pictures())
        elif url.path in NUMBERS:
            self.respond("text/javascript; charset=utf-8", numbers()[url.path])
        elif url.path in ASSETS:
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

    def bronze(self, query, *, csv_export=False):
        root = getattr(self.server, "bronze_root", None)
        if root is None:
            self.send_error(404)
            return
        params = parse_qs(query, keep_blank_values=True)
        if len(query) > 100 or params.keys() != {"start", "end"} or any(len(v) != 1 for v in params.values()):
            self.send_error(400)
            return
        try:
            result = bronze_report(root, params["start"][0], params["end"][0])
        except PartitionError as error:
            self.respond("application/json", json.dumps({"hour": error.hour, "reason": error.reason}).encode(), status=409)
            return
        except (ValueError, TypeError, OSError, duckdb.Error):
            # Do not place previous or partial totals in a blocked response.
            self.send_error(409, "Bronze range could not be verified")
            return
        if csv_export:
            buffer = io.StringIO(newline="")
            writer = csv.DictWriter(buffer, fieldnames=list(result))
            writer.writeheader()
            writer.writerow(result)
            self.respond("text/csv; charset=utf-8", buffer.getvalue().encode())
            return
        self.respond("application/json", json.dumps(result).encode())

    def do_POST(self):
        with self.turn:
            self.act()

    def act(self):
        operations = {
            **{"/api/interview/" + action: ({"scenario"} if action == "propose" else set())
               for action in ("invite", "review", "approve", "reject", "propose", "status")},
            "/api/remote-exercises/start": {"exercise"},
            "/api/remote-exercises/status": set(),
            "/api/remote-exercises/cancel": set(),
            "/api/sql-lab": {"query"},
            "/api/python-lab": {"query"},
            "/api/python-script-lab": {"source"},
            "/api/python-interview": {"source"},
            "/api/operations": set(),
            "/api/reliability": {"scenario"},
            "/api/consent/grant": {"retention"},
            "/api/consent/event": {"token", "event"},
            "/api/consent/revoke": {"token"},
        }
        database = getattr(self.server, "visitor_db", None)
        fields = operations.get(self.path)
        sql_lab = self.path in {"/api/sql-lab", "/api/python-lab"}
        enabled = getattr(self.server, "sql_lab", False) if sql_lab else database is not None
        reliability_lab = self.path == "/api/reliability"
        operations_lab = self.path == "/api/operations"
        if reliability_lab or operations_lab:
            enabled = True
        script_lab = self.path == "/api/python-script-lab"
        if script_lab:
            enabled = getattr(self.server, "python_scripts", False)
        private_grade = self.path == "/api/python-interview"
        if private_grade:
            enabled = getattr(self.server, "private_python_cases", None) is not None
        remote_exercise = self.path.startswith("/api/remote-exercises/")
        if remote_exercise:
            enabled = getattr(self.server, "remote_exercises", None) is not None
        is_interview = self.path.startswith("/api/interview/")
        if is_interview:
            enabled = getattr(self.server, "interview", None) is not None
        if not enabled or fields is None:
            self.send_error(404)
            return
        origin = self.origin()
        if self.headers.get("Origin") != origin or self.headers.get("Host") != origin.removeprefix("http://"):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= (50_000 if sql_lab or script_lab else 2048):
                raise ValueError
            self.connection.settimeout(5)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            challenge = False
            if sql_lab and "challenge" in data:
                challenge = data.pop("challenge")
                if type(challenge) is not bool:
                    raise ValueError
            python_lab = self.path == "/api/python-lab"
            exercise = "predicate" if python_lab else "sales"
            if sql_lab and "exercise" in data:
                exercise = data.pop("exercise")
                choices = ("predicate", "function") if python_lab else ("sales", "replays")
                if exercise not in choices:
                    raise ValueError
            if data.keys() != fields:
                raise ValueError
            if "token" in fields and (not isinstance(data["token"], str) or len(data["token"]) != 32):
                raise ValueError
            if is_interview:
                authorization = self.headers.get("Authorization", "")
                if not authorization.startswith("Bearer "):
                    raise PermissionError
                result = self.server.interview.handle(
                    self.path.rsplit("/", 1)[-1], authorization[7:], data.get("scenario")
                )
                if self.path.endswith("/invite"):
                    result["guest_origin"] = getattr(self.server, "guest_origin", self.origin())
            elif private_grade or remote_exercise:
                expected_key = ("Bearer " + self.server.interview.presenter_key).encode()
                supplied_key = self.headers.get("Authorization", "").encode()
                if not secrets.compare_digest(supplied_key, expected_key):
                    raise PermissionError
                if remote_exercise:
                    try:
                        result = self.server.remote_exercises.handle(self.path.rsplit("/", 1)[-1], data.get("exercise"))
                    except (OSError, subprocess.SubprocessError, KeyError, TypeError):
                        result = {"error": "GitHub could not confirm the request. Check Actions before retrying."}
                else:
                    graded = evaluate_python(data["source"], "function", private_cases=self.server.private_python_cases)
                    result = {"passed": graded["passed"]}
            elif script_lab:
                result = run_script(data["source"])
            elif operations_lab:
                try:
                    result = run_operations()
                except (sqlite3.Error, OSError, RuntimeError, ValueError):
                    self.send_error(500, "Operations measurement unavailable")
                    return
            elif reliability_lab:
                if data["scenario"] not in SCENARIOS:
                    raise ValueError
                try:
                    result = run_reliability(data["scenario"])
                except (OSError, RuntimeError, duckdb.Error):
                    self.send_error(500, "Reliability run could not complete")
                    return
            elif sql_lab:
                if python_lab:
                    result = evaluate_python(data["query"], exercise)
                else:
                    result = evaluate(data["query"], exercise)
                if challenge:
                    result.pop("expected", None)
            else:
                now = int(time.time())
                with closing(open_intake(database)) as db:
                    if self.path.endswith("/grant"):
                        result = {"token": grant(db, now=now, retention=data["retention"]), "starts": now}
                    elif self.path.endswith("/event"):
                        result = {"status": ingest(db, data["token"], data["event"], now=now)}
                    else:
                        revoke(db, data["token"])
                        result = {"status": "revoked"}
        except PermissionError:
            self.send_error(403)
            return
        except (ValueError, TimeoutError, RecursionError):
            self.send_error(400)
            return
        self.respond("application/json", json.dumps(result).encode())

    def respond(self, content_type, body, *, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def warm_up():
    """Compute the pictures before the first page asks for them."""
    with Handler.turn:
        numbers()


class GuestHandler(Handler):
    """Expose only the guest page, its assets, and the two guest actions."""

    def do_GET(self):
        if self.headers.get("Host") != self.origin().removeprefix("http://"):
            self.send_error(403)
        elif self.path in {"/guest", "/studio.css", "/interview.js"}:
            super().do_GET()
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path not in {"/api/interview/propose", "/api/interview/status"}:
            self.send_error(404)
            return
        super().do_POST()


def private_ipv4(value):
    address = ipaddress.IPv4Address(value)
    ranges = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    if not any(address in ipaddress.IPv4Network(network) for network in ranges):
        raise argparse.ArgumentTypeError("Use the computer's private LAN IPv4 address")
    return str(address)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=18765, type=int)
    parser.add_argument("--visitor-db", type=Path, help="Enable the local consent lab with a dedicated database")
    parser.add_argument("--sql-lab", action="store_true", help="Enable the loopback SQL exercise")
    parser.add_argument("--remote-exercises", action="store_true", help="Enable presenter-only GitHub exercise dispatch")
    parser.add_argument("--python-private-tests", type=Path, help="Load private Python tests for the loopback presenter")
    parser.add_argument("--python-scripts", action="store_true", help="Enable the loopback Docker Python runner")
    parser.add_argument("--presenter", action="store_true", help="Enable local Presenter View and exercises")
    parser.add_argument("--interview-key-file", type=Path, help="Enable interview and write a new presenter key file")
    parser.add_argument("--guest-lan-host", type=private_ipv4, help="Enable the guest-only listener on this LAN IP")
    parser.add_argument("--guest-lan-port", type=int, help="Guest port; defaults to the presenter port on the LAN IP")
    parser.add_argument("--bronze-root", type=Path, help="Verified local Bronze directory for the KPI dashboard")
    args = parser.parse_args()
    if args.bronze_root and not args.bronze_root.is_dir():
        parser.error("The Bronze root must be an existing directory")
    if args.guest_lan_host and not args.interview_key_file:
        parser.error("Guest LAN access requires an interview key file")
    if args.guest_lan_port is not None and not (args.guest_lan_host and 0 <= args.guest_lan_port <= 65535):
        parser.error("A guest port from 0 to 65535 requires a guest LAN host")
    if args.remote_exercises and not args.interview_key_file:
        parser.error("Remote exercises require --interview-key-file")
    private_python_cases = None
    if args.python_private_tests:
        if not args.interview_key_file:
            parser.error("Private Python grading requires --interview-key-file")
        try:
            private_python_cases = load_private_cases(args.python_private_tests)
        except (OSError, ValueError, RecursionError):
            parser.error("Private Python test file could not be loaded. Check its format and size.")
    interview = None
    if args.interview_key_file:
        key = secrets.token_urlsafe(32)
        try:
            fd = os.open(args.interview_key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            parser.error("Choose a new interview key file")
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            output.write(key + "\n")
        interview = Interview(key)
    if args.visitor_db:
        args.visitor_db.parent.mkdir(parents=True, exist_ok=True)
        with closing(open_intake(args.visitor_db)):
            pass
    with ExitStack() as resources:
        server = resources.enter_context(Studio(("127.0.0.1", args.port), Handler))
        server.visitor_db = args.visitor_db
        server.bronze_root = args.bronze_root
        server.sql_lab = args.sql_lab or args.presenter or interview is not None
        server.remote_exercises = RemoteExercises() if args.remote_exercises else None
        server.python_scripts = args.python_scripts
        server.private_python_cases = private_python_cases
        server.presenter = args.presenter or interview is not None
        server.interview = interview
        if args.guest_lan_host:
            port = server.server_port if args.guest_lan_port is None else args.guest_lan_port
            guest = resources.enter_context(Studio((args.guest_lan_host, port), GuestHandler))
            guest.interview = interview
            server.guest_origin = f"http://{args.guest_lan_host}:{guest.server_port}"
            thread = Thread(target=guest.serve_forever, daemon=True)
            thread.start()
            resources.callback(thread.join, 5)
            resources.callback(guest.shutdown)
            print(f"Guest-only listener: {server.guest_origin}/guest", flush=True)
        Thread(target=warm_up, daemon=True).start()
        print(f"Data Odyssey available at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
