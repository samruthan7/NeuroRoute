"""Typed pre-execution inputs and stable feature extraction for Phase 2B."""

import ast
import re
from typing import Annotated, Literal

from pydantic import Field

from backend.app.adapters.symbolic_worker import X, parse, sp
from backend.app.schemas import Contract, RunBudgetV1, SymbolicInput, Text

SCHEMA = "phase2b-features-v1"
ROUTE_MODELS = {"qwen-fast": "qwen2.5:1.5b", "qwen-strong": "qwen2.5:7b"}
SIZES = {"qwen-fast": 1.5, "qwen-strong": 7.0}
Route = Literal["qwen-fast", "qwen-strong"]
EMBEDDING = tuple(f"minilm_{i:03d}" for i in range(384))
LEXICAL = (
    "characters",
    "words",
    "estimated_tokens",
    "sentences",
    "digit_ratio",
    "operators",
    "equations",
    "structured_indicators",
    "instruction_terms",
    "evidence_chars",
    "requires_citation",
    "requires_exact_format",
)
ROUTE = ("parameter_billions", "context_limit", "output_limit")
STATE = ("deadline_ms", "queue_depth")
Scalar = str | int | float | None


class FeatureInput(Contract):
    text: Text
    route: Route
    context_limit: int = Field(default=2048, ge=1024, le=4096)
    budget: RunBudgetV1 = Field(default_factory=RunBudgetV1)
    resident_models: tuple[str, ...] | None = None
    queue_depth: int | None = Field(default=None, ge=0)
    embedding: (
        Annotated[
            tuple[Annotated[float, Field(allow_inf_nan=False)], ...],
            Field(min_length=384, max_length=384),
        ]
        | None
    ) = None


def residency(value: FeatureInput) -> str:
    models = value.resident_models
    if models is None:
        return "unknown"
    target = ROUTE_MODELS[value.route]
    if target in models:
        return "warm"
    return "switch" if models else "cold"


def extract(value: FeatureInput) -> dict[str, Scalar]:
    request = value.text
    evidence, boundary, _ = request.partition("\nQuestion:")
    words = re.findall(r"\b[\w]+\b", request)
    row: dict[str, Scalar] = dict(
        zip(
            LEXICAL,
            (
                len(request),
                len(words),
                (len(request.encode("utf-8")) + 3) // 4,
                len(re.findall(r"[^.!?\n]+(?:[.!?]+|\n|$)", request)),
                sum(c.isdigit() for c in request) / len(request),
                len(re.findall(r"[+*/^×÷−]|(?<=\d)\s*-\s*(?=\d)", request)),
                request.count("="),
                len(
                    re.findall(
                        r"[{}\[\]|,]|\b(?:row|column|table|json)\b",
                        request,
                        re.IGNORECASE,
                    )
                ),
                len(
                    re.findall(
                        r"\b(?:then|only|must|exactly|return|include|without|format)\b",
                        request,
                        re.IGNORECASE,
                    )
                ),
                len(evidence) if boundary else 0,
                int(
                    bool(
                        re.search(r"\bcit(?:e|ation)\b|\[d\d\]", request, re.IGNORECASE)
                    )
                ),
                int(
                    bool(
                        re.search(
                            r"\b(?:exact(?:ly)?|only|format|json|one word)\b",
                            request,
                            re.IGNORECASE,
                        )
                    )
                ),
            ),
            strict=True,
        )
    )
    row.update(
        route=value.route,
        parameter_billions=SIZES[value.route],
        context_limit=value.context_limit,
        output_limit=value.budget.max_output_tokens,
        residency=residency(value),
        deadline_ms=value.budget.deadline_seconds * 1000,
        queue_depth=value.queue_depth,
    )
    if value.embedding is not None:
        row.update(zip(EMBEDDING, value.embedding, strict=True))
    return row


def polynomial_degree(text: str) -> int:
    """Conservative structural degree bound before attempting polynomial conversion."""
    tree = ast.parse(text.strip(), mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 48:
        raise OverflowError

    def degree(node: ast.AST) -> int:
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return 0
        if isinstance(node, ast.Name) and node.id == "x":
            return 1
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return degree(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = degree(node.left), degree(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                return max(left, right)
            if isinstance(node.op, ast.Mult):
                return left + right
            if isinstance(node.op, ast.Div) and right == 0:
                return left
            if isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant):
                exponent = node.right.value
                if type(exponent) is int and 0 <= exponent <= 8:
                    return left * exponent
        raise ValueError("Unsupported polynomial structure")

    return degree(tree.body)


def symbolic_eligible(value: SymbolicInput | None) -> bool:
    """Check the registered input grammar with the worker's bounded parser."""
    if value is None:
        return False
    try:
        if value.operation == "solve":
            left, right = value.expression.split("=")
            if max(polynomial_degree(left), polynomial_degree(right)) > 4:
                return False
            poly = sp.Poly(parse(left) - parse(right), X)
            return not poly.is_zero and poly.degree() <= 4
        if value.operation == "integrate" and polynomial_degree(value.expression) > 4:
            return False
        expression = parse(value.expression)
        if value.operation == "integrate":
            return sp.Poly(expression, X).degree() <= 4
        if value.operation == "arithmetic":
            return not expression.free_symbols
    except (
        SyntaxError,
        ValueError,
        OverflowError,
        TypeError,
        RecursionError,
        sp.PolynomialError,
    ):
        return False
    return True


def cost_proxy(value: FeatureInput) -> dict[str, float | str | None]:
    """Parameter-token units at configured output cap, normalized to the small route."""
    row = extract(value)
    tokens = row["estimated_tokens"]
    assert isinstance(tokens, int)
    return {
        "version": "parameter-token-budget-v1",
        "normalized_upper_budget_proxy": SIZES[value.route]
        * (tokens + value.budget.max_output_tokens)
        / (1.5 * (512 + 256)),
        "direct_api_charge": 0.0,
        "energy_joules": None,
        "attributed_gpu_memory_bytes": None,
    }
