"""Typed Phase 2C decision engine, independent of production execution."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

from pydantic import Field

from backend.app.schemas import Contract, RunBudgetV1, SymbolicInput, Text
from ml.train.phase2b_features import (
    ROUTE_MODELS,
    SIZES,
    FeatureInput,
    extract,
    symbolic_eligible,
)

RouteId = Literal["symbolic", "qwen-fast", "qwen-strong"]
ROUTES: tuple[RouteId, ...] = ("symbolic", "qwen-fast", "qwen-strong")
VERSION = "phase2c-policy-v1"


class Weights(Contract):
    alpha: float = Field(ge=0, allow_inf_nan=False)
    beta: float = Field(ge=0, allow_inf_nan=False)
    gamma: float = Field(ge=0, allow_inf_nan=False)


PROFILES = {
    "accuracy-first": Weights(alpha=1, beta=0, gamma=0),
    "balanced": Weights(alpha=1, beta=0.12, gamma=0.06),
    "latency-first": Weights(alpha=1, beta=0.45, gamma=0.03),
    "resource-efficient": Weights(alpha=1, beta=0.08, gamma=0.30),
}


class Request(Contract):
    text: Text
    symbolic: SymbolicInput | None = None
    resident_models: tuple[str, ...] | None = None
    available: frozenset[RouteId]
    allowed: frozenset[RouteId] = frozenset(ROUTES)
    capable: frozenset[RouteId] = frozenset(ROUTES)
    max_latency_ms: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    max_output_tokens: int = Field(default=256, ge=1, le=256)
    max_compute: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    min_correctness: float | None = Field(default=None, ge=0, le=1)
    queue_wait_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)


def features(request: Request, route: RouteId) -> dict:
    if route == "symbolic":
        raise ValueError("Symbolic eligibility uses the bounded grammar")
    row = extract(
        FeatureInput(
            text=request.text,
            route=route,
            resident_models=request.resident_models,
            budget=RunBudgetV1(max_output_tokens=request.max_output_tokens),
        )
    )
    if row["residency"] == "switch":
        others = [name for other, name in ROUTE_MODELS.items() if other != route]
        row["condition"] = (
            "peer-switch"
            if any(name in (request.resident_models or ()) for name in others)
            else "other-switch"
        )
    else:
        row["condition"] = row["residency"]
    return row


def compute_proxy(row: dict) -> float:
    return SIZES[row["route"]] * (row["estimated_tokens"] + row["output_limit"])


@dataclass(frozen=True)
class Estimate:
    raw: float | None = None
    calibrated: float | None = None
    correctness: float | None = None
    method: str = "unavailable"
    latency: float | None = None
    latency_estimator: str = "unavailable"
    budget_latency: float | None = None
    compute: float | None = None
    condition: str = "unknown"
    output_cap: int = 256
    model_version: str = "unavailable"


def frontier(
    objectives: dict[RouteId, tuple[float, float, float]],
) -> tuple[RouteId, ...]:
    """All objectives are maximized. Equal vectors remain on the frontier."""
    return tuple(
        route
        for route, point in objectives.items()
        if not any(
            all(a >= b for a, b in zip(other, point, strict=True)) and other != point
            for other in objectives.values()
        )
    )


def decide(
    request: Request,
    estimates: dict[RouteId, Estimate],
    weights: Weights,
    latency_scale: float,
    compute_scale: float,
    *,
    prefer_symbolic: bool = False,
    capability_fallback: bool = False,
    capability_first: bool = False,
) -> dict:
    if not all(
        isfinite(scale) and scale > 0 for scale in (latency_scale, compute_scale)
    ):
        raise ValueError("Normalization scales must be positive")
    records, objectives, utilities = {}, {}, {}
    fallback = []
    for route in ROUTES:
        estimate = estimates.get(route, Estimate())
        reasons = []
        grammar = symbolic_eligible(request.symbolic) if route == "symbolic" else None
        supported = route in request.capable and grammar is not False
        eligible = route in request.available and route in request.allowed and supported
        if route not in request.available:
            reasons.append("ROUTE_UNAVAILABLE")
        if route not in request.allowed:
            reasons.append("ROUTE_DISALLOWED")
        if not supported:
            reasons.append("CAPABILITY_MISMATCH")
        if grammar:
            reasons.append("SYMBOLIC_CAPABILITY_MATCH")
        if route != "symbolic" and request.resident_models is None:
            reasons.append("UNKNOWN_RESIDENCY")
        if estimate.condition == "warm":
            reasons.append("RESIDENT_MODEL_ADVANTAGE")
        budget_reasons = []
        if estimate.output_cap > request.max_output_tokens:
            budget_reasons.append("OUTPUT_CAP_EXCEEDED")
        for limit, value, code in (
            (request.max_latency_ms, estimate.budget_latency, "LATENCY"),
            (request.max_compute, estimate.compute, "COMPUTE"),
        ):
            if limit is not None and (value is None or value > limit):
                budget_reasons.append(
                    f"{code}_BUDGET_"
                    + ("UNVERIFIABLE" if value is None else "EXCEEDED")
                )
        p, latency, cost = estimate.correctness, estimate.latency, estimate.compute
        confidence_ok = request.min_correctness is None or (
            p is not None and p >= request.min_correctness
        )
        if not confidence_ok:
            reasons.append("INSUFFICIENT_CONFIDENCE")
        if eligible and "unavailable" in estimate.model_version:
            reasons.append("ESTIMATE_UNAVAILABLE")
        if p is None or latency is None or cost is None:
            reasons.append("INSUFFICIENT_EVIDENCE")
        utility = None
        if eligible and not budget_reasons and confidence_ok:
            fallback.append(route)
            if p is not None and latency is not None and cost is not None:
                utility = (
                    weights.alpha * p
                    - weights.beta * latency / latency_scale
                    - weights.gamma * cost / compute_scale
                )
                objectives[route] = (p, -latency, -cost)
                utilities[route] = utility
        records[route] = {
            **vars(estimate),
            "eligible": eligible,
            "grammar_eligible": grammar,
            "operation_supported": supported,
            "budget_feasible": not budget_reasons,
            "utility": utility,
            "reason_codes": reasons + budget_reasons,
            "switch_required": (
                True
                if estimate.condition.endswith("switch")
                else False
                if estimate.condition in {"cold", "warm", "cpu"}
                else None
            ),
        }
    pareto = frontier(objectives)
    ranking = sorted(
        pareto,
        key=lambda route: (
            -utilities[route],
            -objectives[route][0],
            -objectives[route][1],
            -objectives[route][2],
            ROUTES.index(route),
        ),
    )
    selected = ranking[0] if ranking else None
    reason = "MAXIMUM_PARETO_UTILITY" if selected else "NO_FEASIBLE_ROUTE"
    if capability_first:
        selected = fallback[0] if fallback else None
        reason = "CAPABILITY_PRIORITY" if selected else "NO_FEASIBLE_ROUTE"
    elif prefer_symbolic and "symbolic" in fallback:
        selected, reason = "symbolic", "SYMBOLIC_CAPABILITY_MATCH"
    elif selected is None and capability_fallback and fallback:
        selected, reason = fallback[0], "EXPLICIT_CAPABILITY_FALLBACK"
    for route in ROUTES:
        records[route]["pareto"] = route in pareto
    explanations = {
        "CAPABILITY_PRIORITY": "Selected the first eligible, feasible route in capability order.",
        "MAXIMUM_PARETO_UTILITY": "Selected the highest-utility route on the predicted Pareto frontier.",
        "SYMBOLIC_CAPABILITY_MATCH": "The typed input matches the bounded symbolic capability.",
        "EXPLICIT_CAPABILITY_FALLBACK": "Used the configured capability fallback after checking all constraints.",
        "NO_FEASIBLE_ROUTE": "No route met the eligibility, budget and evidence requirements of this policy.",
    }
    return {
        "version": VERSION,
        "explanation": explanations[reason],
        "weights": weights.model_dump(),
        "candidates": records,
        "selected": selected,
        "pareto": pareto,
        "observed_residency": request.resident_models,
        "status": "selected" if selected else "abstained",
        "selection_utility_margin": (
            utilities[ranking[0]] - utilities[ranking[1]]
            if len(ranking) > 1
            and selected == ranking[0]
            and reason == "MAXIMUM_PARETO_UTILITY"
            else None
        ),
        "reason_codes": [reason],
    }
