"""Separately versioned production evaluation runner for NeuroRouteAgent.

Never modifies or tunes on frozen neuroroute-150-v1 held-out tasks.
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from backend.app.agent import AgentRouter, NeuroRouteAgent
from backend.app.agent.contracts import AgentTurnRequest
from backend.app.config import Settings
from backend.app.persistence.database import Database
from backend.app.persistence.graphs import GraphStore
from backend.app.providers import ModelProviderRegistry
from backend.app.routing.service import Routing
from backend.app.tools import ToolRegistry

DATASET = Path("benchmarks/datasets/neuroroute-prod-v1/tasks.jsonl")


class _EvalRuns:
    def __init__(self, settings: Settings) -> None:
        self.ollama = type("OllamaStub", (), {"settings": settings})()
        self.dispatch_lock = asyncio.Lock()
        self.jobs: set[Any] = set()
        self.ollama_waiters = 0


def _score(task: dict[str, Any], answer: str, verification_status: str) -> bool:
    low = answer.lower()
    if "expected_exact" in task:
        return task["expected_exact"] in answer.replace(",", "")
    if "required_fields" in task:
        try:
            obj = json.loads(answer)
            return isinstance(obj, dict) and all(k in obj for k in task["required_fields"])
        except ValueError:
            return False
    if "expected_keywords" in task:
        return all(kw.lower() in low for kw in task["expected_keywords"])
    return verification_status in {"exact_verified", "evidence_supported"}


async def run_eval(output_dir: Path, policies: tuple[str, ...]) -> dict[str, Any]:
    settings = Settings(_env_file=(".env", ".env.runtime"))  # type: ignore[call-arg]
    tasks = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "protocol": "neuroroute-prod-eval-v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset": str(DATASET),
        "task_count": len(tasks),
        "policies": {},
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=5), trust_env=False) as client:
        registry = ModelProviderRegistry(settings, None, client)
        tools = ToolRegistry(settings, client)
        routing_svc = Routing(_EvalRuns(settings), None, frozenset())  # type: ignore[arg-type]
        agent = NeuroRouteAgent(
            provider_registry=registry,
            tool_registry=tools,
            router=AgentRouter(routing_svc, registry),
            graph_store=GraphStore(Database(settings)),
        )
        owner = uuid4()
        for policy in policies:
            results = []
            for task in tasks:
                req = AgentTurnRequest(
                    prompt=task["prompt"],
                    mode="adaptive",
                    routing_mode=policy,  # type: ignore[arg-type]
                    structured_fields=tuple(task.get("required_fields") or ()),
                )
                events = [ev async for ev in agent.run_stream(owner, req)]
                final = events[-1]
                payload = final.payload
                answer = str(payload.get("answer") or "")
                telemetry = payload.get("telemetry") or {}
                ver = payload.get("verification") or {}
                passed = _score(task, answer, str(ver.get("status") or ""))
                results.append(
                    {
                        "task_id": task["id"],
                        "category": task["category"],
                        "status": final.kind,
                        "passed": passed,
                        "wall_ms": telemetry.get("total_wall_ms"),
                        "ttft_ms": telemetry.get("ttft_ms"),
                        "input_tokens": telemetry.get("input_tokens"),
                        "output_tokens": telemetry.get("output_tokens"),
                        "strong_calls": telemetry.get("strong_model_calls", 0),
                        "escalations": telemetry.get("escalation_count", 0),
                        "verification_status": ver.get("status"),
                    }
                )
            latencies = [r["wall_ms"] for r in results if isinstance(r["wall_ms"], (int, float))]
            summary["policies"][policy] = {
                "submitted": len(results),
                "passed": sum(1 for r in results if r["passed"]),
                "accuracy": sum(1 for r in results if r["passed"]) / len(results),
                "mean_wall_ms": sum(latencies) / len(latencies) if latencies else None,
                "strong_calls": sum(r["strong_calls"] for r in results),
                "escalations": sum(r["escalations"] for r in results),
                "results": results,
            }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/prod-eval-v1")
    )
    parser.add_argument(
        "--policies",
        nargs="+",
        default=["fixed_fast", "fixed_strong", "capability", "adaptive"],
    )
    args = parser.parse_args()
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        res = runner.run(run_eval(args.output, tuple(args.policies)))
    print(json.dumps({k: {"passed": v["passed"], "submitted": v["submitted"], "mean_wall_ms": v["mean_wall_ms"]} for k, v in res["policies"].items()}, indent=2))


if __name__ == "__main__":
    main()
