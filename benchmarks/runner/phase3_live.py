"""Capture live Phase 3 evidence against the loopback backend and migrated database."""

import asyncio
import json
import sys
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import psycopg

from backend.app.config import Settings
from backend.app.persistence.database import Database
from ml.collect.pilot import checked, client_for


def events(response):
    assert response.status_code == 200
    return [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def capture() -> dict:
    with client_for("isolation-a") as owner, client_for("isolation-b") as other:
        owner.timeout = 105
        document = checked(
            owner.post(
                "/api/v1/evidence",
                json={
                    "source": "phase3-development.txt",
                    "content": "The research station call sign is ARROW. This is a development fixture.",
                },
            ),
            201,
        )
        payload = {
            "text": "What is the station call sign according to the evidence?",
            "document_id": document["document_id"],
            "budget": {"deadline_seconds": 90, "max_output_tokens": 48},
        }
        assert other.post("/api/v1/graphs/compile", json=payload).status_code == 404
        accepted = checked(
            owner.post(
                "/api/v1/graphs/execute",
                json=payload,
                headers={"Idempotency-Key": uuid4().hex},
            ),
            202,
        )
        graph_id = accepted["graph_id"]
        path = f"/api/v1/graphs/{graph_id}"
        trace = events(owner.get(path + "/events"))
        assert len(trace) > 2
        assert (
            events(
                owner.get(
                    path + "/events",
                    headers={"Last-Event-ID": str(trace[-2]["sequence"])},
                )
            )
            == trace[-1:]
        )
        assert other.get(path + "/events").status_code == 404
        assert trace[-1]["kind"] == "graph.completed"
        output = trace[-1]["payload"]["outputs"]["result"]
        assert (
            "ARROW" in output["answer"].upper()
            and output["citations"][0]["document_id"] == document["document_id"]
        )
        auth = [
            sha256(
                c.headers["Authorization"].removeprefix("Bearer ").encode()
            ).hexdigest()
            for c in (owner, other)
        ]
    isolation = asyncio.run(
        verify_isolation(auth, UUID(graph_id), UUID(document["document_id"])),
        loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None,
    )
    return {"ingestion": document, "events": trace, "isolation": isolation}


async def verify_isolation(auth, graph_id, document_id):
    db = Database(Settings())
    async with db.transaction() as conn:
        owners = []
        for token_hash in auth:
            rows = await conn.execute(
                "SELECT neuroroute.authenticate(%s) AS owner", (token_hash,)
            )
            owners.append((await rows.fetchone())["owner"])
        assert all(owners) and owners[0] != owners[1]
    queries = {
        "graphs": ("SELECT count(*) AS n FROM neuroroute.graphs WHERE id=%s", graph_id),
        "graph_events": (
            "SELECT count(*) AS n FROM neuroroute.graph_events WHERE graph_id=%s",
            graph_id,
        ),
        "evidence_documents": (
            "SELECT count(*) AS n FROM neuroroute.evidence_documents WHERE id=%s",
            document_id,
        ),
        "evidence_chunks": (
            "SELECT count(*) AS n FROM neuroroute.evidence_chunks WHERE document_id=%s",
            document_id,
        ),
    }
    counts = {}
    for label, context in zip(
        ("owner", "other", "missing"), (*owners, None), strict=True
    ):
        async with db.transaction(context) as conn:
            counts[label] = {}
            for table, (query, key) in queries.items():
                result = await conn.execute(query, (key,))
                counts[label][table] = (await result.fetchone())["n"]
    assert all(counts["owner"].values())
    assert not any(counts["other"].values()) and not any(counts["missing"].values())
    try:
        async with db.transaction() as conn:
            await conn.execute(
                "SELECT set_config('neuroroute.owner_id', 'invalid', true)"
            )
            await conn.execute(queries["graphs"][0], (graph_id,))
    except psycopg.errors.InvalidTextRepresentation:
        counts["invalid_owner_rejected"] = True
    else:
        raise AssertionError("invalid owner context did not fail closed")
    return counts


if __name__ == "__main__":
    result = capture()
    with Path("artifacts/phase3/v1/live-evidence.json").open(
        "x", encoding="utf-8"
    ) as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
