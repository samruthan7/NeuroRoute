"""Stage label-free inputs and owner-scoped evidence after protocol freeze."""

import asyncio
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import httpx

from backend.app.config import Settings
from backend.app.execution.guard import ProcessGuard
from backend.app.persistence.database import Database
from backend.app.persistence.graphs import content_hash
from benchmarks.runner.phase5a import API, ExecutionTask
from benchmarks.runner.phase5a_freeze import ablation_order, checked_protocol
from benchmarks.runner.phase5a_seal import canonical


def evidence_chunks(prompt: str) -> str:
    passage, separator, question = prompt.partition("\nQuestion:")
    spans = re.split(r"(?=\[D[1-5]\])", passage.strip())
    chunks = [span.strip() for span in spans if span.strip()]
    if (
        not separator
        or not question.strip()
        or len(chunks) != 5
        or any(
            not chunk.startswith(f"[D{index}] ") or len(chunk) > 200
            for index, chunk in enumerate(chunks, 1)
        )
    ):
        raise ValueError("Unsupported frozen evidence layout")
    return "".join(chunk.ljust(512) for chunk in chunks[:-1]) + chunks[-1]


async def existing_document(owner: UUID, source: str, content: str) -> str | None:
    database = Database(Settings())
    async with database.transaction(owner) as connection:
        records = await connection.execute(
            """SELECT id FROM neuroroute.evidence_documents
               WHERE owner_id = %s AND source = %s AND content_hash = %s ORDER BY id""",
            (owner, source, content_hash(content)),
        )
        rows = await records.fetchall()
    if len(rows) > 1:
        raise ValueError("Duplicate evidence identity")
    return str(rows[0]["id"]) if rows else None


def stage(directory: Path, api: httpx.Client, owner: UUID) -> Path:
    """Create the primary manifest only after all planned documents are available."""
    protocol_sha, protocol = checked_protocol(directory)
    manifest_path = directory / "run.json"
    with ProcessGuard(directory / ".stage-lock"):
        ablations_path = directory / "ablations.json"
        if manifest_path.exists() and ablations_path.exists():
            return manifest_path
        subprocess.run(
            [sys.executable, "-m", "benchmarks.runner.phase5a_project", str(directory)],
            check=True,
        )
        payload = (directory / "execution.jsonl").read_bytes()
        tasks = [
            ExecutionTask.model_validate_json(line) for line in payload.splitlines()
        ]
        evidence = {}
        for task in tasks:
            if task.category != "evidence_grounded":
                continue
            passage = evidence_chunks(task.prompt)
            source = f"phase5a-{protocol_sha[:20]}-{task.id}"
            with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                document_id = runner.run(existing_document(owner, source, passage))
            if document_id is None:
                response = api.post(
                    API + "/evidence",
                    json={"source": source, "content": passage},
                    timeout=95,
                )
                response.raise_for_status()
                detail = response.json()
                document_id = detail["document_id"]
                (directory / f"ingest-{task.id}.json").write_bytes(canonical(detail))
            evidence[task.id] = document_id
        shared = {
            "population": "test",
            "protocol_sha256": protocol_sha,
            "execution_tasks_sha256": sha256(payload).hexdigest(),
            "documents": evidence,
        }
        for path, wave, order in (
            (ablations_path, "ablations", ablation_order(tasks, protocol["order"])),
            (manifest_path, "primary", protocol["order"]),
        ):
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(canonical(dict(shared, wave=wave, order=order)))
            temporary.replace(path)
    return manifest_path
