"""Versioned post-execution verification contracts."""

import ast
import json
import re
from enum import StrEnum
from hashlib import sha256
from math import isfinite
from time import perf_counter
from typing import Literal
from uuid import UUID

from pydantic import Field

from backend.app.adapters.contracts import DispatchGate, ExecutionContext, Registry
from backend.app.execution.dag import Graph
from backend.app.execution.nli import (
    MODEL_ID,
    MODEL_REVISION,
    Batch,
    Label,
    Pair,
    check_in_worker,
)
from backend.app.schemas import Contract, RunBudgetV1, SymbolicInput, SymbolicOutput


class Status(StrEnum):
    VERIFIED = "verified"
    CONTRADICTED = "contradicted"
    INVALID = "invalid"
    UNSUPPORTED = "unsupported"
    INCONCLUSIVE = "inconclusive"
    NOT_APPLICABLE = "not_applicable"
    EXECUTION_FAILURE = "execution_failure"


class ClaimEvidence(Contract):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    chunk_id: UUID
    label: Label
    score: float = Field(ge=0, le=1)


class Finding(Contract):
    schema_version: Literal["verification-finding-v1"] = "verification-finding-v1"
    verifier: str
    version: Literal[1] = 1
    status: Status
    reason: str
    wall_ms: float = Field(ge=0)
    evidence: tuple[str, ...] = ()
    claims: tuple[ClaimEvidence, ...] = ()
    model: str | None = None
    model_revision: str | None = None


class Features(Contract):
    schema_version: Literal["post-execution-v1"] = "post-execution-v1"
    revision: int = Field(ge=0)
    answer_length: int | None = Field(None, ge=0)
    route_id: str | None = None
    route_success_estimate: float | None = Field(None, ge=0, le=1)
    truncated: bool | None = None
    findings: tuple[Finding, ...] = ()


class Decision(Contract):
    policy_version: Literal["conservative-v1"] = "conservative-v1"
    action: Literal["ACCEPT", "ESCALATE", "ABSTAIN", "FAIL"]
    reason: str
    reliability: None = None


def decide(
    features: Features, *, completed: bool, eligible_escalation: bool
) -> Decision:
    if not completed:
        return Decision(action="FAIL", reason="computation_failed")
    statuses = {finding.status for finding in features.findings}
    if features.truncated is True:
        reason = "truncated_answer"
    elif statuses & {Status.CONTRADICTED, Status.INVALID}:
        reason = "hard_verification_failure"
    elif statuses - {Status.VERIFIED, Status.NOT_APPLICABLE}:
        reason = "verification_unresolved"
    elif Status.VERIFIED in statuses:
        return Decision(action="ACCEPT", reason="required_checks_passed")
    else:
        reason = "verification_unavailable"
    return Decision(
        action="ESCALATE" if eligible_escalation else "ABSTAIN", reason=reason
    )


def retrieval_trigger(graph: Graph, features: Features) -> bool:
    return bool(
        graph.revision == 0
        and graph.family == "evidence"
        and graph.retrieval_output_tokens
        and any(
            finding.verifier == "evidence-nli"
            and finding.reason
            in {
                "missing_answer_evidence",
                "unresolved_claim_support",
                "nli_contradiction_signal",
                "quotation_not_in_retrieved_excerpt",
            }
            for finding in features.findings
        )
    )


def larger_model_trigger(graph: Graph, features: Features) -> bool:
    """Retry failed structured generation without certifying its meaning."""
    return bool(
        graph.revision == 0
        and graph.escalation_output_tokens
        and graph.family == "language"
        and graph.required_json_fields
        and not graph.verification_expression
        and features.route_id == "qwen-fast"
        and (
            features.truncated is True
            or any(
                finding.verifier == "required-json-fields"
                and finding.status == Status.INVALID
                for finding in features.findings
            )
        )
    )


class ArithmeticCheck(Contract):
    expression: str = Field(min_length=1, max_length=160)
    answer: str = Field(min_length=1, max_length=160)


def numeric_operand(value: str) -> bool:
    if re.fullmatch(r"[0-9+\-*/() \t]+", value) is None:
        return False
    try:
        ast.parse(value.strip(), mode="eval")
    except SyntaxError:
        return False
    return True


