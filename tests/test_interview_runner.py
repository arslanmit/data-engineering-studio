import os
import subprocess
import unittest
from unittest.mock import patch

from interview_runner.python import grade


SOLUTION = """def compact(deliveries):
    seen = set()
    result = []
    for event_id, points in deliveries:
        if event_id not in seen:
            seen.add(event_id)
            result.append((event_id, points))
    return result
"""


class PythonInterviewTest(unittest.TestCase):
    def test_blocks_invalid_submission_before_docker(self):
        for code in ("", None, "x" * 10000):
            with self.subTest(code_type=type(code)), self.assertRaises(ValueError):
                grade(code)

    def test_runner_unavailable_has_no_grade(self):
        with patch("interview_runner.python.require_local_docker"), patch(
            "interview_runner.python.run_script", return_value={"error": "Missing image"}
        ):
            self.assertEqual(grade(SOLUTION), {"passed": None, "output": "Missing image"})

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_DOCKER") == "1", "Enable local Docker explicitly")
    def test_private_cases_in_real_containers(self):
        def containers():
            return set(subprocess.check_output([
                "docker", "ps", "-aq", "--filter", "label=studio.python-playground=true"
            ]).splitlines())

        before = containers()
        correct = grade(SOLUTION)
        self.assertIs(correct["passed"], True, correct)
        wrong = "def compact(deliveries): return sorted(set(deliveries))"
        failed = grade(wrong)
        self.assertIs(failed["passed"], False, failed)
        self.assertNotIn("Traceback", failed["output"])
        self.assertEqual(containers(), before)
