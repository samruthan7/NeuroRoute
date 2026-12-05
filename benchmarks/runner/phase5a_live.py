"""Run the sealed Phase 5A waves through a single loopback evaluator."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import httpx

from backend.app.config import Settings
from backend.app.persistence.database import Database
from benchmarks.runner.phase5a import API, run
from benchmarks.runner.phase5a_freeze import checked_protocol
from benchmarks.runner.phase5a_resources import monitor
from benchmarks.runner.phase5a_seal import provider_identity, seal
from benchmarks.runner.phase5a_stage import stage
from ml.collect.pilot import client_for


def auth_status() -> dict[str, dict]:
    statuses = {}
    for name in ("isolation-a", "isolation-b", "pilot"):
        with client_for(name) as api:
            response = api.get(API + "/routing/policies")
            response.raise_for_status()
            statuses[name] = next(
                item for item in response.json() if item["mode"] == "learned"
            )
    return statuses


def verified_authorization(experimental: bool) -> dict[str, dict]:
    statuses = auth_status()
    if {name for name, item in statuses.items() if item["authorized"]} != (
        {"isolation-a"} if experimental else set()
    ):
        raise ValueError("Unexpected learned policy authorization")
    if experimental and not statuses["isolation-a"]["available"]:
        raise ValueError("The frozen learned predictor is unavailable")
    return statuses


@contextmanager
def backend(environment: dict):
    with httpx.Client(trust_env=False, timeout=1) as api:
        try:
            api.get("http://127.0.0.1:8000/healthz")
        except (httpx.ConnectError, httpx.ConnectTimeout):
            pass
        else:
            raise RuntimeError("The loopback evaluation port is already in use")
    with subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import logging; from backend.app.main import main; "
                "logging.getLogger('neuroroute').setLevel(logging.WARNING); main()"
            ),
        ],
        env=environment,
    ) as process:
        try:
            with httpx.Client(trust_env=False, timeout=1) as api:
                for _ in range(40):
                    if process.poll() is not None:
                        raise RuntimeError(
                            "The evaluation backend exited during startup"
                        )
                    try:
                        api.get("http://127.0.0.1:8000/healthz").raise_for_status()
                        break
                    except httpx.TransportError:
                        time.sleep(0.25)
                else:
                    raise RuntimeError("The evaluation backend did not start")
            yield
        finally:
            process.terminate()


def execute(directory: Path) -> None:
    _, protocol = checked_protocol(directory)
    settings = Settings()
    digests, version = provider_identity(settings)
    if (
        digests != protocol["model_digests"]
        or version != protocol["ollama_version"]
        or any(
            getattr(settings, name) != expected
            for name, expected in protocol["settings"].items()
        )
    ):
        raise ValueError("The live model identity or decoding configuration changed")

    environment = dict(os.environ, ROUTING_EXPERIMENTAL_OWNERS="[]")
    token = Path(".runtime/isolation-a.token").read_text(encoding="utf-8").strip()
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        owner = runner.run(Database(settings).authenticate(token))
    if owner is None:
        raise ValueError("Evaluation owner authentication failed")
    with backend(environment):
        before = verified_authorization(False)
    experimental = dict(
        environment, ROUTING_EXPERIMENTAL_OWNERS=json.dumps([str(owner)])
    )
    session = uuid4().hex
    during = None
    try:
        with backend(experimental):
            during = verified_authorization(True)
            with client_for("isolation-a") as api:
                manifest = stage(directory, api, owner)
                with monitor(directory / f"resources-{session}.jsonl"):
                    tasks = directory / "execution.jsonl"
                    run(api, manifest, tasks, directory / "outcomes.sqlite")
                    run(
                        api,
                        directory / "ablations.json",
                        tasks,
                        directory / "ablations.sqlite",
                    )
    finally:
        with backend(environment):
            after = verified_authorization(False)
        (directory / f"authorization-{session}.json").write_text(
            json.dumps(
                {"before": before, "during": during, "after": after},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seal-with", type=Path)
    args = parser.parse_args()
    if args.seal_with:
        print(seal(args.directory, args.seal_with))
    else:
        execute(args.directory)


if __name__ == "__main__":
    main()
