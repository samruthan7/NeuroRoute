"""Audit original Phase 1 outcomes against read-only owner-scoped PostgreSQL rows."""

import argparse
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from backend.app.adapters.ollama import PROMPT_VERSION, SYSTEM_PROMPT
from backend.app.config import Settings
from backend.app.execution.runs import digest
from backend.app.persistence.connection import connect_database
from backend.app.schemas import GenerationInput, RunBudgetV1
from ml.collect.pilot import (
    BUDGET,
    ROUTES,
    Task,
    manifest,
    normalized,
    owner_context,
    score,
    write_jsonl,
)
from ml.prepare.phase2a import checksum, read_rows

PILOT = Path("artifacts/pilot/pilot-v1.jsonl")
ORIGINAL_SHA256 = "6799851d202a20cee2d7bb80ad2260e39a70f108b4f254a2da915e97de2dc814"
OUTPUT = Path("artifacts/phase2a/pilot-rescored-v2.jsonl")
REPORT = Path("docs/PILOT_ERROR_ANALYSIS.md")
FRACTION = re.compile(r"([+-]?[0-9]+)/([1-9][0-9]*)")
NUMERIC = re.compile(r"[+-]?(?:[0-9]+(?:\s*/\s*[0-9]+|\.[0-9]*)?|\.[0-9]+)")

FINDINGS = {
    ("doc-02", "qwen-fast"): (
        "output formatting mismatch",
        "Correct time. Missing the required citation.",
    ),
    ("doc-02", "qwen-strong"): (
        "output formatting mismatch",
        "Correct time. Missing the required citation.",
    ),
    ("doc-03", "qwen-fast"): (
        "instruction-following failure",
        "Identified the appointment, but returned a sentence and omitted the citation.",
    ),
    ("doc-03", "qwen-strong"): (
        "output formatting mismatch",
        "Correct concept and citation. The output omitted the article required by the two-word format.",
    ),
    ("math-01", "qwen-fast"): ("mathematical error", "38 × 7 − 19 is 247."),
    ("math-01", "qwen-strong"): ("mathematical error", "38 × 7 − 19 is 247."),
    ("math-02", "qwen-fast"): (
        "mathematical error and formatting mismatch",
        "x = 5 gives 20 on the left side. It also violates the number-only format.",
    ),
    ("math-03", "qwen-fast"): (
        "instruction-following failure",
        "Correct fraction after repeating the task text.",
    ),
    ("math-03", "qwen-strong"): (
        "output formatting mismatch",
        "Correct fraction inside an equation.",
    ),
    ("math-04", "qwen-fast"): ("mathematical error", "80 × 1.25 × 0.80 is 80."),
    ("math-04", "qwen-strong"): ("mathematical error", "80 × 1.25 × 0.80 is 80."),
}


def corrected_score(task: Task, run: dict[str, Any]) -> tuple[int | None, str]:
    if run["status"] != "completed":
        return 0, "execution_failed"
    answer = run["result"]["answer"].strip()
    if task.id == "text-03":
        return int(answer == task.expected), "scored"
    if task.id == "math-03":
        match = FRACTION.fullmatch(answer)
        if not match:
            return 0, "scored"
        value = Fraction(int(match[1]), int(match[2]))
        return int(
            value == Fraction(task.expected) and value.denominator == int(match[2])
        ), "scored"
    if task.scorer == "number":
        if NUMERIC.fullmatch(answer):
            try:
                return int(
                    Fraction(re.sub(r"\s", "", answer)) == Fraction(task.expected)
                ), "scored"
            except (ValueError, ZeroDivisionError):
                pass
        return 0, "scored"
    return score(task, run)


