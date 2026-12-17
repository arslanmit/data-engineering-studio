"""Evaluate a bounded Python expression or function over synthetic packets."""

import ast
import json

EXAMPLES = (4, 0, "6", True, 1000, 999)
BOUNDARIES = (1, -1, 998, False, None, 1.0)
NODES = (
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not,
    ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.Name, ast.Load, ast.Constant,
)


def load_private_cases(path):
    with path.open("rb") as source:
        data = source.read(16385)
    if len(data) > 16384:
        raise ValueError("Private test file exceeds 16 KiB.")
    cases = json.loads(data)
    if not isinstance(cases, list) or not 1 <= len(cases) <= 128:
        raise ValueError("Expected 1 to 128 test cases.")
    for case in cases:
        if not isinstance(case, list) or len(case) != 2 or type(case[1]) is not bool:
            raise ValueError("Expected [value, Boolean] test pairs.")
        value = case[0]
        if type(value) not in (int, bool, str, type(None)) or (type(value) is int and abs(value) > 10**9):
            raise ValueError("Test values must be bounded integers, Boolean values, text or null.")
    return tuple((value, expected) for value, expected in cases)


def evaluate(expression, exercise="predicate", *, private_cases=()):
    function_mode = exercise == "function"
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 512:
        return {"passed": False, "error": "Enter Python code of up to 512 characters."}
    try:
        tree = ast.parse(expression.strip(), mode="exec" if function_mode else "eval")
        allowed = NODES
        if function_mode:
            if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
                raise ValueError
            function = tree.body[0]
            args = function.args
            if (function.name != "validate" or function.decorator_list or function.returns
                    or function.type_params or args.posonlyargs or args.kwonlyargs
                    or args.vararg or args.kwarg or args.defaults
                    or [arg.arg for arg in args.args] != ["level", "is_integer"]
                    or any(arg.annotation for arg in args.args)):
                raise ValueError
            allowed += (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.If, ast.Return)
        nodes = list(ast.walk(tree))
        if len(nodes) > 50:
            raise ValueError
        for node in nodes:
            if not isinstance(node, allowed):
                raise ValueError
            if isinstance(node, ast.Name) and node.id not in {"level", "is_integer"}:
                raise ValueError
            if isinstance(node, ast.Constant) and type(node.value) not in (int, bool):
                raise ValueError
        scope = {"__builtins__": {}}
        if function_mode:
            exec(compile(tree, "<packet exercise>", "exec"), scope)
            check = scope["validate"]
        else:
            predicate = compile(tree, "<packet exercise>", "eval")

            def check(**environment):
                return eval(predicate, scope, environment)
        observed = []
        expected = []
        standard = [(raw, type(raw) is int and 1 <= raw <= 999) for raw in EXAMPLES + BOUNDARIES]
        for raw, wanted in (*standard, *private_cases):
            is_integer = type(raw) is int
            # The exercise supplies a bounded integer and a separate type indicator.
            environment = {"level": int(raw) if isinstance(raw, (int, bool)) else 0, "is_integer": is_integer}
            result = check(**environment)
            if type(result) is not bool:
                return {"passed": False, "error": "Every case must return True or False."}
            observed.append(result)
            expected.append(wanted)
    except (ValueError, SyntaxError, RecursionError):
        if function_mode:
            return {"passed": False, "error": "Define validate(level, is_integer) using only if, return and Boolean comparisons."}
        return {"passed": False, "error": "Use only level, is_integer, integer or Boolean literals, comparisons and Boolean operators."}
    return {
        "passed": observed == expected,
        "rows": list(zip(map(repr, EXAMPLES), observed)),
        "expected": list(zip(map(repr, EXAMPLES), expected)),
    }
