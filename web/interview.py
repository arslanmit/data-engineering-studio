"""Single-session local invitation and approval state."""

import secrets
import time
from threading import Lock

ROUTES = {
    "purchase": "/", "traffic": "/traffic", "packets": "/packets",
    "recovery": "/recovery", "revenue": "/revenue", "incident": "/incident",
    "sql": "/sql-lab?challenge=1", "python": "/python-lab?challenge=1",
}
PRESENTER_ACTIONS = {"invite", "review", "approve", "reject"}
GUEST_ACTIONS = {"propose", "status"}


class Interview:
    def __init__(self, presenter_key, *, clock=time.monotonic):
        self.presenter_key = presenter_key
        self.clock = clock
        self.invite = None
        self.expires = 0
        self.proposal = None
        self.status = "no_invite"
        self.lock = Lock()

    def handle(self, action, key, scenario=None):
        with self.lock:
            return self._handle(action, key, scenario)

    def _handle(self, action, key, scenario):
        if action in PRESENTER_ACTIONS:
            if not secrets.compare_digest(key.encode(), self.presenter_key.encode()):
                raise PermissionError
            if action == "invite":
                self.invite = secrets.token_urlsafe(24)
                self.expires = self.clock() + 900
                self.proposal = None
                self.status = "waiting"
                return {"invite": self.invite, "expires_in": 900}
        elif action in GUEST_ACTIONS:
            if self.invite is None or not secrets.compare_digest(key.encode(), self.invite.encode()):
                raise PermissionError
        else:
            raise ValueError("Unknown action")

        if self.invite is not None and self.clock() >= self.expires:
            self.status = "expired"
            self.proposal = None
        if action == "propose":
            if not isinstance(scenario, str) or scenario not in ROUTES:
                raise ValueError("Unknown scenario")
            if self.status == "waiting":
                self.proposal = scenario
                self.status = "pending"
        if action in {"approve", "reject"} and self.status == "pending":
            self.status = "approved" if action == "approve" else "rejected"

        result = {"status": self.status, "scenario": self.proposal}
        if action in PRESENTER_ACTIONS and self.status == "approved":
            result["open"] = ROUTES[self.proposal]
        return result
