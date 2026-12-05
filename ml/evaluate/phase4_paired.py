"""Freeze and execute the development-only Phase 4 paired comparison."""

import ast
import csv
import json
import random
import statistics
import sys
import time
from hashlib import sha256
from pathlib import Path

import httpx

from backend.app.config import LocalSettings
from ml.collect.pilot import normalized
from ml.prepare.phase2a import citation, number

ROOT = Path("artifacts/phase4/paired-comparison-v1")
DEV = Path("benchmarks/datasets/neuroroute-150-v1/development-tasks.jsonl")
PORT = "http://127.0.0.1:8000/api/v1"
POLICIES = ("A", "B", "C", "D", "E")
BUDGET = {"deadline_seconds": 120, "max_output_tokens": 64}
TERMINAL = {"completed", "failed", "abstained", "timed_out", "cancelled"}
IDS = (
    "powers-01",
    "fraction-equation-01",
    "implication-01",
    "filter-01",
    "solar-order-01",
    "ferry-policy-01",
    "reorder-01",
    "batch-count-01",
    "powers-02",
    "ferry-policy-02",
)


def freeze():
    raw = DEV.read_bytes()
    by_id = {row["id"]: row for line in raw.splitlines() if (row := json.loads(line))}
    tasks = [by_id[key] for key in IDS]
    assert all(task["split"] in {"train", "validation"} for task in tasks)
    extra = json.loads(Path("artifacts/phase4/retrieval-v1/panel.json").read_bytes())
    chunks = [extra["directory_chunk"], extra["answer_chunk"]]
    tasks += [
        {
            "id": "json-structure-fixture",
            "category": "structured",
            "group": "json-structure-fixture",
            "prompt": "Return only JSON. Include string fields museum, exhibit, city, curator, accession with values Cedar Museum, Glass Birds, Hill City, Noor Lee, CT-2026-041 respectively.",
            "expected": {
                "museum": "Cedar Museum",
                "exhibit": "Glass Birds",
                "city": "Hill City",
                "curator": "Noor Lee",
                "accession": "CT-2026-041",
            },
            "required_json_fields": [
                "museum",
                "exhibit",
                "city",
                "curator",
                "accession",
            ],
            "scorer": "json_exact",
            "symbolic": None,
        },
        {
            "id": "retrieval-call-sign-fixture",
            "category": "evidence_grounded",
            "group": "retrieval-call-sign-fixture",
            "prompt": "\n".join(
                chunks + [extra["question"], "Answer with the call sign only."]
            ),
            "question": extra["question"],
            "chunks": chunks,
            "expected": "COBALT FINCH",
            "scorer": "exact",
            "symbolic": None,
        },
    ]
    settings = LocalSettings()
    manifest = {
        "version": "phase4-paired-development-v1",
        "development_sha256": sha256(raw).hexdigest(),
        "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "tasks": tasks,
        "budget": BUDGET,
        "policies": {
            "A": "fixed qwen-fast",
            "B": "fixed qwen-strong",
            "C": "capability graph",
            "D": "capability verified graph with bounded eligible escalation",
            "E": "authorized learned verified graph with bounded eligible escalation",
        },
        "settings": settings.model_dump(
            include={
                "ollama_fast_model",
                "ollama_strong_model",
                "ollama_embedding_model",
                "ollama_num_ctx",
                "ollama_num_predict",
                "ollama_temperature",
                "ollama_seed",
                "ollama_concurrency",
            }
        ),
        "residency": "Serial execution without forced unload. Policy order rotates by task. Provider residency and loading are recorded where available.",
        "scoring": "Original development rubric with graph symbolic wrapper removal. Synthetic JSON uses object equality. All abstentions and failures are incorrect overall.",
        "retest": "Retry read-only polling on transient transport failure only. Never resubmit a failed generation.",
        "order": [
            {"task": task["id"], "policy": POLICIES[(i + j) % 5]}
            for i, task in enumerate(tasks)
            for j in range(5)
        ],
    }
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "manifest.json").open("x", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")


def get(client, path, **kwargs):
    for attempt in range(3):
        try:
            response = client.get(path, **kwargs)
            if response.status_code != 503 or attempt == 2:
                response.raise_for_status()
                return response
        except httpx.TransportError:
            if attempt == 2:
                raise
        time.sleep(0.5)
    raise RuntimeError("read attempts exhausted")


def is_correct(task, answer):
    if answer is None:
        return False
    if answer.startswith("Exact result: "):
        answer = answer.removeprefix("Exact result: ").split("\n\n", 1)[0]
        if answer.startswith("["):
            try:
                values = ast.literal_eval(answer)
                answer = (
                    str(values[0])
                    if isinstance(values, list) and len(values) == 1
                    else answer
                )
            except (ValueError, SyntaxError):
                pass
    if task["scorer"] == "number":
        return number(answer) == number(task["expected"])
    if task["scorer"] == "citation":
        return citation(answer) == citation(task["expected"])
    if task["scorer"] == "json_exact":
        try:
            return json.loads(answer) == task["expected"]
        except ValueError:
            return False
    if task["category"] == "instruction_following":
        return answer.strip() == task["expected"]
    return normalized(answer) == normalized(task["expected"])


def run_one(client, task, policy, documents, run_key, result):
    fixed = policy in {"A", "B"}
    root = "runs" if fixed else "graphs"
    if fixed:
        body = {
            "component": "qwen-fast" if policy == "A" else "qwen-strong",
            "input": {"text": task["prompt"]},
            "budget": BUDGET,
        }
    else:
        verified = policy in {"D", "E"}
        body = {"text": task["prompt"], "budget": BUDGET, "verify_answer": verified}
        if policy == "E":
            body["routing_mode"] = "learned"
        if task.get("symbolic"):
            body["calculations"] = [task["symbolic"]]
            if verified and task["id"] == "powers-02":
                body["generate_arithmetic_candidate"] = True
        if task["category"] == "evidence_grounded":
            if task["id"] not in documents:
                if task.get("chunks"):
                    first, second = task["chunks"]
                    passage = first.ljust(512) + second
                else:
                    passage = task["prompt"].split("\nQuestion:", 1)[0]
                ingested = client.post(
                    PORT + "/evidence",
                    json={"source": "phase4-paired-" + task["id"], "content": passage},
                )
                ingested.raise_for_status()
                documents[task["id"]] = ingested.json()
            body["document_id"] = documents[task["id"]]["document_id"]
            body["text"] = (
                task.get("question")
                or task["prompt"].split("\nQuestion:", 1)[1].strip()
            )
            if verified:
                body["retrieval_output_tokens"] = 32
        if verified and task.get("required_json_fields"):
            body["required_json_fields"] = task["required_json_fields"]
            body["escalation_output_tokens"] = 48
    path = f"{PORT}/{root}"
    result["request"] = body
    start = time.monotonic()
    response = client.post(
        path + ("" if fixed else "/execute"),
        headers={"Idempotency-Key": run_key},
        json=body,
    )
    result["submission_status"] = response.status_code
    if response.status_code != 202:
        result.update(
            status="ineligible" if response.status_code in {403, 422} else "failed",
            error=response.json().get("error"),
        )
        return
    run_id = response.json()["run_id" if fixed else "graph_id"]
    result["run_id"] = run_id
    path += "/" + run_id
    while time.monotonic() - start < BUDGET["deadline_seconds"] + 15:
        snapshot = get(client, path).json()
        if snapshot["status"] in TERMINAL:
            break
        time.sleep(0.8)
    result.update(
        status=snapshot["status"],
        wall_ms=(time.monotonic() - start) * 1000,
        snapshot=snapshot,
    )
    if snapshot["status"] not in TERMINAL:
        return
    if fixed:
        result["telemetry"] = get(client, path + "/telemetry").json()
        answer = (snapshot.get("result") or {}).get("answer")
    else:
        events = get(client, path + "/events")
        result["events"] = [
            json.loads(line[6:])
            for line in events.text.splitlines()
            if line.startswith("data: ")
        ]
        terminal = result["events"][-1]["payload"]
        answer = (terminal.get("outputs") or {}).get("result", {}).get("answer")
    result["answer"] = answer
    result["correct"] = snapshot["status"] == "completed" and is_correct(task, answer)


def execute():
    raw = (ROOT / "manifest.json").read_bytes()
    frozen = json.loads(raw)
    by_id = {row["id"]: row for row in frozen["tasks"]}
    token = Path(".runtime/isolation-a.token").read_text().strip()
    digest = sha256(raw).hexdigest()
    with (
        (ROOT / "live.jsonl").open("x", encoding="utf-8") as stream,
        httpx.Client(
            timeout=140, trust_env=False, headers={"Authorization": f"Bearer {token}"}
        ) as client,
    ):
        probe = client.post(
            PORT + "/routing/preview",
            json={"text": "Development authorization probe.", "mode": "learned"},
        )
        documents = {}
        for item in frozen["order"]:
            case = dict(item)
            task = by_id[item["task"]]
            try:
                if item["policy"] == "E" and probe.status_code != 200:
                    case.update(
                        status="ineligible",
                        error="learned_authorization_probe_denied",
                        submission_status=probe.status_code,
                    )
                else:
                    run_one(
                        client,
                        task,
                        item["policy"],
                        documents,
                        f"phase4-paired-{digest[:12]}-{item['task']}-{item['policy']}",
                        case,
                    )
            except Exception as exc:  # noqa: BLE001 - preserve bounded diagnostics only
                case.update(status="failed", error_type=type(exc).__name__)
            stream.write(json.dumps(case) + "\n")
            stream.flush()
            print(item["task"], item["policy"], case["status"], flush=True)
        (ROOT / "document-ingest.json").write_text(
            json.dumps(documents, indent=2) + "\n", encoding="utf-8"
        )


def aggregate():
    manifest = json.loads((ROOT / "manifest.json").read_bytes())
    rows = [
        json.loads(line) for line in (ROOT / "live.jsonl").read_bytes().splitlines()
    ]
    assert [(row["task"], row["policy"]) for row in rows] == [
        (row["task"], row["policy"]) for row in manifest["order"]
    ]
    task_by_id = {task["id"]: task for task in manifest["tasks"]}
    for row in rows:
        row["category"] = task_by_id[row["task"]]["category"]
        if row.get("answer") is not None:
            assert row["correct"] == (
                row["status"] == "completed"
                and is_correct(task_by_id[row["task"]], row["answer"])
            )
        events = row.get("events", [])
        findings = [
            x["payload"] for x in events if x["kind"] == "verification.completed"
        ]
        row["verification_findings"] = findings
        row["revisions"] = sum(x["kind"] == "graph.revised" for x in events)
        row["rejections"] = sum(x["kind"] == "escalation.rejected" for x in events)
        row["escalations"] = [
            x["payload"].get("action")
            for x in events
            if x["kind"] == "escalation.requested"
        ]
        timings = [
            attempt["telemetry"]
            for attempt in row.get("telemetry", {}).get("attempts", [])
        ]
        timings += [
            attempt["timing"]
            for x in events
            for attempt in x["payload"].get("telemetry", {}).get("attempts", [])
        ]
        row["strong_calls"] = sum(t.get("model") == "qwen2.5:7b" for t in timings)
        for name in ("input_tokens", "output_tokens", "load_ns"):
            observed = [t[name] for t in timings if t.get(name) is not None]
            row[name] = sum(observed) if observed else None
        row["model_switches"] = sum(
            bool(t.get("resident_before"))
            and t.get("model") not in t["resident_before"]
            for t in timings
        )
        row["verification_ms"] = sum(
            f["wall_ms"] for fs in findings for f in fs["findings"]
        )
        row["embedding_ms"] = sum(
            x["payload"]["telemetry"]["wall_ms"]
            for x in events
            if x["kind"] == "node.completed"
            and x["node_id"] in {"embed", "retry-embed"}
        )
        row["retrieval_ms"] = sum(
            x["payload"]["telemetry"]["wall_ms"]
            for x in events
            if x["kind"] == "node.completed"
            and x["node_id"] in {"retrieve", "retry-retrieve"}
        )
        row["attempts"] = (
            sum(x["kind"] in {"node.started", "verification.started"} for x in events)
            if events
            else len(timings)
        )
    policies = {}
    for policy in POLICIES:
        cohort = [row for row in rows if row["policy"] == policy]
        admitted = [row for row in cohort if row["status"] != "ineligible"]
        complete = [row for row in admitted if row["status"] == "completed"]
        correct = sum(row.get("correct", False) for row in admitted)
        measured = sorted(row["wall_ms"] for row in admitted if "wall_ms" in row)
        policies[policy] = {
            "total_tasks": len(cohort),
            "admissible_results": len(admitted),
            "completed": len(complete),
            "correct": correct,
            "incorrect_completed": len(complete) - correct,
            "overall_accuracy": correct / len(cohort) if admitted else None,
            "verified_coverage": len(complete) / len(cohort)
            if admitted and policy in {"D", "E"}
            else None,
            "verified_accuracy": correct / len(complete)
            if complete and policy in {"D", "E"}
            else None,
            "unverified_coverage": len(complete) / len(cohort)
            if policy in {"A", "B", "C"}
            else None,
            "unverified_accuracy": correct / len(complete)
            if complete and policy in {"A", "B", "C"}
            else None,
            "false_acceptances": len(complete) - correct
            if admitted and policy in {"D", "E"}
            else None,
            "abstentions": sum(row["status"] == "abstained" for row in admitted),
            "failures": sum(
                row["status"] not in {"completed", "abstained"} for row in admitted
            ),
            "ineligible": len(cohort) - len(admitted),
            "latency_observations": len(measured),
            "mean_ms": statistics.mean(measured) if measured else None,
            "median_ms": statistics.median(measured) if measured else None,
            "p95_ms": measured[-1] if measured else None,
            "total_measured_ms": sum(measured),
            "escalation_actions": [
                action for row in admitted for action in row["escalations"]
            ],
            **{
                name: sum(values)
                if (values := [r[name] for r in admitted if r[name] is not None])
                else None
                for name in (
                    "strong_calls",
                    "input_tokens",
                    "output_tokens",
                    "load_ns",
                    "model_switches",
                    "verification_ms",
                    "embedding_ms",
                    "retrieval_ms",
                    "attempts",
                    "revisions",
                    "rejections",
                )
            },
            "by_category": {
                category: {
                    "tasks": sum(r["category"] == category for r in cohort),
                    "correct": sum(
                        r["category"] == category and r.get("correct", False)
                        for r in cohort
                    ),
                }
                for category in sorted({r["category"] for r in cohort})
            },
        }
    baseline = {r["task"]: r for r in rows if r["policy"] == "B"}
    paired = {}
    for p in ("A", "C", "D", "E"):
        eligible = [r for r in rows if r["policy"] == p and r["status"] != "ineligible"]
        if not eligible:
            continue
        deltas = [
            int(r.get("correct", False))
            - int(baseline[r["task"]].get("correct", False))
            for r in eligible
        ]
        latencies = [
            r["wall_ms"] - baseline[r["task"]]["wall_ms"]
            for r in eligible
            if "wall_ms" in r and "wall_ms" in baseline[r["task"]]
        ]
        rng = random.Random(42)
        samples = sorted(
            statistics.mean(rng.choices(deltas, k=len(deltas))) for _ in range(2000)
        )
        paired[p] = {
            "n": len(deltas),
            "mean_correctness_delta": statistics.mean(deltas),
            "descriptive_task_bootstrap_95": [samples[50], samples[1949]],
            "mean_latency_delta_ms": statistics.mean(latencies) if latencies else None,
            "latency_pairs": len(latencies),
        }
    totals = {
        "version": "phase4-paired-development-v1",
        "policies": policies,
        "vs_fixed_7b": paired,
        "limitations": "Small repeated development panel. p95 is the observed maximum for at most 12 timings. Bootstrap resamples tasks, with no group-independence claim. Costs and unobserved measurements are not imputed.",
    }
    (ROOT / "metrics.json").write_bytes(
        (json.dumps(totals, indent=2, sort_keys=True) + "\n").encode()
    )
    fields = (
        "task",
        "policy",
        "category",
        "status",
        "correct",
        "wall_ms",
        "strong_calls",
        "input_tokens",
        "output_tokens",
        "load_ns",
        "model_switches",
        "verification_ms",
        "embedding_ms",
        "retrieval_ms",
        "attempts",
        "revisions",
        "rejections",
    )
    with (ROOT / "scored.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    operations = {"freeze": freeze, "execute": execute, "aggregate": aggregate}
    try:
        operations[sys.argv[1]]()
    except Exception as exc:  # noqa: BLE001 - keep secrets out of CLI output
        print("Paired runner:", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1) from None
