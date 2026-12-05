"""Report credential and private-data indicators by path, without printing values."""

import argparse
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

PATTERNS = {
    "private key": re.compile(
        rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"
    ),
    "provider token": re.compile(
        rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,}|sbp_[A-Fa-f0-9]{36,}|sk-(?:proj-)?[A-Za-z0-9_-]{32,})\b"
    ),
    "authorization literal": re.compile(rb"(?i)\bbearer [A-Za-z0-9_-]{43}\b"),
}
DSN = re.compile(rb"postgres(?:ql)?://([^\s:/]+):([^\s/@]+)@([^\s/]+)", re.IGNORECASE)
PLACEHOLDERS = {
    "fixture",
    "fakeonly123",
    "replace_me",
    "password",
    "secret",
    "pass",
    "p",
    "pw",
}
RESTRICTED = re.compile(
    r"held.out|answer.key|scor(?:e|ing).*input|raw.*journal|live.*\.jsonl$",
    re.IGNORECASE,
)
EXCLUDED = re.compile(
    r"(^|/)(\.runtime|\.next|node_modules|\.venv)(/|$)|\.token$|(^|/)\.env(\.|$)"
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def needles() -> list[bytes]:
    from dotenv import dotenv_values

    values = [
        Path(f".runtime/{name}.token").read_bytes().strip()
        for name in ("pilot", "isolation-a", "isolation-b")
    ]
    for filename in (".env", ".env.runtime"):
        for key, value in dotenv_values(filename).items():
            if not value or not re.search(
                "url|key|password|secret|token", key, re.IGNORECASE
            ):
                continue
            if value.startswith("postgresql://"):
                values.append(value.encode())
                if password := urlsplit(value).password:
                    values.append(unquote(password).encode())
            elif not value.startswith(("http://localhost", "http://127.0.0.1")):
                values.append(value.encode())
    return [value for value in values if len(value) >= 8]


def indicators(contents: bytes, exact: list[bytes]) -> set[str]:
    hits = {
        kind for kind, expression in PATTERNS.items() if expression.search(contents)
    }
    for match in DSN.finditer(contents):
        if match[1].lower() == b"admin" and match[3].lower() == b"db":
            continue  # Legacy inert fixture uses the unqualified test hostname.
        value = match[2].decode(errors="replace").lower()
        if value not in PLACEHOLDERS and not any(char in value for char in "{}$<>"):
            hits.add("database credential candidate")
    if any(value in contents for value in exact):
        hits.add("exact protected value")
    return hits


def history():
    entries = git("rev-list", "--objects", "--all").splitlines()
    with subprocess.Popen(
        ["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        assert process.stdin and process.stdout
        for entry in entries:
            oid, _, filename = entry.partition(b" ")
            process.stdin.write(oid + b"\n")
            process.stdin.flush()
            _, kind, size = process.stdout.readline().split()
            data = process.stdout.read(int(size))
            process.stdout.read(1)
            if kind == b"blob":
                yield filename.decode(errors="replace"), data
        process.stdin.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--protected", action="store_true")
    args = parser.parse_args()
    exact = needles() if args.protected else []
    paths = sorted(
        set(
            git("ls-files", "--cached", "--others", "--exclude-standard", "-z")
            .decode()
            .strip("\0")
            .split("\0")
        )
    )
    current = {}
    history_hits = set()
    for path in paths:
        if EXCLUDED.search(path) and not path.endswith(".example"):
            current[path] = {"excluded tracked path"}
        if hits := indicators(Path(path).read_bytes(), exact):
            current.setdefault(path, set()).update(hits)
    for path, data in history() if args.history else ():
        hits = indicators(data, exact)
        if EXCLUDED.search(path) and not path.endswith(".example"):
            hits.add("historical excluded path")
        if hits:
            history_hits.add((path, ", ".join(sorted(hits))))
    print(f"Scanned {len(paths)} tracked paths")
    for path, kinds in sorted(current.items()):
        print(f"Current candidate {path}: {', '.join(sorted(kinds))}")
    for path, kinds in sorted(history_hits):
        print(f"Historical candidate {path}: {kinds}")
    bundles = list(Path("frontend/.next/static").rglob("*"))
    bundle_hits = sum(
        bool(indicators(path.read_bytes(), exact)) for path in bundles if path.is_file()
    )
    if bundles:
        print(f"Static bundle credential candidate count: {bundle_hits}")
    if args.history:
        for path in paths:
            if RESTRICTED.search(path) and path.startswith(
                ("artifacts/", "benchmarks/")
            ):
                print(f"Publication review path {path}")
    raise SystemExit(1 if current or history_hits or bundle_hits else 0)


if __name__ == "__main__":
    main()
