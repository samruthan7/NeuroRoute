import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx

from backend.app.config import Settings
from ml.evaluate import phase4_paired as frozen

OUT = frozen.ROOT.with_name("paired-comparison-v2")
PRINCIPALS = ("isolation-a", "isolation-b", "pilot")
OWNER = "e1d51051-2d5a-4e61-bcdc-40d0848a184c"
KEY = "ROUTING_EXPERIMENTAL_OWNERS"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def originals():
    return {
        name: digest(frozen.ROOT / name)
        for expected, name in (
            line.split()
            for line in (frozen.ROOT / "SHA256SUMS").read_text().splitlines()
        )
        if check(digest(frozen.ROOT / name) == expected)
    }


def check(condition):
    if not condition:
        raise ValueError("Evaluation invariant failed")
    return True


def client(principal):
    token = Path(f".runtime/{principal}.token").read_text().strip()
    return httpx.Client(
        timeout=140, trust_env=False, headers={"Authorization": f"Bearer {token}"}
    )


@contextmanager
def backend(environment):
    with httpx.Client(timeout=1, trust_env=False) as probe:
        try:
            probe.get(frozen.PORT + "/routing/policies")
        except (httpx.ConnectError, httpx.ConnectTimeout):
            pass
        else:
            raise RuntimeError("Backend port occupied")
        process = subprocess.Popen(
            [sys.executable, "-m", "backend.app.main"],
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            for _ in range(120):
                check(process.poll() is None)
                try:
                    if probe.get(frozen.PORT + "/routing/policies").status_code in (
                        401,
                        403,
                    ):
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            else:
                raise TimeoutError("Backend startup")
            yield
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=15)


def probe_authorization(allow_a):
    outcomes = {}
    for principal in PRINCIPALS:
        with client(principal) as api:
            policy = api.get(frozen.PORT + "/routing/policies")
            check(policy.status_code == 200)
            response = api.post(
                frozen.PORT + "/routing/preview",
                json={"text": "Development authorization probe.", "mode": "learned"},
            )
            default = api.post(
                frozen.PORT + "/routing/preview",
                json={"text": "Development authorization probe."},
            )
            outcomes[principal] = {
                "authenticated": policy.status_code,
                "learned_preview": response.status_code,
                "default_preview": default.status_code,
            }
            expected = 200 if allow_a and principal == "isolation-a" else 403
            check(response.status_code == expected and default.status_code == 200)
    return outcomes


def execute():
    original = originals()
    manifest_path = frozen.ROOT / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    check(digest(Path(frozen.__file__)) == manifest["runner_sha256"])
    check(digest(frozen.DEV) == manifest["development_sha256"])
    config = Settings()
    check(not config.routing_experimental_owners)
    check(config.model_dump(include=set(manifest["settings"])) == manifest["settings"])
    check(frozen.BUDGET == manifest["budget"])
    documents = json.loads((frozen.ROOT / "document-ingest.json").read_bytes())
    tasks = {task["id"]: task for task in manifest["tasks"]}
    evidence_tasks = {
        key for key, task in tasks.items() if task["category"] == "evidence_grounded"
    }
    check(set(documents) == evidence_tasks)
    original_rows = [
        json.loads(row)
        for row in (frozen.ROOT / "live.jsonl").read_bytes().splitlines()
    ]
    for policy in ("C", "D"):
        check(
            {
                row["task"]: row["request"]["document_id"]
                for row in original_rows
                if row["policy"] == policy and row["task"] in evidence_tasks
            }
            == {task: documents[task]["document_id"] for task in evidence_tasks}
        )
    environment = os.environ.copy()
    with backend(environment):
        baseline = probe_authorization(False)
    print("Baseline authorization verified", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    audit = {
        "original_sha256": original,
        "before": baseline,
        "evidence_tasks": sorted(evidence_tasks),
        "process_scoped_owner": "isolation-a",
        "separate_wave": True,
    }
    try:
        with backend({**environment, KEY: json.dumps([OWNER])}):
            audit["during"] = probe_authorization(True)
            print("Temporary authorization verified", flush=True)
            with (
                (OUT / "learned-live.jsonl").open("x", encoding="utf-8") as stream,
                client("isolation-a") as api,
            ):
                for item in manifest["order"]:
                    if item["policy"] != "E":
                        continue
                    row = dict(item)
                    row["started_at_utc"] = datetime.now(UTC).isoformat()
                    try:
                        frozen.run_one(
                            api,
                            tasks[item["task"]],
                            "E",
                            documents,
                            f"phase4-gate19-{original['manifest.json'][:12]}-{item['task']}",
                            row,
                        )
                    except Exception as exc:  # noqa: BLE001 - record exception type only
                        row.update(status="failed", error_type=type(exc).__name__)
                    row["finished_at_utc"] = datetime.now(UTC).isoformat()
                    stream.write(json.dumps(row) + "\n")
                    stream.flush()
                    print(item["task"], row["status"], flush=True)
    finally:
        with backend(environment):
            audit["after"] = probe_authorization(False)
        check(not Settings().routing_experimental_owners)
        check(originals() == original)
        (OUT / "authorization.json").write_bytes(
            (json.dumps(audit, indent=2) + "\n").encode()
        )
        print("Original authorization and checksums verified", flush=True)


if __name__ == "__main__":
    try:
        execute()
    except Exception as exc:  # noqa: BLE001 - record exception type only
        print("Learned evaluation:", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1) from None
