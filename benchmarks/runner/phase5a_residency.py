"""Run repeated controlled development-only residency transitions."""

import json
from hashlib import sha256
from pathlib import Path

from backend.app.schemas import AttemptSnapshotV1
from benchmarks.runner.phase2a_residency import FAST, STRONG, observed
from benchmarks.runner.phase5a_checkpoint import Journal
from ml.collect.pilot import client_for, execute
from ml.prepare.phase2a import load_development

SEQUENCES = (
    (
        ("cold_fast", FAST, "request_unload"),
        ("warm_fast", FAST, "natural"),
        ("fast_to_strong", STRONG, "natural"),
        ("cold_strong", STRONG, "request_unload"),
        ("warm_strong", STRONG, "natural"),
        ("strong_to_fast", FAST, "natural"),
        ("embedding_after_fast", "minilm", "natural"),
        ("fast_after_embedding", FAST, "natural"),
    ),
    (
        ("cold_strong", STRONG, "request_unload"),
        ("warm_strong", STRONG, "natural"),
        ("strong_to_fast", FAST, "natural"),
        ("cold_fast", FAST, "request_unload"),
        ("warm_fast", FAST, "natural"),
        ("fast_to_strong", STRONG, "natural"),
        ("embedding_after_strong", "minilm", "natural"),
        ("strong_after_embedding", STRONG, "natural"),
    ),
)


def collect(target: Path) -> None:
    manifest, tasks = load_development()
    task = min((task for task in tasks if task.symbolic), key=lambda item: item.id)
    identity = sha256(
        json.dumps([manifest, task.id, SEQUENCES, "v1"]).encode()
    ).hexdigest()
    journal = Journal(target, identity)
    try:
        if journal.pending() or journal.outcomes():
            raise ValueError(
                "Residency repetitions require an uninterrupted transition sequence"
            )
        with client_for("isolation-a") as api:
            for wave, steps in enumerate(SEQUENCES):
                for step, (regime, component, condition) in enumerate(steps):
                    slot = f"{wave}/{step}/{regime}"
                    key = sha256(
                        f"{identity}/{slot}/{target.name}".encode()
                    ).hexdigest()
                    if not journal.reserve(slot, key):
                        raise ValueError("Duplicate residency reservation")
                    state, attempts = execute(
                        api,
                        component,
                        task.prompt,
                        key,
                        condition,
                        component_input={"texts": [task.prompt]}
                        if component == "minilm"
                        else None,
                    )
                    timing = [
                        AttemptSnapshotV1.model_validate(item) for item in attempts
                    ]
                    journal.finish(
                        slot,
                        {
                            "regime": regime,
                            "status": state["status"],
                            "measured_transition": observed(timing),
                            "run": state,
                            "attempts": attempts,
                        },
                    )
                    print(slot, state["status"], observed(timing), flush=True)
    finally:
        journal.close()
