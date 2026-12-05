"""Project frozen corpus records onto the execution-only schema."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from benchmarks.runner.phase5a import ExecutionTask
from benchmarks.runner.phase5a_freeze import checked_protocol
from ml.prepare.phase2a import DATA, DEVELOPMENT, HELD_OUT, read_manifest, validate


def project(root: Path = DATA, *, protocol_directory: Path | None = None) -> bytes:
    held_out = protocol_directory is not None
    if held_out:
        _, seal = checked_protocol(protocol_directory)
    manifest = read_manifest(root, include_test=held_out)
    name = HELD_OUT if held_out else DEVELOPMENT
    payload = (root / name).read_bytes()
    if sha256(payload).hexdigest() != manifest["files_sha256"][name]:
        raise ValueError("Execution projection source changed")
    output = []
    projected_ids = set()
    for line in payload.splitlines():
        row = json.loads(line)
        if (row["split"] == "test") != held_out:
            raise ValueError("Unexpected execution projection split")
        task = ExecutionTask.model_validate(
            {key: row[key] for key in ("id", "prompt", "symbolic", "category")}
        )
        output.append(task.model_dump_json())
        projected_ids.add(task.id)
    if held_out and projected_ids != set(seal["test_ids"]):
        raise ValueError("Projection differs from the sealed population")
    return ("\n".join(output) + "\n").encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("protocol_directory", type=Path)
    args = parser.parse_args()
    directory = args.protocol_directory
    checked_protocol(directory)
    integrity = validate()
    payload = project(protocol_directory=directory)
    for name, data in (
        ("execution.jsonl", payload),
        (
            "dataset-integrity.json",
            (json.dumps(integrity, sort_keys=True) + "\n").encode(),
        ),
    ):
        target = directory / name
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)


if __name__ == "__main__":
    main()
