"""A synthetic rewards service that serves its feed in pages and misbehaves on request.

GET /v1/deliveries?cursor=<cursor>&limit=<count>

    200 {"deliveries": [...], "next_cursor": "after-2", "has_more": true}
    429 with Retry-After in seconds

A cursor marks a place in the feed. A client sends it back unchanged. Without one, the feed starts at the beginning.
New deliveries appear only at the end.
"""

import hashlib
import itertools
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

MAX_LIMIT = 100
CURSOR = re.compile(r"after-(\d{1,9})")
PAGES_BACK = {"repeated_page": 1, "older_page": 3}


class Faults:
    """Refuse the first request, and answer the first one that continues with the page before it."""

    def __init__(self, rate_limit=False, repeated_page=False, outage=False):
        self.rate_limit, self.repeated_page, self.outage = rate_limit, repeated_page, outage

    def choose(self, start):
        if self.outage and start:
            return "unavailable"
        if self.rate_limit:
            self.rate_limit = False
            return "rate_limit"
        if self.repeated_page and start:
            self.repeated_page = False
            return "repeated_page"
        return None


class ManyFaults:
    """Behind the first page, follow two good answers with a fault, each time another one. Then start again.

    The last fault lasts for six answers, which makes a whole sync give up.
    """

    def __init__(self):
        kinds = ("unavailable", "cut_off", "repeated_page", "rate_limit", "older_page", *["unavailable"] * 6)
        turns = [[None, None, kind] for kind in kinds[:6]] + [[kind] for kind in kinds[6:]]
        self.script = itertools.cycle(fault for turn in turns for fault in turn)

    def choose(self, start):
        return next(self.script) if start else None


class Service(HTTPServer):
    def __init__(self, feed, faults, report, *, retry_after=1, late=0):
        super().__init__(("127.0.0.1", 0), Handler)
        self.feed, self.faults, self.report, self.retry_after = feed, faults, report, retry_after
        self.published = len(feed) - late  # The rest appears once a client has read everything before it.
        self.requests, self.closed_until, self.owner = 0, 0, os.getpid()

    def service_actions(self):
        """End with the process that created the service, even if that process was killed."""
        if self.owner not in (os.getpid(), os.getppid()):
            os._exit(0)

    def handle_error(self, request, client_address):
        """Ignore a client that dies in the middle of an answer. This exercise kills many of them."""
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)

    def answer(self, cursor, limit):
        """Return (status, extra headers, body, whether to cut the body off) and log this answer.

        The digest is that of the whole page, also if only its first half is sent.
        """
        self.requests += 1
        entry = {"request": self.requests, "cursor": cursor}
        found = CURSOR.fullmatch(cursor)
        start = int(found[1]) if found else 0
        if start == self.published:
            self.published = len(self.feed)
        if cursor and not found or start > self.published or not 1 <= limit <= MAX_LIMIT:
            self.report("answer", **entry, status=400)
            return 400, {}, b'{"error":"Unknown cursor or limit."}', False
        now = time.monotonic()
        fault = "too_early" if now < self.closed_until else self.faults.choose(start)
        if fault:
            entry["fault"] = fault
        if fault in ("rate_limit", "too_early"):
            if fault == "rate_limit":
                self.closed_until = now + self.retry_after
            self.report("answer", **entry, status=429, retry_after=self.retry_after)
            return 429, {"Retry-After": str(self.retry_after)}, b'{"error":"Too many requests."}', False
        if fault == "unavailable":
            self.report("answer", **entry, status=503)
            return 503, {}, b'{"error":"Try again later."}', False
        start = max(0, start - limit * PAGES_BACK.get(fault, 0))
        page = self.feed[start:min(start + limit, self.published)]
        end = start + len(page)
        content = {"deliveries": page, "next_cursor": f"after-{end}", "has_more": end < self.published}
        body = json.dumps(content, separators=(",", ":")).encode() + b"\n"
        self.report("answer", **entry, status=200, sha256=hashlib.sha256(body).hexdigest(),
                    **{**content, "deliveries": [row["event_id"] for row in page]})
        return 200, {}, body, fault == "cut_off"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    wbufsize = 65_536  # Send headers and body together. Two small packets would wait for each other.

    def do_GET(self):
        address = urlsplit(self.path)
        query = parse_qs(address.query)
        if address.path != "/v1/deliveries":
            status, headers, body, cut_off = 404, {}, b'{"error":"Not found."}', False
        else:
            limit = query.get("limit", ["0"])[0]
            status, headers, body, cut_off = self.server.answer(
                query.get("cursor", [""])[0], int(limit) if limit.isdecimal() else 0)
        self.send_response(status)
        for name, value in {"Content-Type": "application/json", "Content-Length": str(len(body)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body[:len(body) // 2] if cut_off else body)
        self.close_connection = cut_off or self.close_connection

    def log_message(self, *arguments):
        """Keep the program log for errors. The timeline already lists every request."""
