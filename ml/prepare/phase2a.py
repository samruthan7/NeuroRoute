"""Build and validate the frozen, grouped Phase 2A dataset."""

import argparse
import json
import re
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from random import Random
from typing import Annotated, Any, Final, Literal

from pydantic import Field, model_validator

from backend.app.execution.runs import digest
from backend.app.schemas import Contract, SymbolicInput, Text
from ml.collect.pilot import normalized, write_jsonl
from ml.prepare.phase2a_tasks import FACTS, SEED, STRATA, make_task

VERSION: Final = "neuroroute-150-v1"
RUBRIC: Final = "phase2a-rubric-v1"
DATA = Path("benchmarks/datasets") / VERSION
MANIFEST = "manifest.json"
DEVELOPMENT = "development-tasks.jsonl"
HELD_OUT = "held-out-tasks.jsonl"
SPLITS = "split-assignments.jsonl"
Split = Literal["train", "validation", "test"]
Category = Literal[
    "arithmetic",
    "algebra",
    "logic",
    "structured",
    "factual",
    "classification",
    "instruction_following",
    "evidence_grounded",
    "multi_step",
]
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]+$")]
NUMBER = re.compile(r"[+-]?[0-9]+(?:[ ]*/[ ]*[0-9]+|\.[0-9]+)?")
CITED = re.compile(r"(.+?)\s*(\[d[1-5]\](?:\s*\[d[1-5]\])*)")
SPANS = re.compile(r"\[d[1-5]\]")


def number(value: str) -> Fraction | None:
    value = value.strip()
    if not NUMBER.fullmatch(value):
        return None
    try:
        return Fraction(value.replace(" ", ""))
    except (ValueError, ZeroDivisionError):
        return None


def citation(value: str) -> tuple[str, list[str]] | None:
    match = CITED.fullmatch(normalized(value))
    if match is None:
        return None
    return normalized(match[1]), SPANS.findall(match[2])


class Provenance(Contract):
    method: Slug
    seed: str | None = None
    source: str | None = None
    locator: str | None = None


class Task(Contract):
    id: Slug
    group: Slug
    stratum: Slug
    split: Split
    category: Category
    difficulty: Literal["easy", "medium", "difficult"]
    prompt: Text
    expected: Annotated[str, Field(min_length=1)]
    scorer: Literal["exact", "number", "citation"]
    symbolic: SymbolicInput | None
    provenance: Provenance

    @model_validator(mode="after")
    def valid_task(self) -> "Task":
        if self.group not in STRATA.get(self.stratum, ()) or not re.fullmatch(
            re.escape(self.group) + r"-0[1-5]", self.id
        ):
            raise ValueError("Invalid task family identity")
        if self.category == "factual":
            if self.group not in FACTS or self.provenance != Provenance(
                method="source-authored",
                source=FACTS[self.group][0],
                locator=self.group,
            ):
                raise ValueError("Incomplete factual provenance")
        elif self.provenance != Provenance(
            method=self.group, seed=f"{SEED}/{self.group}/{int(self.id[-2:]) - 1}"
        ):
            raise ValueError("Incomplete synthetic provenance")
        if self.scorer == "number" and number(self.expected) is None:
            raise ValueError("Invalid numeric key")
        if self.scorer == "citation":
            correct = citation(self.expected)
            document = self.prompt.split("\nQuestion:", maxsplit=1)[0].casefold()
            if not correct or any(span not in document for span in correct[1]):
                raise ValueError("Citation key references missing evidence")
        if not normalized(self.expected) or (self.category == "evidence_grounded") != (
            self.scorer == "citation"
        ):
            raise ValueError("Invalid answer or rubric")
        if self.symbolic is not None and (
            self.category not in {"arithmetic", "algebra"}
            or self.scorer != "number"
            or self.symbolic.operation not in {"arithmetic", "solve"}
        ):
            raise ValueError("Invalid symbolic eligibility")
        return self


