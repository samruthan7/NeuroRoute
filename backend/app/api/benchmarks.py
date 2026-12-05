"""Read owner-specific aggregate benchmark publications."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from backend.app.api.routes import Owner
from backend.app.schemas import Contract

router = APIRouter()
PUBLICATIONS = Path(".runtime/benchmark-publications")


class Distribution(Contract):
    observed: int
    mean: float | None
    median: float | None
    p90: float | None
    p95: float | None
    maximum: float | None


class Cohort(Contract):
    submitted: int
    correct: int


class PolicySummary(Contract):
    submitted: int
    overall_correct: int
    overall_accuracy: float
    selective_accuracy: float | None
    answer_coverage: float
    statuses: dict[str, int]
    all_submission_latency_ms: Distribution
    completed_latency_ms: Distribution
    category: dict[str, Cohort]
    difficulty: dict[str, Cohort]
    component_counts: dict[str, int]
    compute: dict[str, float | None]
    verification: dict[str, float | None]
    escalation: dict[str, float | None]
    routing: dict[str, int]


class Comparison(Contract):
    challenger: str
    baseline: str
    task_pairs: int
    effects: dict[str, float | None]
    confidence_intervals: dict[str, tuple[float, float] | None]


class Provenance(Contract):
    dataset: str
    rubric: str
    protocol_sha256: str
    result_sha256: str
    configuration_sha256: str


class BenchmarkSummary(Contract):
    id: UUID
    provenance: Provenance
    policies: dict[str, PolicySummary]
    comparisons: list[Comparison]
    pareto_policies: list[str]
    limitations: list[str]


@router.get("/benchmarks/{benchmark_id}", response_model=BenchmarkSummary)
def benchmark(benchmark_id: UUID, owner: Owner) -> BenchmarkSummary:
    path = PUBLICATIONS / str(owner) / f"{benchmark_id}.json"
    try:
        summary = BenchmarkSummary.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        raise HTTPException(404, "benchmark_not_found") from None
    except (OSError, ValidationError):
        raise HTTPException(503, "benchmark_unavailable") from None
    if summary.id != benchmark_id:
        raise HTTPException(503, "benchmark_unavailable")
    return summary
