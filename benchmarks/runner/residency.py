"""Collect or resume a bounded fixed-baseline residency observation sequence."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from ml.collect.pilot import ROUTES, client_for, digest, execute, write_jsonl

PROMPT = "What is 9 times 7? Reply with the number only."
SEQUENCE = (
    ("requested_unload", ROUTES[0], "request_unload"),
    ("warm_repeat", ROUTES[0], "natural"),
    ("fast_to_strong", ROUTES[1], "natural"),
    ("warm_repeat", ROUTES[1], "natural"),
    ("strong_to_fast", ROUTES[0], "natural"),
    ("requested_unload", ROUTES[1], "request_unload"),
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/benchmarks/residency-v1.jsonl")
    )
    args = parser.parse_args()
    path: Path = args.output
    rows = (
        [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        if path.exists()
        else []
    )
    batch = rows[0]["batch"] if rows else uuid4().hex
    try:
        with client_for() as client:
            for repeat in range(2):
                for index, (regime, route, condition) in enumerate(SEQUENCE):
                    position = repeat * len(SEQUENCE) + index
                    if position < len(rows):
                        saved = rows[position]
                        if (
                            saved["batch"],
                            saved["repeat"],
                            saved["regime"],
                            saved["route"],
                        ) != (
                            batch,
                            repeat,
                            regime,
                            route,
                        ):
                            raise RuntimeError(
                                "Existing residency checkpoint does not match the sequence"
                            )
                        continue
                    run, attempts = execute(
                        client, route, PROMPT, digest([batch, repeat, index]), condition
                    )
                    rows.append(
                        {
                            "batch": batch,
                            "repeat": repeat,
                            "regime": regime,
                            "route": route,
                            "run": run,
                            "attempts": attempts,
                        }
                    )
                    write_jsonl(path, rows)
                    print(f"{repeat} {regime} {route} {run['status']}", flush=True)
        print(f"{len(rows)} residency observations in the checkpoint.")
    except Exception as exc:  # noqa: BLE001 - keep provider errors out of CLI logs
        parser.exit(
            1,
            f"Residency collection stopped ({type(exc).__name__}). Resume with the same output path.\n",
        )


if __name__ == "__main__":
    main()