def assign_groups() -> dict[str, Split]:
    rng = Random(SEED)
    assignments: dict[str, Split] = {}
    positions: tuple[Split, ...] = ("train", "train", "train", "validation", "test")
    for stratum, groups in STRATA.items():
        ordered = list(groups)
        rng.shuffle(ordered)
        if stratum == "knowledge":
            facts = [group for group in ordered if group in FACTS]
            ordered = facts + [group for group in ordered if group not in FACTS]
            ordered[1], ordered[3] = ordered[3], ordered[1]
            ordered[2], ordered[4] = ordered[4], ordered[2]
        if stratum == "algebra" and ordered[3] == "sequence":
            ordered[0], ordered[3] = ordered[3], ordered[0]
        for group, split in zip(ordered, positions, strict=True):
            assignments[group] = split
    return assignments


def make_dataset() -> list[Task]:
    split = assign_groups()
    return [
        Task.model_validate({**make_task(stratum, group, index), "split": split[group]})
        for stratum, groups in STRATA.items()
        for group in groups
        for index in range(5)
    ]


def select_development(tasks: list[Task]) -> list[str]:
    """Pick whole groups with broad coverage and symbolic development evidence."""
    coverage = {task.group: {task.stratum, task.category} for task in tasks}
    all_categories = set().union(*coverage.values())
    symbolic = {task.group for task in tasks if task.symbolic is not None}
    groups = {
        s: sorted({t.group for t in tasks if t.split == s})
        for s in ("train", "validation")
    }
    rng = Random(SEED)
    rng.shuffle(groups["train"])
    rng.shuffle(groups["validation"])
    for train in combinations(groups["train"], 7):
        for validation in combinations(groups["validation"], 3):
            selected = (*train, *validation)
            if (
                not symbolic.intersection(validation)
                or len(symbolic.intersection(selected)) < 3
            ):
                continue
            if set().union(*(coverage[group] for group in selected)) == all_categories:
                return sorted(task.id for task in tasks if task.group in selected)
    raise ValueError("No group-isolated 50-task sample could cover every category")


def check_tasks(tasks: list[Task]) -> None:
    expected_split = assign_groups()
    if Counter(task.split for task in tasks) != {
        "train": 90,
        "validation": 30,
        "test": 30,
    }:
        raise ValueError("Unexpected split sizes")
    if Counter(task.group for task in tasks) != {group: 5 for group in expected_split}:
        raise ValueError("Incorrect group counts")
    if len({task.id for task in tasks}) != len(tasks):
        raise ValueError("Duplicate task identifier")
    prompts: set[str] = set()
    sources: dict[str, str] = {}
    for task in tasks:
        if task.split != expected_split[task.group]:
            raise ValueError("Incorrect or overlapping split assignment")
        prompt = normalized(task.prompt)
        if prompt in prompts:
            raise ValueError("Duplicate normalized prompt")
        prompts.add(prompt)
        if (
            task.provenance.source
            and sources.setdefault(task.provenance.source, task.group) != task.group
        ):
            raise ValueError("A source belongs to more than one family")
        generated = Task.model_validate(
            {
                **make_task(task.stratum, task.group, int(task.id[-2:]) - 1),
                "split": task.split,
            }
        )
        if task != generated:
            raise ValueError("Task disagrees with frozen generator and rubric")


def read_rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def json_file(path: Path, value: object) -> None:
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode())


