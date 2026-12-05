"""Measure the pinned NLI runtime with bounded controlled examples."""

import json
import os
import platform
import subprocess
from pathlib import Path
from time import perf_counter

from backend.app.execution.nli import (
    CHECKSUMS,
    MODEL_ID,
    MODEL_REVISION,
    Batch,
    CpuNli,
    Pair,
)

REPORT = Path("artifacts/phase4/v1/nli-cpu-probe.json")
PAIRS = (
    ("A child is eating an apple.", "Someone is eating fruit.", "entailment"),
    ("A child is eating an apple.", "The child lives in Canada.", "neutral"),
    ("A child is eating an apple.", "Nobody is eating anything.", "contradiction"),
)


def working_set():
    if platform.system() != "Windows":
        return None
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"(Get-Process -Id {os.getpid()}).WorkingSet64",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return int(result.stdout.strip())


def main():
    baseline_memory = working_set()
    started = perf_counter()
    engine = CpuNli()
    session_ms = (perf_counter() - started) * 1000
    import onnxruntime
    import tokenizers

    batch = Batch(
        pairs=tuple(Pair(premise=premise, claim=claim) for premise, claim, _ in PAIRS)
    )

    def infer():
        clock = perf_counter()
        result = engine.predict(batch)
        return result, (perf_counter() - clock) * 1000

    cold, cold_ms = infer()
    warm = []
    for _ in range(5):
        result, wall_ms = infer()
        if result != cold:
            raise ValueError("warm_predictions_changed")
        warm.append(wall_ms)
    report = {
        "schema_version": "nli-cpu-probe-v1",
        "model": MODEL_ID,
        "source_revision": MODEL_REVISION,
        "artifact_sha256": CHECKSUMS,
        "providers": engine.session.get_providers(),
        "onnxruntime_version": onnxruntime.__version__,
        "tokenizers_version": tokenizers.__version__,
        "platform": platform.platform(),
        "batch": len(PAIRS),
        "sequence_limit": 128,
        "id2label": engine.mapping,
        "session_initialization_ms": session_ms,
        "cold_inference_ms": cold_ms,
        "warm_inference_ms": warm,
        "working_set_before_bytes": baseline_memory,
        "working_set_after_bytes": working_set(),
        "examples": [
            {
                "premise": premise,
                "claim": claim,
                "expected": expected,
                **prediction.model_dump(),
            }
            for (premise, claim, expected), prediction in zip(
                PAIRS, cold.predictions, strict=True
            )
        ],
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    if any(row["expected"] != row["label"] for row in report["examples"]):
        raise SystemExit("controlled NLI labels did not all match")


if __name__ == "__main__":
    main()