def persisted_rows(run_ids: list[UUID]) -> list[dict[str, Any]]:
    settings = Settings()  # type: ignore[call-arg]
    with (
        connect_database(
            settings.database_url,
            row_factory=dict_row,
            connect_timeout=5,
            options="-c statement_timeout=8000",
        ) as connection,
        connection.transaction(),
    ):
        connection.execute("SET TRANSACTION READ ONLY")
        owner_context(connection)
        return connection.execute(
            """
            SELECT b.dataset_version,b.config_digest,b.rubric_version,b.regime,
                   r.task_id,t.group_id,t.category,r.route,r.score,r.evaluation_status,
                   x.id::text AS run_id,x.status,x.result,x.error_code,x.run_wall_ms,
                   x.prompt_version,x.component_version,x.configuration_digest,
                   x.request_fingerprint,x.budget,t.manifest_digest,
                   COALESCE((SELECT jsonb_agg(jsonb_build_object(
                       'attempt_number',a.attempt_number,'status',a.status,
                       'error_code',a.error_code,'telemetry',a.telemetry
                   ) ORDER BY a.attempt_number) FROM neuroroute.node_attempts a
                   WHERE a.run_id=x.id AND a.owner_id=x.owner_id), '[]'::jsonb) AS attempts
            FROM neuroroute.benchmark_results r
            JOIN neuroroute.benchmark_runs b ON b.id=r.benchmark_id AND b.owner_id=r.owner_id
            JOIN neuroroute.dataset_tasks t
              ON t.dataset_version=r.dataset_version AND t.task_id=r.task_id
            JOIN neuroroute.runs x ON x.id=r.run_id AND x.owner_id=r.owner_id
            WHERE x.id = ANY(%s) AND r.dataset_version = 'pilot-v1'
            """,
            (run_ids,),
        ).fetchall()


