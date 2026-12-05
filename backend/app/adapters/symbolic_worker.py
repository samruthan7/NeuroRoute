"""Terminated by the caller when the wall-clock budget expires."""

import ast
import json
import operator
import sys
from typing import Any

import sympy as sp

X = sp.Symbol("x", real=True)
OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}


def parse(text: str) -> Any:
    tree = ast.parse(text.strip(), mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 48:
        raise OverflowError

    def visit(node: ast.AST, depth: int) -> Any:
        if depth > 10:
            raise OverflowError
        if (
            isinstance(node, ast.Constant)
            and type(node.value) is int
            and abs(node.value) <= 10**6
        ):
            return sp.Integer(node.value)
        if isinstance(node, ast.Name) and node.id == "x":
            return X
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            operand = visit(node.operand, depth + 1)
            return -operand if isinstance(node.op, ast.USub) else operand
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            left, right = visit(node.left, depth + 1), visit(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and (
                right.is_Integer is not True or abs(right) > 8
            ):
                raise OverflowError
            result = OPS[type(node.op)](left, right)
            if result.has(sp.zoo, sp.nan, sp.oo, -sp.oo):
                raise ValueError
            if len(str(result)) > 512:
                raise OverflowError
            return result
        raise ValueError

    return visit(tree.body, 0)


def compute(operation: str, expression: str) -> str | list[str]:
    if operation == "solve":
        sides = expression.split("=")
        if len(sides) != 2:
            raise ValueError
        value = parse(sides[0]) - parse(sides[1])
    else:
        value = parse(expression)
    if operation == "arithmetic":
        if value.free_symbols:
            raise ValueError
    elif operation == "simplify":
        value = sp.cancel(value)
    elif operation == "differentiate":
        value = sp.diff(value, X)
    elif operation in {"solve", "integrate"}:
        polynomial = sp.Poly(value, X)
        if polynomial.degree() > 4:
            raise OverflowError
        if operation == "solve":
            if polynomial.is_zero:
                raise ValueError
            return [str(answer) for answer in sp.solve(polynomial.as_expr(), X)]
        value = polynomial.integrate().as_expr()
    else:
        raise ValueError
    result = str(value)
    if len(result) > 1024:
        raise OverflowError
    return result


def main() -> None:
    data = json.loads(sys.stdin.read(1024))
    try:
        response = {"result": compute(data["operation"], data["expression"])}
    except (OverflowError, RecursionError):
        response = {"error": "resource_limit"}
    except (ValueError, SyntaxError, TypeError, sp.PolynomialError):
        response = {"error": "invalid_expression"}
    print(json.dumps(response))


if __name__ == "__main__":
    main()
