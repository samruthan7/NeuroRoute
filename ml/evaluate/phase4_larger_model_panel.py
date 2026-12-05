"""Run the predefined Phase 4 larger-model panel once through the local graph API."""

import json
import sys
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep

import httpx

ROOT = Path("artifacts/phase4/larger-model-v1")
ORIGIN = "http://127.0.0.1:8000/api/v1/graphs"
TERMINAL = {"completed", "abstained", "timed_out", "failed", "cancelled"}


def headers(owner):
    return {
        "Authorization": "Bearer "
        + Path(f".runtime/isolation-{owner}.token").read_text().strip()
    }


def run_case(client, case, fingerprint, seconds):
    started = monotonic()
    total = case["initial_output_tokens"] + case["reserved_output_tokens"]
    payload = {
        "text": case["text"],
        "verify_answer": True,
        "required_json_fields": case["fields"],
        "escalation_output_tokens": case["reserved_output_tokens"],
        "max_attempts": case["max_attempts"],
        "budget": {"deadline_seconds": seconds, "max_output_tokens": total},
    }
    auth = headers("a")
    submitted = client.post(
        f"{ORIGIN}/execute",
        headers=auth
        | {"Idempotency-Key": f"larger-model-{fingerprint[:20]}-{case['id']}"},
        json=payload,
    )
    result = {"id": case["id"], "submission_status": submitted.status_code}
    if submitted.status_code != 202:
        return result | {"error": submitted.json().get("error")}
    graph_id = submitted.json()["graph_id"]
    path = f"{ORIGIN}/{graph_id}"
    snapshot = {}
    while monotonic() - started < seconds + 6:
        response = client.get(f"{path}/verification", headers=auth)
        response.raise_for_status()
        snapshot = response.json()
        if snapshot["status"] in TERMINAL:
            break
        sleep(0.7)
    result |= {
        "graph_id": graph_id,
        "client_wall_ms": (monotonic() - started) * 1000,
        "verification": snapshot,
        "other_owner_status": client.get(
            f"{path}/verification", headers=headers("b")
        ).status_code,
    }
    if snapshot.get("status") in TERMINAL:
        response = client.get(f"{path}/nodes", headers=auth)
        response.raise_for_status()
        result["nodes"] = response.json()["node_events"]
        result["initial_graph"] = client.get(path, headers=auth).json()["definition"]
    return result


def main():
    raw = (ROOT / "panel.json").read_bytes()
    panel = json.loads(raw)
    output = ROOT / "live.json"
    fingerprint = sha256(raw).hexdigest()
    with (
        output.open("x", encoding="utf-8") as stream,
        httpx.Client(trust_env=False, timeout=35) as client,
    ):
        results = []
        for case in panel["cases"]:
            try:
                result = run_case(client, case, fingerprint, panel["deadline_seconds"])
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                result = {"id": case["id"], "error_type": type(exc).__name__}
            results.append(result)
            snapshot = result.get("verification", {})
            print(
                case["id"],
                result.get("submission_status"),
                snapshot.get("status"),
                flush=True,
            )
        json.dump({"panel_sha256": fingerprint, "cases": results}, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - avoid printing connection or auth details
        print(f"Panel failed: {type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
