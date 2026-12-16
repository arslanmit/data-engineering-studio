"""Evaluate a bounded Python predicate over synthetic packet examples."""

import ast

EXAMPLES = (4, 0, "6", True, 1000, 999)
BOUNDARIES = (1, -1, 998, False, None, 1.0)
NODES = (
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not,
    ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.Name, ast.Load, ast.Constant,
)


def evaluate(expression):
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 512:
        return {"passed": False, "error": "Enter a Python expression of up to 512 characters."}
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        nodes = list(ast.walk(tree))
        if len(nodes) > 50:
            raise ValueError
        for node in nodes:
            if not isinstance(node, NODES):
                raise ValueError
            if isinstance(node, ast.Name) and node.id not in {"level", "is_integer"}:
                raise ValueError
            if isinstance(node, ast.Constant) and type(node.value) not in (int, bool):
                raise ValueError
        predicate = compile(tree, "<packet exercise>", "eval")
        observed = []
        expected = []
        for raw in EXAMPLES + BOUNDARIES:
            is_integer = type(raw) is int
            # The exercise supplies a bounded integer and a separate type indicator.
            environment = {"level": int(raw) if isinstance(raw, (int, bool)) else 0, "is_integer": is_integer}
            result = eval(predicate, {"__builtins__": {}}, environment)
            if type(result) is not bool:
                return {"passed": False, "error": "The expression must return True or False."}
            observed.append(result)
            expected.append(is_integer and 1 <= environment["level"] <= 999)
    except (ValueError, SyntaxError, RecursionError):
        return {"passed": False, "error": "Use only level, is_integer, integer or Boolean literals, comparisons and Boolean operators."}
    return {
        "passed": observed == expected,
        "rows": list(zip(map(repr, EXAMPLES), observed)),
        "expected": list(zip(map(repr, EXAMPLES), expected)),
    }
