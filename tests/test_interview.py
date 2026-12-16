import unittest
from web.interview import Interview


class InterviewTest(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.room = Interview("owner", clock=lambda: self.now)
        self.guest = self.room.handle("invite", "owner")["invite"]

    def test_roles_and_one_proposal(self):
        for action in ("invite", "review", "approve", "reject"):
            with self.assertRaises(PermissionError):
                self.room.handle(action, self.guest)
        with self.assertRaises(PermissionError):
            self.room.handle("propose", "owner", "python")
        self.assertEqual(self.room.handle("propose", self.guest, "sql")["status"], "pending")
        self.assertEqual(self.room.handle("propose", self.guest, "python")["scenario"], "sql")
        response = self.room.handle("approve", "owner")
        self.assertEqual(response["open"], "/sql-lab?challenge=1")
        self.assertNotIn("open", self.room.handle("status", self.guest))

    def test_expiry_and_replacement(self):
        self.room.handle("propose", self.guest, "purchase")
        self.now += 900
        self.assertEqual(self.room.handle("approve", "owner")["status"], "expired")
        self.room.handle("invite", "owner")
        with self.assertRaises(PermissionError):
            self.room.handle("status", self.guest)

    def test_rejection_cannot_be_changed_to_approval(self):
        self.room.handle("propose", self.guest, "traffic")
        self.room.handle("reject", "owner")
        self.assertEqual(self.room.handle("approve", "owner")["status"], "rejected")
