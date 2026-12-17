import unittest
from unittest.mock import Mock

from web.remote_exercises import RemoteExercises


class RemoteExercisesTest(unittest.TestCase):
    def test_fixed_dispatch_and_cancellation_target(self):
        api = Mock(side_effect=[
            {"workflow_run_id": 23},
            {"status": "in_progress"},
            {"status": "in_progress"},
            None,
            {"status": "completed", "conclusion": "cancelled"},
            {"jobs": [{"steps": [
                {"name": "Remove and verify disposable workspace", "conclusion": "success"},
            ]}]},
        ])
        runner = RemoteExercises(api)
        self.assertEqual(runner.status(), {"status": "idle"})
        with self.assertRaises(ValueError):
            runner.handle("start", "shell")
        runner.handle("start", "scala")
        api.assert_called_once_with("workflows/remote-exercises.yml/dispatches", body={
            "ref": "main", "inputs": {"exercise": "scala", "verification": "normal"},
        })
        self.assertIn("error", runner.handle("start", "terraform"))
        self.assertEqual(runner.handle("cancel"), {"status": "cancellation_requested"})
        api.assert_called_with("runs/23/cancel", cancel=True)
        result = runner.status()
        self.assertEqual((result["status"], result["cleanup"]), ("cancelled", "verified"))

    def test_timeout_and_missing_cleanup_are_separate(self):
        api = Mock(side_effect=[
            {"workflow_run_id": 24},
            {"status": "completed", "conclusion": "failure"},
            {"jobs": [{"steps": [
                {"name": "Prepare disposable workspace", "conclusion": "success"},
                {"name": "Record exercise timeout", "conclusion": "success"},
                {"name": "Remove and verify disposable workspace", "conclusion": "failure"},
            ]}]},
        ])
        runner = RemoteExercises(api)
        runner.handle("start", "terraform")
        result = runner.status()
        self.assertEqual((result["status"], result["cleanup"]), ("timed_out", "unconfirmed"))