def checksum(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def assignment_rows(tasks: list[Task]) -> list[dict[str, Any]]:
    return [
        {
            "id": t.id,
            "group": t.group,
            "stratum": t.stratum,
            "split": t.split,
            "prompt_sha256": sha256(t.prompt.encode()).hexdigest(),
            "task_sha256": digest(t.model_dump(mode="json")),
        }
        for t in tasks
    ]


def build(root: Path = DATA) -> None:
    tasks = make_dataset()
    check_tasks(tasks)
    selection = select_development(tasks)
    root.mkdir(parents=True, exist_ok=True)
    if any(
        (root / name).exists() for name in (MANIFEST, DEVELOPMENT, HELD_OUT, SPLITS)
    ):
        raise FileExistsError(
            "Build into an empty output directory to preserve the frozen version"
        )
    for name, is_test in ((DEVELOPMENT, False), (HELD_OUT, True)):
        write_jsonl(
            root / name,
            [
                t.model_dump(mode="json")
                for t in tasks
                if (t.split == "test") == is_test
            ],
            newline="\r\n",
        )
    write_jsonl(root / SPLITS, assignment_rows(tasks), newline="\r\n")
    json_file(
        root / MANIFEST,
        {
            "dataset": VERSION,
            "rubric": RUBRIC,
            "seed": SEED,
            "split_protocol": "stratified-family-v1",
            "development_protocol": "grouped-50-v1",
            "development_ids": selection,
            "files_sha256": {
                name: checksum(root / name) for name in (DEVELOPMENT, HELD_OUT, SPLITS)
            },
        },
    )


def read_manifest(root: Path, *, include_test: bool) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    if (manifest["dataset"], manifest["rubric"], manifest["seed"]) != (
        VERSION,
        RUBRIC,
        SEED,
    ):
        raise ValueError("Invalid dataset, rubric or seed")
    for name in (
        (DEVELOPMENT, SPLITS, HELD_OUT) if include_test else (DEVELOPMENT, SPLITS)
    ):
        if manifest["files_sha256"][name] != checksum(root / name):
            raise ValueError(f"Checksum mismatch for {name}")
    return manifest


def load_development(
    root: Path = DATA, *, full: bool = False
) -> tuple[str, list[Task]]:
    manifest = read_manifest(root, include_test=False)
    tasks = [Task.model_validate(row) for row in read_rows(root / DEVELOPMENT)]
    ids = manifest["development_ids"]
    if (
        len(tasks) != 120
        or any(t.split == "test" for t in tasks)
        or len({t.id for t in tasks}) != 120
        or ids != select_development(tasks)
    ):
        raise ValueError("Invalid authorized sample")
    assignments = assign_groups()
    if any(t.split != assignments[t.group] for t in tasks):
        raise ValueError(
            "The development file contains a group outside its frozen split"
        )
    catalog = [row for row in read_rows(root / SPLITS) if row["split"] != "test"]
    if assignment_rows(tasks) != catalog:
        raise ValueError("Development tasks disagree with split assignments")
    if full:
        if Counter(t.split for t in tasks) != {"train": 90, "validation": 30}:
            raise ValueError("Unexpected frozen development split counts")
        return checksum(root / MANIFEST), tasks
    selected = set(ids)
    return checksum(root / MANIFEST), [t for t in tasks if t.id in selected]


def validate(root: Path = DATA) -> dict[str, Any]:
    read_manifest(root, include_test=True)
    dev = [Task.model_validate(row) for row in read_rows(root / DEVELOPMENT)]
    held = [Task.model_validate(row) for row in read_rows(root / HELD_OUT)]
    if any(t.split != "test" for t in held):
        raise ValueError("Invalid held-out file")
    frozen = make_dataset()
    tasks_by_id = {t.id: t for t in dev + held}
    check_tasks(dev + held)
    if frozen != [tasks_by_id[t.id] for t in frozen] or read_rows(
        root / SPLITS
    ) != assignment_rows(frozen):
        raise ValueError("Frozen task or assignment mismatch")
    manifest_hash, selection = load_development(root)
    return {
        "dataset": VERSION,
        "manifest_sha256": manifest_hash,
        "valid": True,
        "tasks": len(frozen),
        "groups": len({t.group for t in frozen}),
        "splits": dict(Counter(t.split for t in frozen)),
        "development_gate": dict(Counter(t.split for t in selection)),
        "categories": dict(Counter(t.category for t in frozen)),
        "difficulty": dict(Counter(t.difficulty for t in frozen)),
        "by_split_category": {
            split: dict(Counter(t.category for t in frozen if t.split == split))
            for split in ("train", "validation", "test")
        },
        "symbolic_eligible_by_split": dict(
            Counter(t.split for t in frozen if t.symbolic)
        ),
        "symbolic_eligible_at_gate": sum(t.symbolic is not None for t in selection),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("build", "validate"))
    parser.add_argument("--root", type=Path, default=DATA)
    args = parser.parse_args()
    if args.action == "build":
        build(args.root)
    print(json.dumps(validate(args.root), indent=2))


if __name__ == "__main__":
    main()
