"""Browser consent and loopback intake checks."""

import json
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright

from web.server import Handler


class Server(HTTPServer):
    request_queue_size = 64  # A page opens many connections at once. A short queue loses some, and the page then hangs.


class ConsentSmoke(unittest.TestCase):
    def test_consent_replay_and_withdrawal(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        database = Path(tmp) / "visitor.sqlite3"
        server = self.enterContext(Server(("127.0.0.1", 0), Handler))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"

        def posted(origin):
            return Request(base + "/api/consent/grant", data=json.dumps({"retention": "7d"}).encode(),
                           headers={"Content-Type": "application/json", "Origin": origin})

        with self.assertRaises(HTTPError) as disabled:
            urlopen(posted(base))
        self.assertEqual(disabled.exception.code, 404)
        server.visitor_db = database
        with self.assertRaises(HTTPError) as cross_origin:
            urlopen(posted("http://example.test"))
        self.assertEqual(cross_origin.exception.code, 403)
        self.assertFalse(database.exists())

        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (320, 1366):
                with browser.new_context(viewport={"width": width, "height": 850}) as context:
                    page = context.new_page()
                    page.goto(base + "/consent")
                    send = page.get_by_role("button", name="Send sample event")
                    expect(send).to_be_disabled()
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                    page.locator("#retention").select_option("7d")
                    page.get_by_role("button", name="Opt in").press("Enter")
                    expect(send).to_be_enabled()
                    send.click()
                    expect(page.get_by_role("status")).to_contain_text("Accepted")
                    send.click()
                    expect(page.get_by_role("status")).to_contain_text("Duplicate")
                    with sqlite3.connect(database) as db:
                        self.assertEqual(db.execute("SELECT retention FROM consent").fetchall(), [("7d",)])
                        self.assertEqual(db.execute("SELECT source FROM visitor_events").fetchall(), [("visitor",)])
                    page.get_by_role("button", name="Withdraw consent").click()
                    expect(page.get_by_role("status")).to_contain_text("records were deleted")
                    expect(send).to_be_disabled()
                    with sqlite3.connect(database) as db:
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM visitor_events").fetchone(), (0,))
            with browser.new_context() as context:
                page = context.new_page()
                page.goto(base + "/consent")
                status = page.get_by_role("status")
                send = page.get_by_role("button", name="Send sample event")
                revoke = page.get_by_role("button", name="Withdraw consent")
                page.get_by_role("button", name="Opt in").click()
                expect(send).to_be_enabled()
                context.set_offline(True)
                send.click()
                expect(status).to_contain_text("Sample queued")
                with sqlite3.connect(database) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM visitor_events").fetchone(), (0,))

                committed = []

                def lose_ack(route):
                    response = route.fetch()
                    self.assertEqual(response.status, 200)
                    committed.append(True)
                    route.abort()

                page.route("**/api/consent/event", lose_ack, times=1)
                with page.expect_event("requestfailed", predicate=lambda request: request.url.endswith("/api/consent/event")):
                    context.set_offline(False)
                expect(status).to_contain_text("Sample queued")
                self.assertEqual(committed, [True])
                with sqlite3.connect(database) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM visitor_events").fetchone(), (1,))
                context.set_offline(True)
                context.set_offline(False)
                expect(status).to_contain_text("Duplicate")
                context.set_offline(True)
                send.click()
                expect(status).to_contain_text("Sample queued")
                revoke.click()
                expect(status).to_contain_text("Withdrawal is pending")
                expect(send).to_be_disabled()
                context.set_offline(False)
                expect(status).to_contain_text("records were deleted")
                with sqlite3.connect(database) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM visitor_events").fetchone(), (0,))
                page.get_by_role("button", name="Opt in").click()
                expect(send).to_be_enabled()
                context.set_offline(True)
                send.click()
                expect(status).to_contain_text("Sample queued")
                page.clock.set_fixed_time(datetime.now(timezone.utc) + timedelta(days=1, seconds=5))
                context.set_offline(False)
                expect(status).to_contain_text("queued sample expired")
                with sqlite3.connect(database) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM visitor_events").fetchone(), (0,))
            browser.close()
