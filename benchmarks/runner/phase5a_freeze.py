"""Validate the sealed prerequisite for the held-out execution path."""

import json
import re
from hashlib import sha256
from pathlib import Path
from random import Random

FROZEN_NAME = "protocol.json"
CHECKSUM_NAME = "PROTOCOL_SHA256"
HEX = re.compile(r"[0-9a-f]{64}")


def checked_protocol(directory: Path) -> tuple[str, dict]:
    raw = (directory / FROZEN_NAME).read_bytes()
    digest = sha256(raw).hexdigest()
    if (directory / CHECKSUM_NAME).read_text(encoding="ascii").strip() != digest:
        raise ValueError("Protocol checksum mismatch")
    seal = json.loads(raw)
    if (
        seal.get("version") != "phase5a-protocol-v1"
        or seal.get("primary_comparison") != ["D", "B"]
        or seal.get("critical_preflight_passed") is not True
    ):
        raise ValueError("The held-out protocol is not ready")
    hashes = seal.get("source_sha256", {})
    if not hashes or not all(
        Path(name).is_file()
        and HEX.fullmatch(expected)
        and sha256(Path(name).read_bytes()).hexdigest() == expected
        for name, expected in hashes.items()
    ):
        raise ValueError("A protocol source is missing or no longer matches")
    return digest, seal


def check_test_manifest(manifest_path: Path, manifest: dict) -> None:
    digest, seal = checked_protocol(manifest_path.parent)
    if manifest.get("protocol_sha256") != digest or manifest.get("order") != seal.get(
        "order"
    ):
        raise ValueError("Run order differs from the sealed protocol")
    order = manifest["order"]
    if (
        len(order) != 150
        or len({(slot["task"], slot["policy"]) for slot in order}) != 150
        or {slot["policy"] for slot in order} != set("ABCDE")
    ):
        raise ValueError("Expected exactly 150 primary policy submissions")
    for policy in "ABCDE":
        if {slot["task"] for slot in order if slot["policy"] == policy} != set(
            seal["test_ids"]
        ):
            raise ValueError("Primary arms must use the same sealed task population")


def ablation_order(tasks, primary: list[dict]) -> list[dict]:
    """Apply the frozen eligibility rules to the projected, label-free inputs."""
    by_id = {task.id: task for task in tasks}
    order = []
    for index, entry in enumerate(primary[::5]):
        task = by_id[entry["task"]]
        evidence = task.category == "evidence_grounded"
        policies = []
        for policy in "FGHIJ"[index % 5 :] + "FGHIJ"[: index % 5]:
            eligible = {
                "F": True,
                "G": evidence or task.symbolic is None,
                "H": evidence,
                "I": task.symbolic is not None,
                "J": evidence or task.symbolic is None,
            }
            if eligible[policy]:
                policies.append({"task": task.id, "policy": policy})
        order.extend(policies)
    return order


def primary_order(test_ids: list[str], seed: int = 20261201) -> list[dict]:
    if len(test_ids) != 30 or len(set(test_ids)) != 30:
        raise ValueError("Expected 30 distinct held-out assignments")
    tasks = sorted(test_ids)
    Random(seed).shuffle(tasks)
    return [
        {"task": task, "policy": "ABCDE"[(index + rotation) % 5]}
        for index, task in enumerate(tasks)
        for rotation in range(5)
    ]
