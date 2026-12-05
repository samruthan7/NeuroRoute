"""Verify retrieval fixture journals and summarize measured provider telemetry."""

import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path

ROOT = Path("artifacts/phase4/retrieval-v1")
RETAINED = ["analysis", "embed", "prompt", "retrieve"]


def summarize(record, case, panel):
    if "error_type" in record:
        return {"id": case["id"], "error_type": record["error_type"]}
    events = record["events"]
    expires = datetime.fromisoformat(events[0]["payload"]["expires"])
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert all(code == 404 for code in record["other_owner"].values())
    assert record["verification"]["status"] == "abstained"
    requests = [event for event in events if event["kind"] == "escalation.requested"]
    revisions = [event for event in events if event["kind"] == "graph.revised"]
    assert len(requests) == len(revisions) <= 1
    attempts = [
        event
        for event in events
        if event["kind"] in {"node.started", "verification.started"}
    ]
    assert len(attempts) <= case["max_attempts"]
    assert all(
        datetime.fromisoformat(event["created_at"]) < expires for event in attempts
    )
    if revisions:
        revision = revisions[0]
        assert revision["sequence"] == requests[0]["sequence"] + 1
        assert revision["payload"]["retained"] == RETAINED
        assert revision["payload"]["definition"]["parent_revision"] == 0
        for node in RETAINED:
            assert (
                sum(
                    event["node_id"] == node and event["kind"] == "node.started"
                    for event in events
                )
                == 1
            )
    verifications = [
        event["payload"]["findings"][0]
        for event in events
        if event["kind"] == "verification.completed"
    ]
    assert len(verifications) <= 2
    measurements = []
    for event in events:
        node = event["node_id"]
        if event["kind"] not in {"node.completed", "node.failed"} or node not in {
            "embed",
            "retrieve",
            "generate",
            "retry-embed",
            "retry-retrieve",
        }:
            continue
        payload = event["payload"]
        telemetry = payload["telemetry"]
        timing = (telemetry.get("attempts") or [{}])[0].get("timing", {})
        output = payload.get("output") or {}
        measurements.append(
            {
                "node": node,
                "status": payload["status"],
                "wall_ms": telemetry["wall_ms"],
                "model": timing.get("model"),
                "input_tokens": timing.get("input_tokens"),
                "output_tokens": timing.get("output_tokens"),
                "resident_before": timing.get("resident_before"),
                "resident_after": timing.get("resident_after"),
                "load_ms": timing["load_ns"] / 1e6
                if timing.get("load_ns") is not None
                else None,
                "answer": output.get("answer"),
                "chunks": [
                    {key: chunk[key] for key in ("chunk_id", "ordinal", "content_hash")}
                    for chunk in output.get("evidence", [])
                ],
            }
        )
    total_tokens = sum(
        row["output_tokens"] or 0 for row in measurements if row["node"] == "generate"
    )
    assert total_tokens <= panel["max_output_tokens"]
    if revisions:
        previous = {
            str(chunk) for chunk in requests[0]["payload"]["excluded_chunk_ids"]
        }
        for row in measurements:
            if row["node"] == "retry-retrieve":
                assert not previous.intersection(
                    chunk["chunk_id"] for chunk in row["chunks"]
                )
    final = record["verification"].get("result") or {}
    assert final.get("outputs") == {}
    decision = final.get("verification")
    if decision:
        assert decision["decision"]["reliability"] is None
    return {
        "id": case["id"],
        "wall_ms": record["wall_ms"],
        "attempts": len(attempts),
        "output_tokens": total_tokens,
        "verification_attempts": len(verifications),
        "final_commit_before_expiry": datetime.fromisoformat(events[-1]["created_at"])
        < expires,
        "measurements": measurements,
        "verification": verifications,
        "revisions": len(revisions),
        "rejections": [
            event["payload"]["reason"]
            for event in events
            if event["kind"] == "escalation.rejected"
        ],
    }


def main():
    frozen = (ROOT / "panel.json").read_bytes()
    panel = json.loads(frozen)
    live = [
        json.loads(line) for line in (ROOT / "live.jsonl").read_bytes().splitlines()
    ]
    digest = sha256(frozen).hexdigest()
    summaries = []
    retest_path = ROOT / "live-budget-retest.jsonl"
    retest = json.loads(retest_path.read_bytes()) if retest_path.exists() else None
    for case, record in zip(panel["cases"], live, strict=True):
        if retest and case["id"] == "attempt-budget-denial" and "error_type" in record:
            assert retest["id"] == record["id"]
            record = retest
        assert case["id"] == record["id"] and record["panel_sha256"] == digest
        summaries.append(summarize(record, case, panel))
    (ROOT / "verified-summary.json").write_bytes(
        (
            json.dumps({"panel_sha256": digest, "cases": summaries}, indent=2) + "\n"
        ).encode()
    )


if __name__ == "__main__":
    main()
