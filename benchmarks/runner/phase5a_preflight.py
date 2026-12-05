"""Audit recovered development evidence before sealing the test protocol."""

import argparse
import json
import sqlite3
from collections import Counter
from hashlib import sha256
from pathlib import Path

from backend.app.config import Settings
from backend.app.execution.nli import CHECKSUMS, MODEL_DIR
from benchmarks.runner.phase5a_audit import audit
from benchmarks.runner.phase5a_residency import SEQUENCES
from benchmarks.runner.phase5a_seal import canonical, provider_identity
from ml.evaluate.phase5a_metrics import describe, timings
from ml.evaluate.phase5a_score import durable_outcomes, score

RUNTIME = Path(".runtime")
EXISTING = Path("artifacts/phase5a/preflight-v1")


def only_path(pattern: str) -> Path:
    paths = list(RUNTIME.glob(pattern))
    if len(paths) != 1:
        raise ValueError(f"Expected exactly one recovered journal for {pattern}")
    return paths[0]


def checksum(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def summarize(manifest: Path, checkpoint: Path) -> tuple[dict, dict]:
    _, _, outcomes = durable_outcomes(manifest, checkpoint)
    first = score(manifest, checkpoint)
    if first != score(manifest, checkpoint):
        raise ValueError("Development scorer replay differs")
    return describe(first, outcomes)["policies"], outcomes


def preflight() -> dict:
    audit()
    compile_path = EXISTING / "graph-compilation.json"
    compiled = json.loads(compile_path.read_bytes())
    primary = only_path("phase5a-preflight-v2/*/manifest.json")
    ablations = only_path("phase5a-ablation-preflight/*/manifest.json")
    primary_journal = primary.with_name("outcomes.sqlite")
    ablation_journal = ablations.with_name("outcomes.sqlite")
    primary_stats, primary_outcomes = summarize(primary, primary_journal)
    ablation_stats, ablation_outcomes = summarize(ablations, ablation_journal)
    residency = only_path("phase5a-residency/*/outcomes.sqlite")
    with sqlite3.connect(residency.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        transitions = {
            slot: json.loads(row)
            for slot, row in conn.execute("SELECT slot, outcome FROM attempts")
        }
    expected = {
        f"{wave}/{step}/{regime}"
        for wave, sequence in enumerate(SEQUENCES)
        for step, (regime, _, _) in enumerate(sequence)
    }
    current = RUNTIME / "phase5a-current-provider/evidence.json"
    provider = json.loads(current.read_bytes())
    digests, version = provider_identity(Settings())
    authorization = [
        {who for who, item in provider[window].items() if item["authorized"]}
        for window in ("before", "during", "after")
    ]
    authentic = authorization == [set(), {"isolation-a"}, set()]
    provenance = provider["during"]["isolation-a"]["available"]
    evidence_events = primary_outcomes["D/retrieval-call-sign-fixture"]["events"]
    strong = provider["results"]["B"]["status"]
    pipeline = provider["results"]["F"]["status"]
    revisions = {entry.get("eligible_revision") for entry in compiled}
    stats = {
        "provider_models": provider["provider"] == version
        and provider["models"] == digests,
        "provider_identity": {"models": digests, "version": version},
        "symbolic": primary_outcomes["C/powers-01"]["status"] == "completed",
        "retrieval": any(event["kind"] == "graph.revised" for event in evidence_events),
        "nli": all(
            checksum(MODEL_DIR / name) == expected
            for name, expected in CHECKSUMS.items()
        )
        and any(event["kind"] == "verification.completed" for event in evidence_events),
        "restricted_database": authentic,
        "pooler_owner_scope": authentic,
        "policy_compile": len(compiled) == 36
        and all(row["http"] == 200 for row in compiled),
        "reserves": {"RETRIEVAL_ESCALATION", "LARGER_MODEL"} <= revisions
        and all(
            node["tokens"] == 256
            for row in compiled
            for node in row["initial_generation"]
        ),
        "relay_telemetry": bool(timings(primary_outcomes["B/implication-01"])),
        "scoring_replay": set(primary_stats) == set("ABCDE")
        and set(ablation_stats) == set("FGHIJ"),
        "authorization_restoration": authentic,
        "fixed_strong_pipeline": strong == "completed"
        and pipeline in {"completed", "abstained"},
        "training_provenance": provenance,
        "residency_configuration": transitions.keys() == expected
        and all(row["status"] == "completed" for row in transitions.values()),
        "development_statuses": {
            slot: row["status"]
            for slot, row in (primary_outcomes | ablation_outcomes).items()
        },
        "current_provider_probes": provider["results"],
        "residency_transition_counts": dict(
            Counter(row["measured_transition"] for row in transitions.values())
        ),
        "residency_observations": [
            {
                "slot": slot,
                "requested": row["regime"],
                "observed": row["measured_transition"],
                "run_wall_ms": row["run"].get("run_wall_ms"),
                "attempts": [entry["telemetry"] for entry in row["attempts"]],
            }
            for slot, row in transitions.items()
        ],
        "evidence_sha256": {
            str(path): checksum(path)
            for path in (
                compile_path,
                current,
                primary,
                primary_journal,
                ablations,
                ablation_journal,
                residency,
            )
        },
    }
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    evidence = preflight()
    args.target.parent.mkdir(parents=True, exist_ok=True)
    with args.target.open("xb") as output:
        output.write(canonical(evidence))


if __name__ == "__main__":
    main()
