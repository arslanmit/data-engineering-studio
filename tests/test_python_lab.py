import unittest

from pipeline.python_lab import evaluate


class PythonLabTest(unittest.TestCase):
    def test_inclusive_range_and_type(self):
        self.assertTrue(evaluate("is_integer and 1 <= level <= 999")["passed"])

    def test_predicate_must_match_additional_boundaries(self):
        self.assertFalse(evaluate("is_integer and 2 <= level <= 999")["passed"])
        self.assertFalse(evaluate("True")["passed"])
        self.assertFalse(evaluate("1 <= level <= 999")["passed"])
        self.assertIn("error", evaluate("level"))

    def test_code_outside_expression_contract_is_rejected(self):
        for expression in ("print(level)", "level.real", "[level]", "level + 1", "other",
                           "\"1\"", "level = 7", "True " * 110):
            with self.subTest(expression=expression):
                self.assertIn("error", evaluate(expression))