async def verify_arithmetic(
    check: ArithmeticCheck,
    registry: Registry,
    deadline: float,
    *,
    before_dispatch: DispatchGate | None = None,
) -> Finding:
    """Validate numeric equivalence through a bounded residual in the isolated worker."""
    started = perf_counter()

    def rewrite_answer_literal(match: re.Match[str]) -> str:
        digits = match.group()
        if (
            len(digits) <= 6
            or digits == "1000000"
            or len(digits) > 18
            or digits.startswith("0")
        ):
            return digits
        parts = []
        while digits:
            parts.append(int(digits[-6:]))
            digits = digits[:-6]
        return (
            "("
            + "+".join(
                str(part) if index == 0 else f"{part}*1000000**{index}"
                for index, part in enumerate(parts)
            )
            + ")"
        )

    right = re.sub(r"\d+", rewrite_answer_literal, check.answer.strip())
    residual = f"({check.expression.strip()})-({right})"
    status, reason = Status.UNSUPPORTED, "residual_exceeds_grammar"
    if not numeric_operand(check.expression) or not numeric_operand(check.answer):
        reason = "unsupported_numeric_operand"
    elif len(residual) <= 160:
        adapter = registry.get("symbolic")
        outcome = await adapter.execute(
            SymbolicInput(operation="arithmetic", expression=residual),
            ExecutionContext(deadline, RunBudgetV1(), 1, before_dispatch),
        )
        if isinstance(outcome.output, SymbolicOutput):
            equal = outcome.output.result == "0"
            status = Status.VERIFIED if equal else Status.CONTRADICTED
            reason = "zero_residual" if equal else "nonzero_residual"
        else:
            reason = outcome.attempts[-1].error_code or "missing_symbolic_output"
            status = (
                Status.UNSUPPORTED
                if reason in {"invalid_expression", "resource_limit"}
                else Status.EXECUTION_FAILURE
            )
    return Finding(
        verifier="arithmetic-residual",
        status=status,
        reason=reason,
        wall_ms=(perf_counter() - started) * 1000,
    )


def normalize_exact_answer(answer: str) -> str:
    """Normalize whole-answer presentation while preserving exact numeric meaning."""
    answer = answer.strip()
    wrapper = re.fullmatch(r"\*\*(.+)\*\*|\\\((.+)\\\)|\$(.+)\$", answer)
    if wrapper:
        answer = next(group for group in wrapper.groups() if group is not None).strip()
    match = re.fullmatch(
        r"(?:(?:the )?(?:exact (?:value|answer)|answer|result)(?: is|:)\s*)?"
        r"([+-]?(?:\d{1,18}|\d{1,3}(?:,\d{3}){1,5})(?:\s*/\s*[+-]?\d{1,18})?)\.?",
        answer,
        re.IGNORECASE | re.ASCII,
    )
    return match[1].replace(",", "") if match else answer


class Citation(Contract):
    document_id: UUID
    chunk_id: UUID
    source: str
    content_hash: str


class Evidence(Citation):
    content: str = Field(max_length=512)


def verify_citations(
    citations: tuple[Citation, ...], retrieved: tuple[Evidence, ...], document: UUID
) -> Finding:
    """Check server-provided provenance. A match does not substantiate a claim."""
    started = perf_counter()
    matches = {chunk.chunk_id: chunk for chunk in retrieved}
    status, reason = Status.INCONCLUSIVE, "claim_support_unavailable"
    if not citations:
        status, reason = Status.INVALID, "required_citation_missing"
    elif any(
        (chunk := matches.get(citation.chunk_id)) is None
        or citation.document_id != document
        or citation.model_dump() != chunk.model_dump(exclude={"content"})
        or sha256(chunk.content.encode()).hexdigest() != chunk.content_hash
        for citation in citations
    ):
        status, reason = Status.INVALID, "citation_provenance_mismatch"
    return Finding(
        verifier="citation-provenance",
        status=status,
        reason=reason,
        evidence=tuple(str(citation.chunk_id) for citation in citations)
        if status == Status.INCONCLUSIVE
        else (),
        wall_ms=(perf_counter() - started) * 1000,
    )


