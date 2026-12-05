"""Deterministic paired estimates for grouped benchmark observations."""

from collections import defaultdict
from dataclasses import dataclass
from math import comb
from random import Random
from statistics import mean, quantiles


@dataclass(frozen=True)
class Pair:
    family: str
    baseline_correct: bool
    challenger_correct: bool
    baseline_latency_ms: float | None
    challenger_latency_ms: float | None
    baseline_strong_calls: int
    challenger_strong_calls: int


def reduction(baseline: float, challenger: float) -> float | None:
    return (baseline - challenger) / baseline if baseline else None


def effects(rows: list[Pair]) -> dict[str, float | None]:
    latency_pairs = [
        (row.baseline_latency_ms, row.challenger_latency_ms)
        for row in rows
        if row.baseline_latency_ms is not None and row.challenger_latency_ms is not None
    ]
    baseline_latency = (
        mean(item[0] for item in latency_pairs) if latency_pairs else None
    )
    challenger_latency = (
        mean(item[1] for item in latency_pairs) if latency_pairs else None
    )
    return {
        "accuracy_difference": mean(
            int(row.challenger_correct) - int(row.baseline_correct) for row in rows
        ),
        "latency_difference_ms": challenger_latency - baseline_latency
        if challenger_latency is not None and baseline_latency is not None
        else None,
        "latency_reduction": reduction(baseline_latency, challenger_latency)
        if challenger_latency is not None and baseline_latency is not None
        else None,
        "strong_call_reduction": reduction(
            sum(row.baseline_strong_calls for row in rows),
            sum(row.challenger_strong_calls for row in rows),
        ),
    }


def paired_summary(
    rows: list[Pair], *, seed: int = 20261201, replicates: int = 10_000
) -> dict:
    groups: dict[str, list[Pair]] = defaultdict(list)
    for row in rows:
        groups[row.family].append(row)
    if len(groups) < 2 or replicates < 2:
        raise ValueError("Grouped bootstrap requires at least two families and draws")

    favorable = sum(row.challenger_correct and not row.baseline_correct for row in rows)
    unfavorable = sum(
        row.baseline_correct and not row.challenger_correct for row in rows
    )
    discordant = favorable + unfavorable
    exact = min(
        1.0,
        2
        * sum(comb(discordant, k) for k in range(min(favorable, unfavorable) + 1))
        / (2**discordant),
    )

    random = Random(seed)
    families = sorted(groups)
    estimates = effects(rows)
    samples: dict[str, list[float]] = {metric: [] for metric in estimates}
    for _ in range(replicates):
        draw = random.choices(families, k=len(families))
        for metric, value in effects(
            [row for family in draw for row in groups[family]]
        ).items():
            if value is not None:
                samples[metric].append(value)

    intervals = {}
    for metric, values in samples.items():
        bounds = (
            quantiles(values, n=40, method="inclusive")
            if len(values) == replicates
            else None
        )
        intervals[metric] = [bounds[0], bounds[-1]] if bounds else None
    return {
        "task_pairs": len(rows),
        "latency_pairs": sum(
            row.baseline_latency_ms is not None
            and row.challenger_latency_ms is not None
            for row in rows
        ),
        "families": len(groups),
        "effects": estimates,
        "group_bootstrap_95_percent": intervals,
        "bootstrap_replicates": replicates,
        "bootstrap_seed": seed,
        "defined_draws": {metric: len(values) for metric, values in samples.items()},
        "discordance": {"challenger_only": favorable, "baseline_only": unfavorable},
        "mcnemar_exact_descriptive_p": exact,
    }
