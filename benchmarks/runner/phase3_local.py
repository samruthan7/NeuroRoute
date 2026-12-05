"""Run a fixed Phase 3 engineering panel with real local adapters and an in-memory journal."""

import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter
from uuid import UUID

import httpx

from backend.app.adapters.ollama import Ollama
from backend.app.adapters.registry import create_registry
from backend.app.config import Settings
from backend.app.execution.graph_compiler import GraphRequest, compile_graph
from backend.app.execution.graph_executor import GraphExecutor
from backend.app.execution.guard import ProcessGuard
from backend.app.execution.runs import Runs
from backend.app.persistence.database import Database
from backend.app.routing.service import Routing
from backend.app.routing.submission import RoutingFailure
from backend.app.schemas import RunBudgetV1, SymbolicInput

OWNER = UUID(int=0)
PANEL = (
    ("arithmetic", "arithmetic", "14+28", "42"),
    ("fraction", "arithmetic", "9/12", "3/4"),
    ("algebra", "simplify", "2*x+3*x", "5*x"),
    ("negative", "arithmetic", "4-9", "-5"),
    ("power", "arithmetic", "2**6", "64"),
    ("unsafe-input", "arithmetic", "open('x')", None),
    ("parallel-arithmetic", "arithmetic", "6*7", "42"),
    ("parallel-algebra", "simplify", "x+x", "2*x"),
    ("short-attempt-budget", "arithmetic", "1+1", None),
    ("deadline", "arithmetic", "123*456", None),
    (
        "language-capital",
        None,
        "What is the capital of Japan? Answer in one word.",
        "Tokyo",
    ),
    (
        "language-reasoning",
        None,
        "Alice is older than Bob. Bob is older than Carol. Who is youngest? Answer in one word.",
        "Carol",
    ),
    ("assisted", "arithmetic", "3*9", "27"),
    (
        "limited-language",
        None,
        "What is the capital of France? Answer in one word.",
        "Paris",
    ),
    (
        "evidence",
        None,
        "What is the station call sign according to the evidence?",
        None,
    ),
)


async def run(output: Path) -> None:
    settings = Settings()
    with ProcessGuard() as guard:
        async with httpx.AsyncClient(
            base_url=settings.ollama_base_url, trust_env=False
        ) as client:
            ollama = Ollama(settings, client, guard.marker)
            registry = create_registry(ollama)
            runs = Runs(Database(settings), ollama)
            routing = Routing(runs, registry, frozenset())
            executor = GraphExecutor(registry, runs.dispatch_lock)

            async def no_retrieval(vector):
                raise AssertionError("Evidence needs the database migration")

            try:
                with output.open("x", encoding="utf-8") as stream:
                    for label, operation, text, expected in PANEL:
                        row = await run_case(
                            label,
                            operation,
                            text,
                            expected,
                            routing,
                            executor,
                            no_retrieval,
                        )
                        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                        stream.flush()
            finally:
                await ollama.close()


async def run_case(label, operation, text, expected, routing, executor, retrieve):
    if label == "evidence":
        return {"case": label, "status": "blocked", "reason": "migration_not_applied"}
    values = (SymbolicInput(operation=operation, expression=text),) if operation else ()
    if label.startswith("parallel"):
        values += (SymbolicInput(operation="arithmetic", expression="1+2"),)
    payload = GraphRequest(
        text="Compute " + text if operation else text,
        calculations=values,
        explain=label == "assisted",
        max_attempts=2 if label == "short-attempt-budget" else 12,
        budget=RunBudgetV1(
            deadline_seconds=0.1 if label == "deadline" else 30,
            max_output_tokens=2 if label == "limited-language" else 48,
        ),
    )
    events = []
    clock = asyncio.get_running_loop().time()
    start = perf_counter()

    async def record(kind, node, metadata):
        events.append(
            {
                "sequence": len(events) + 1,
                "kind": kind,
                "node": node,
                "metadata": metadata,
            }
        )

    try:
        graph, decision = await compile_graph(payload, routing, OWNER, clock)
    except RoutingFailure as exc:
        return {"case": label, "status": "rejected", "reason": exc.code}
    compile_ms = (perf_counter() - start) * 1000
    result = await executor.execute(
        graph, clock + payload.budget.deadline_seconds, record, retrieve
    )
    answer = result["outputs"].get("result", {}).get("answer", "")
    if expected is None:
        correct = None
    elif label.startswith("parallel"):
        correct = result["status"] == "completed" and json.loads(answer) == [
            expected,
            "3",
        ]
    elif operation:
        correct = answer.split("\n", 1)[0] == f"Exact result: {expected}"
    else:
        correct = answer.strip().strip(".").casefold() == expected.casefold()
    return {
        "case": label,
        "expected": expected,
        "correct": correct,
        "compile_ms": compile_ms,
        "total_ms": (perf_counter() - start) * 1000,
        "definition": graph.model_dump(mode="json"),
        "decision": decision,
        "events": events,
        **result,
    }


if __name__ == "__main__":
    asyncio.run(run(Path(sys.argv[1])))