async def check_graph_answer(
    graph: Graph,
    outputs: dict[str, dict],
    registry: Registry,
    deadline: float,
    *,
    before_dispatch: DispatchGate | None = None,
) -> Finding:
    started = perf_counter()
    result = outputs[graph.outputs[0]]
    answer = result["answer"]
    if graph.required_json_fields:
        return verify_structured(answer, graph.required_json_fields)
    if graph.family == "evidence" and graph.document_id is not None:
        citations = tuple(Citation.model_validate(row) for row in result["citations"])
        retrieved = tuple(
            Evidence.model_validate({key: row[key] for key in Evidence.model_fields})
            for row in outputs[
                "retry-retrieve"
                if graph.revision_reason == "RETRIEVAL_ESCALATION"
                else "prompt"
            ]["evidence"]
        )
        provenance = verify_citations(citations, retrieved, graph.document_id)
        if provenance.status == Status.INVALID:
            return provenance
        if (
            graph.retrieval_output_tokens
            and answer.strip().rstrip(".").casefold() == "insufficient evidence"
        ):
            return Finding(
                verifier="evidence-nli",
                status=Status.INCONCLUSIVE,
                reason="missing_answer_evidence",
                wall_ms=(perf_counter() - started) * 1000,
                evidence=provenance.evidence,
            )
        return await verify_evidence_answer(
            answer, retrieved[0], deadline, before_dispatch=before_dispatch
        )
    if (
        graph.family == "language"
        and graph.verification_expression is not None
        and 0 < len(answer.strip()) <= 160
    ):
        return await verify_arithmetic(
            ArithmeticCheck(
                expression=graph.verification_expression,
                answer=normalize_exact_answer(answer),
            ),
            registry,
            deadline,
            before_dispatch=before_dispatch,
        )
    if graph.family == "symbolic":
        calculation = next(node for node in graph.nodes if node.component == "symbolic")
        expression = calculation.constants.get("expression")
        prefix = "Exact result: "
        if calculation.constants.get("operation") == "arithmetic":
            numeric_answer = answer.removeprefix(prefix)
            if (
                answer.startswith(prefix)
                and 0 < len(numeric_answer) <= 160
                and isinstance(expression, str)
            ):
                return await verify_arithmetic(
                    ArithmeticCheck(expression=expression, answer=numeric_answer),
                    registry,
                    deadline,
                    before_dispatch=before_dispatch,
                )
    return Finding(
        verifier="graph-verification",
        status=Status.UNSUPPORTED if answer.strip() else Status.INVALID,
        reason="unsupported_answer_contract" if answer.strip() else "empty_answer",
        wall_ms=(perf_counter() - started) * 1000,
    )


def verify_structured(answer: str, required_fields: tuple[str, ...]) -> Finding:
    started = perf_counter()

    def object_fields(items: list[tuple[str, object]]) -> dict[str, object]:
        value = dict(items)
        if len(value) != len(items):
            raise ValueError("duplicate_json_key")
        return value

    def finite_number(raw: str) -> float:
        value = float(raw)
        if not isfinite(value):
            raise ValueError("non_finite_json_number")
        return value

    status, reason = Status.INVALID, "invalid_json_object"
    if len(answer) > 8192:
        status, reason = Status.UNSUPPORTED, "structured_output_length_limit"
    else:
        try:
            value = json.loads(
                answer,
                object_pairs_hook=object_fields,
                parse_float=finite_number,
                parse_constant=finite_number,
            )
        except (ValueError, RecursionError):
            pass
        else:
            if isinstance(value, dict):
                if set(required_fields) <= value.keys():
                    status, reason = (
                        Status.INCONCLUSIVE,
                        "structure_valid_semantics_unverified",
                    )
                else:
                    reason = "missing_required_json_fields"
    return Finding(
        verifier="required-json-fields",
        status=status,
        reason=reason,
        wall_ms=(perf_counter() - started) * 1000,
    )


async def verify_evidence_answer(
    answer: str,
    evidence: Evidence,
    deadline: float,
    *,
    before_dispatch: DispatchGate | None = None,
) -> Finding:
    """Verify quotes against the actual prompt excerpt and classify bounded spans."""
    started = perf_counter()
    premise = evidence.content[:200]
    spans = list(re.finditer(r"[^.!?\n]+(?:[.!?]+|$|(?=\n))", answer))
    claims = ()
    quoted = re.findall(r'"([^"]+)"|“([^”]+)”', answer)
    if any((straight or curly) not in premise for straight, curly in quoted):
        status, reason = Status.INVALID, "quotation_not_in_retrieved_excerpt"
    elif (
        not spans
        or len(spans) > 4
        or any(len(span.group().strip()) > 256 for span in spans)
    ):
        status, reason = Status.UNSUPPORTED, "claim_extraction_limit"
    else:
        pairs = Batch(
            pairs=tuple(
                Pair(premise=premise, claim=span.group().strip()) for span in spans
            )
        )
        try:
            result = await (
                check_in_worker(pairs, deadline, before_dispatch=before_dispatch)
                if before_dispatch is not None
                else check_in_worker(pairs, deadline)
            )
        except (OSError, ValueError):
            status, reason = Status.EXECUTION_FAILURE, "nli_unavailable_or_failed"
        else:
            claims = tuple(
                ClaimEvidence(
                    start=span.start(),
                    end=span.end(),
                    chunk_id=evidence.chunk_id,
                    label=prediction.label,
                    score=prediction.score,
                )
                for span, prediction in zip(spans, result.predictions, strict=True)
            )
            status, reason = Status.INCONCLUSIVE, "unresolved_claim_support"
            if any(claim.label == "contradiction" for claim in claims):
                status, reason = Status.CONTRADICTED, "nli_contradiction_signal"
            elif all(claim.label == "entailment" for claim in claims):
                reason = "nli_entailment_signals"
    return Finding(
        verifier="evidence-nli",
        status=status,
        reason=reason,
        evidence=(str(evidence.chunk_id),),
        claims=claims,
        model=MODEL_ID,
        model_revision=MODEL_REVISION,
        wall_ms=(perf_counter() - started) * 1000,
    )
