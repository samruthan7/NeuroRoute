"""Verify release manifests without inspecting benchmark records."""

import argparse
import re
from hashlib import file_digest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(directory: Path, entries: list[tuple[str, str]], count: int) -> None:
    if len(entries) != count or len({name for _, name in entries}) != count:
        raise SystemExit(f"Unexpected manifest count in {directory.name}")
    for digest, name in entries:
        if not re.fullmatch(r"[\w.-]+", name) or name in {".", ".."}:
            raise SystemExit("Invalid manifest member")
        with (directory / name).open("rb") as source:
            if file_digest(source, "sha256").hexdigest() != digest:
                raise SystemExit(f"Checksum mismatch in {directory.name}/{name}")
    print(f"{directory.name}: verified {count} checksums")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nli", action="store_true")
    args = parser.parse_args()
    for relative, count in (
        ("phase2b/models-v1", 14),
        ("phase5a/results-v1", 7),
        ("phase5a/ablation-recovery-v1", 6),
    ):
        directory = ROOT / "artifacts" / relative
        entries = [
            tuple(line.split(maxsplit=1))
            for line in (directory / "SHA256SUMS").read_text().splitlines()
        ]
        verify(directory, entries, count)
    if args.nli:
        import sys

        sys.path.insert(0, str(ROOT))
        from backend.app.execution.nli import CHECKSUMS, MODEL_DIR, readiness

        verify(
            ROOT / MODEL_DIR, [(digest, name) for name, digest in CHECKSUMS.items()], 3
        )
        if not readiness().available:
            raise SystemExit("CPU NLI runtime prerequisites are unavailable")


if __name__ == "__main__":
    main()
