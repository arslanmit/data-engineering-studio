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

    def test_function_checks_all_paths_and_boundaries(self):
        starter = "def validate(level, is_integer):\n    return is_integer"
        self.assertFalse(evaluate(starter, "function")["passed"])
        solution = """def validate(level, is_integer):
    if not is_integer:
        return False
    return 1 <= level <= 999"""
        self.assertTrue(evaluate(solution, "function")["passed"])
        self.assertIn("error", evaluate(
            "def validate(level, is_integer):\n    if is_integer:\n        return True", "function"
        ))

    def test_function_requires_fixed_signature_and_bounded_ast(self):
        for source in (
            "def validate(level=1, is_integer=True):\n    return True",
            "def validate(level: int, is_integer):\n    return True",
            "def validate[T](level, is_integer):\n    return True",
            "def validate(level, is_integer):\n    while True:\n        return True",
            "def validate(level, is_integer):\n    return validate(level, is_integer)",
            "import math\ndef validate(level, is_integer):\n    return True",
        ):
            with self.subTest(source=source):
                self.assertIn("error", evaluate(source, "function"))
