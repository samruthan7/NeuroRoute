"""Build a frontend-only deployment export from the current reviewed worktree."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from release_scan import indicators, needles

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {
    "frontend/next.config.ts",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/postcss.config.mjs",
    "frontend/tsconfig.json",
    "frontend/instrumentation.ts",
}
AGGREGATES = {
    "artifacts/phase5a/results-v1/summary.json",
    "artifacts/phase5a/ablation-recovery-v1/summary.json",
}
ASSET_PREFIXES = ("frontend/app/", "frontend/components/", "frontend/lib/")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="frontend-deployment")
    args = parser.parse_args()
    if not args.name.replace("-", "").isalnum():
        parser.error("Use letters, digits and dashes in the export name.")
    files = set(
        subprocess.check_output(
            [
                "git",
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "frontend",
            ],
            cwd=ROOT,
            text=True,
        ).splitlines()
    )
    selected = (
        CONFIG
        | AGGREGATES
        | {
            name
            for name in files
            if name.startswith(ASSET_PREFIXES)
            and Path(name).suffix in {".ts", ".tsx", ".css"}
        }
    )
    protected = needles()
    for path in (ROOT / ".runtime").glob("*.token"):
        value = path.read_bytes().strip()
        if len(value) >= 8:
            protected.append(value)
    files_to_write = {}
    for name in sorted(selected):
        path = ROOT / name
        if path.resolve() != path or not path.is_file():
            raise SystemExit(f"Unexpected export input {name}")
        data = path.read_bytes()
        if indicators(data, protected):
            raise SystemExit(f"Credential indicator in {name}")
        if name in AGGREGATES:
            reference = subprocess.check_output(
                ["git", "show", f"37b5470876a54c9b82bb3df4c83cb44f251ed9cc:{name}"],
                cwd=ROOT,
            )
            if json.loads(data) != json.loads(reference):
                raise SystemExit(f"Aggregate differs from approved checkpoint {name}")
        files_to_write[name] = data
    files_to_write["LICENSE"] = (ROOT / "LICENSE").read_bytes()
    runtime = ROOT / ".runtime"
    target = runtime / f"{args.name}.zip"
    with ZipFile(target, "x", compression=ZIP_DEFLATED) as archive:
        for name, data in files_to_write.items():
            archive.writestr(name, data)
    with ZipFile(target) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != set(
            files_to_write
        ):
            raise SystemExit("Export integrity check failed")
    print(f"{target.name}: {len(files_to_write)} allowlisted inputs")
    print(f"SHA-256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
