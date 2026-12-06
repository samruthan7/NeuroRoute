"""Project selected synthetic Phase 4 development journals to public fields."""

import json
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/phase4/paired-comparison-v3/live.jsonl"
TARGET = ROOT / "frontend/lib/recorded-traces.ts"
CASES = {
    ("C", "implication-01"): (
        "capability",
        "Capability routing",
        "Reasoning",
        "Moderate",
    ),
    ("E", "implication-01"): (
        "learned",
        "Learned routing and abstention",
        "Reasoning",
        "Moderate",
    ),
    ("D", "powers-02"): ("symbolic", "Symbolic correction", "Arithmetic", "Advanced"),
    ("D", "json-structure-fixture"): (
        "stronger",
        "Larger-model retry",
        "Structured output",
        "Advanced",
    ),
    ("D", "retrieval-call-sign-fixture"): (
        "retrieval",
        "Evidence retrieval retry",
        "Retrieval",
        "Advanced",
    ),
}
TIMING = (
    "wall_ms",
    "queue_ms",
    "model",
    "load_ns",
    "prefill_ns",
    "generation_ns",
    "input_tokens",
    "output_tokens",
    "provider_request_dispatched",
    "missing_reason",
)


def pick(row, keys):
    return {key: row[key] for key in keys if key in row}


def definition(row, public_id):
    return {
        "id": public_id,
        **pick(
            row,
            (
                "family",
                "revision",
                "verify_answer",
                "outputs",
                "budget",
                "max_attempts",
            ),
        ),
        "nodes": [
            {
                **pick(
                    node,
                    (
                        "id",
                        "operation",
                        "component",
                        "dependencies",
                        "resource",
                        "output",
                    ),
                ),
                "input_ports": sorted(node.get("inputs", {})),
            }
            for node in row["nodes"]
        ],
    }


def output(row):
    selected = pick(row, ("answer", "result", "stop_reason"))
    evidence = row.get("evidence")
    if isinstance(evidence, list):
        synthetic = {
            "North Terrace field station official landing beacon call sign. This directory entry for the official landing beacon call sign for the North Terrace field station lists no assigned call sign.",
            "North Terrace station radio roster. The official landing beacon call sign is COBALT FINCH.",
        }
        excerpts = [
            entry["content"] for entry in evidence if entry.get("content") in synthetic
        ]
        if excerpts:
            selected["synthetic_excerpts"] = excerpts
    return selected


def journal(row, public_id):
    data = row["payload"]
    payload = pick(
        data,
        (
            "status",
            "reason",
            "action",
            "revision",
            "from_component",
            "to_component",
            "reserved_output_tokens",
            "wall_ms",
            "resource",
            "truncated",
            "route_success_estimate",
        ),
    )
    if "definition" in data:
        payload.update(
            definition=definition(data["definition"], public_id),
            retained=data.get("retained", []),
        )
    if isinstance(data.get("output"), dict):
        payload["output"] = output(data["output"])
    if isinstance(data.get("outputs"), dict):
        payload["outputs"] = {
            name: output(value)
            for name, value in data["outputs"].items()
            if isinstance(value, dict)
        }
    if data.get("findings"):
        payload["findings"] = [
            pick(finding, ("verifier", "status", "reason", "wall_ms"))
            for finding in data["findings"]
        ]
    if isinstance(data.get("verification"), dict):
        payload["verification"] = {
            "decision": pick(
                data["verification"].get("decision", {}), ("action", "reason")
            )
        }
    if isinstance(data.get("telemetry"), dict):
        payload["attempts"] = [
            pick(attempt.get("timing", {}), TIMING)
            for attempt in data["telemetry"].get("attempts", [])
        ]
        payload.update(pick(data["telemetry"], ("wall_ms",)))
    return {
        **pick(row, ("sequence", "kind", "node_id")),
        "graph_id": public_id,
        "payload": payload,
    }


def project(row, case):
    slug, title, category, difficulty = case
    public_id = str(uuid5(NAMESPACE_URL, f"urn:neuroroute:recorded:{slug}"))
    snapshot = row["snapshot"]
    route = snapshot.get("routing", {})
    decision = route.get("decision", {})
    return {
        "slug": slug,
        "title": title,
        "category": category,
        "difficulty": difficulty,
        "task": row["request"]["text"],
        "status": row["status"],
        "client_wall_ms": row["wall_ms"],
        "definition": definition(snapshot["definition"], public_id),
        "routing": {
            **pick(route, ("policy", "profile")),
            "decision": {
                **pick(decision, ("selected", "status", "reason_codes", "explanation")),
                "candidates": {
                    key: pick(
                        candidate,
                        (
                            "correctness",
                            "latency",
                            "budget_latency",
                            "compute",
                            "eligible",
                            "budget_feasible",
                            "utility",
                            "reason_codes",
                            "method",
                            "output_cap",
                        ),
                    )
                    for key, candidate in decision.get("candidates", {}).items()
                },
            },
        },
        "events": [journal(event, public_id) for event in row["events"]],
    }


def main():
    source = SOURCE.read_bytes()
    checksum = sha256(source).hexdigest()
    manifest = (SOURCE.parent / "SHA256SUMS").read_text().splitlines()
    if not any(line.split() == [checksum, SOURCE.name] for line in manifest):
        raise SystemExit("Recorded source checksum mismatch")
    rows = {}
    for line in source.splitlines():
        row = json.loads(line)
        key = row["policy"], row["task"]
        if key in CASES:
            if key in rows:
                raise SystemExit("Duplicate selected trace")
            rows[key] = row
    traces = [project(rows[key], CASES[key]) for key in CASES]
    TARGET.write_text(
        "// Allowlisted projection of Phase 4 development journals. Regenerate with scripts/export_recorded_studio.py.\n"
        f"export const recordedSourceSha256 = '{checksum}'\n"
        "const traces = "
        + json.dumps(traces, ensure_ascii=False, indent=2)
        + "\n\nexport default traces\n",
        encoding="utf-8",
    )
    print(f"Projected {len(traces)} development traces")


if __name__ == "__main__":
    main()