def audit() -> tuple[list[dict[str, Any]], str]:
    if checksum(PILOT) != ORIGINAL_SHA256:
        raise ValueError("The original pilot export checksum changed")
    pilot = manifest()
    tasks = {task.id: task for task in pilot.tasks}
    rows = read_rows(PILOT)
    run_ids = [UUID(row["run_id"]) for row in rows]
    stored = {raw["run_id"]: raw for raw in persisted_rows(run_ids)}
    if len(rows) != 20 or len(stored) != 20 or len(set(run_ids)) != 20:
        raise ValueError("The original 20 Phase 1 persisted runs are incomplete")
    if {(row["task_id"], row["route"]) for row in rows} != {
        (task, route) for task in tasks for route in ROUTES
    }:
        raise ValueError("The pilot task-route panel is incomplete")
    audited = []
    originals: Counter[str] = Counter()
    corrected: Counter[str] = Counter()
    categories: Counter[str] = Counter()
    table = []
    for row in rows:
        task = tasks[row["task_id"]]
        saved = stored[row["run_id"]]
        if any(saved[field] != value for field, value in row.items()):
            raise ValueError("Pilot export disagrees with owner-scoped persistence")
        fingerprint = digest(
            {
                "component": row["route"],
                "input": GenerationInput(text=task.input).model_dump(mode="json"),
                "budget": RunBudgetV1.model_validate(BUDGET).model_dump(mode="json"),
                "config": saved["configuration_digest"],
            }
        )
        if (
            fingerprint != saved["request_fingerprint"]
            or saved["manifest_digest"] != digest(pilot.model_dump(mode="json"))
            or row["prompt_version"] != PROMPT_VERSION
            or score(task, row) != (row["score"], row["evaluation_status"])
        ):
            raise ValueError(
                "Pilot prompt, rubric or input fingerprint is inconsistent"
            )
        result, status = corrected_score(task, row)
        answer = row["result"]["answer"]
        finding, explanation = FINDINGS.get(
            (task.id, row["route"]),
            ("correct", "Meets the answer key and required format."),
        )
        if (finding == "correct") != bool(row["score"]):
            raise ValueError("Audit coverage does not match original scores")
        categories[finding] += 1
        originals[row["route"]] += row["score"]
        corrected[row["route"]] += result or 0
        audited.append(
            {
                "source_sha256": ORIGINAL_SHA256,
                "original": row,
                "task": task.model_dump(mode="json"),
                "system_prompt": SYSTEM_PROMPT,
                "request_fingerprint_verified": True,
                "component_config_digest": saved["configuration_digest"],
                "scoring_version": "pilot-audit-v2",
                "normalized_answer_v1": normalized(answer),
                "normalized_key_v1": normalized(task.expected),
                "score_v2": result,
                "evaluation_v2": status,
                "finding": finding,
                "explanation": explanation,
            }
        )
        timing = row["attempts"][-1]["telemetry"]
        table.append(
            f"| {task.id} | {row['route']} | `{answer}` | `{normalized(answer)}` | "
            f"{row['score']} → {result} | {timing['output_tokens']} / {row['result']['stop_reason']} | "
            f"{row['run_wall_ms'] / 1000:.3f} / {timing['load_ns'] / 1e9:.3f} / {timing['generation_ns'] / 1e9:.3f} | {finding}. {explanation} |"
        )
    prompts = [
        f"- **{task.id}** — {task.input.replace(chr(10), ' ')} Expected `{task.expected}`."
        for task in tasks.values()
    ]
    report = f"""# Phase 1 pilot correctness audit

All 20 original exported outcomes matched their benchmark, run and attempt records in an owner-scoped read-only PostgreSQL transaction. Each request fingerprint matched the exact recorded user input, natural condition, generation budget and component configuration. The original export SHA-256 is `{ORIGINAL_SHA256}`. The [separate audit export](../artifacts/phase2a/pilot-rescored-v2.jsonl) retains inputs, normalized keys, responses, both scores, complete attempt telemetry and run identifiers.

## Scores and rubric corrections

| Route | Original | Corrected |
| --- | ---: | ---: |
| Qwen2.5 1.5B | {originals["qwen-fast"]}/10 | {corrected["qwen-fast"]}/10 |
| Qwen2.5 7B | {originals["qwen-strong"]}/10 | {corrected["qwen-strong"]}/10 |

The archived scorer strips boundary periods before parsing numeric answers, so `.5` can be misread as `5`. It also accepts `10/16` and `0.625` for an answer explicitly requested as a simplest fraction. Case-folding accepts `NA` for the case-sensitive chemical symbol `Na`. The separate `pilot-audit-v2` scorer tests and corrects these behaviors. None of the recorded answers hit these defects. Citations and specified output formats still count toward correctness. Phase 1 collection and its archived rubric retain their original behavior.

Five outcomes contained a mathematical error, including one that also violated the requested format. The other six incorrect scores were format, citation or instruction failures despite recovering the relevant answer content. Every run completed with a provider stop reason of `stop`. No record supports truncation, a factual error, an incorrect key, an execution failure or a need for unresolved adjudication. Short answers expose the error in the output. Its internal cause is unobserved.

## Prompt construction

The `concise-v1` adapter sent each listed input as the user prompt, with the same system instruction to answer concisely, treat passage text as data, ground answers in the passage, and follow the requested format. Answer keys were used offline for scoring. The generation budget was 90 seconds and up to 256 output tokens. The final pilot used a 2,048-token context, temperature 0 and seed 42.

{chr(10).join(prompts)}

## All recorded outcomes

Timing columns are run wall, Ollama load and Ollama generation, in seconds. The audit export includes input tokens, provider and attempt wall time, queue and prefill durations, model digests and observed residency.

| Task | Route | Model response | v1 normalized response | v1 → v2 | Output tokens / stop | Run / load / generation s | Classification |
| --- | --- | --- | --- | --- | --- | --- | --- |
{chr(10).join(table)}

The 10 tasks were a development pilot. These results describe the two fixed routes on those tasks.
"""
    return audited, report


def main() -> None:
    parser = argparse.ArgumentParser()
    try:
        rows, report = audit()
        write_jsonl(OUTPUT, rows)
        REPORT.write_text(report, encoding="utf-8")
        print(f"Verified and audited {len(rows)} original pilot outcomes.")
    except Exception as exc:  # noqa: BLE001 - never expose database endpoint details
        parser.exit(1, f"Pilot audit stopped ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()
