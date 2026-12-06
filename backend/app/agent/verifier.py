"""Post-generation verification engine for math, structure, citations, and NLI."""

import re
from time import perf_counter
from typing import Any

from backend.app.agent.contracts import (
    AgentTurnRequest,
    ComplexityAssessment,
    RetrievedCitation,
    VerificationFindingRecord,
    VerificationStatus,
    VerificationSummary,
)
from backend.app.execution import nli
from backend.app.execution.verification import (
    ArithmeticCheck,
    Status,
    normalize_exact_answer,
    verify_arithmetic,
    verify_structured,
)
from backend.app.tools.contracts import ToolInvocationResult
from backend.app.tools.registry import ToolRegistry

NUMBER_IN_TEXT = re.compile(
    r"(?<![A-Za-z0-9_])([+-]?\d[\d,]*(?:\.\d+)?(?:/\d+)?)(?![A-Za-z0-9_])"
)


class VerificationEngine:
    def __init__(
        self, tool_registry: ToolRegistry, *, nli_enabled: bool = True
    ) -> None:
        self.tool_registry = tool_registry
        self.nli_enabled = nli_enabled

    async def verify(
        self,
        *,
        request: AgentTurnRequest,
        assessment: ComplexityAssessment,
        answer: str,
        tool_results: list[ToolInvocationResult],
        citations: list[RetrievedCitation],
        route_success_estimate: float | None,
        route_estimate_scope: str,
        deadline: float,
    ) -> tuple[VerificationSummary, str | None]:
        """Return (VerificationSummary, escalation_trigger_or_None)."""
        started = perf_counter()
        findings: list[VerificationFindingRecord] = []
        escalation_trigger: str | None = None

        if not answer.strip():
            findings.append(
                VerificationFindingRecord(
                    verifier="completeness",
                    status="invalid",
                    reason="empty_answer",
                    wall_ms=(perf_counter() - started) * 1000,
                )
            )
            return (
                VerificationSummary(
                    status="verification_failed",
                    route_success_estimate=route_success_estimate,
                    route_estimate_scope=route_estimate_scope,
                    evidence_sufficiency="not_applicable",
                    explanation="Assistant returned an empty response.",
                    findings=tuple(findings),
                    wall_ms=(perf_counter() - started) * 1000,
                ),
                "empty_output",
            )

        # 1. Structured JSON fields check
        if request.structured_fields:
            f = verify_structured(answer, tuple(request.structured_fields))
            findings.append(
                VerificationFindingRecord(
                    verifier=f.verifier,
                    status=f.status.value,
                    reason=f.reason,
                    wall_ms=f.wall_ms,
                )
            )
            if f.status == Status.INVALID:
                escalation_trigger = f.reason

        # 2. Exact mathematical equivalence check against SymPy / Calculator tool result
        math_tools = [
            t
            for t in tool_results
            if t.tool_id in {"sympy", "calculator"}
            and t.status == "completed"
            and t.output
        ]
        if math_tools:
            exact_val = str(
                math_tools[0].output.get("exact")
                or math_tools[0].output.get("result")
                or ""
            ).strip()
            norm = normalize_exact_answer(answer)
            # Check direct match or exact expression presence
            matched = False
            if exact_val and (
                norm == exact_val or exact_val in answer.replace(",", "")
            ):
                matched = True
            elif (
                exact_val
                and re.fullmatch(r"[0-9+\-*/() \t]+", exact_val)
                and re.fullmatch(r"[0-9+\-*/() \t]+", norm)
            ):
                arith_f = await verify_arithmetic(
                    ArithmeticCheck(expression=exact_val, answer=norm),
                    # Build minimal adapter via symbolic tool directly
                    _RegistryShim(self.tool_registry.symbolic),
                    deadline,
                )
                matched = arith_f.status == Status.VERIFIED
            findings.append(
                VerificationFindingRecord(
                    verifier="exact-math-equivalence",
                    status="verified" if matched else "contradicted",
                    reason="matches_exact_tool_result"
                    if matched
                    else "mismatch_with_exact_tool",
                    wall_ms=(perf_counter() - started) * 1000,
                    details={"expected_exact": exact_val},
                )
            )
            if not matched and escalation_trigger is None:
                escalation_trigger = "symbolic_mismatch"

        # 3. Document evidence & NLI check
        evidence_sufficiency: Any = "not_applicable"
        if assessment.requires_retrieval:
            if not citations:
                evidence_sufficiency = "insufficient"
                findings.append(
                    VerificationFindingRecord(
                        verifier="evidence-presence",
                        status="inconclusive",
                        reason="no_retrieved_chunks",
                        wall_ms=(perf_counter() - started) * 1000,
                    )
                )
                if escalation_trigger is None:
                    escalation_trigger = "missing_evidence"
                return (
                    VerificationSummary(
                        status="insufficient_evidence",
                        route_success_estimate=route_success_estimate,
                        route_estimate_scope=route_estimate_scope,
                        evidence_sufficiency="insufficient",
                        explanation="No supporting document excerpts were retrieved.",
                        findings=tuple(findings),
                        wall_ms=(perf_counter() - started) * 1000,
                    ),
                    escalation_trigger,
                )
            evidence_sufficiency = "sufficient"
            if answer.strip().rstrip(".").casefold() == "insufficient evidence":
                evidence_sufficiency = "partial"
                findings.append(
                    VerificationFindingRecord(
                        verifier="evidence-completeness",
                        status="inconclusive",
                        reason="model_reported_insufficient_evidence",
                        wall_ms=(perf_counter() - started) * 1000,
                    )
                )
                if escalation_trigger is None:
                    escalation_trigger = "insufficient_evidence"
            elif self.nli_enabled and nli.readiness().available:
                premise = citations[0].excerpt[:320]
                claim = answer.strip().split("\n")[0][:220]
                try:
                    nli_res = await nli.check_in_worker(
                        nli.Batch(pairs=(nli.Pair(premise=premise, claim=claim),)),
                        deadline,
                    )
                    pred = nli_res.predictions[0]
                    findings.append(
                        VerificationFindingRecord(
                            verifier="evidence-nli",
                            status=(
                                "contradicted"
                                if pred.label == "contradiction"
                                else "verified"
                                if pred.label == "entailment"
                                else "inconclusive"
                            ),
                            reason=f"nli_{pred.label}",
                            wall_ms=(perf_counter() - started) * 1000,
                            details={
                                "score": round(pred.score, 4),
                                "model": nli.MODEL_ID,
                            },
                        )
                    )
                    if pred.label == "contradiction" and escalation_trigger is None:
                        escalation_trigger = "nli_contradiction"
                except Exception:  # noqa: BLE001
                    findings.append(
                        VerificationFindingRecord(
                            verifier="evidence-nli",
                            status="inconclusive",
                            reason="nli_worker_unavailable",
                            wall_ms=(perf_counter() - started) * 1000,
                        )
                    )
            else:
                excerpt_text = " ".join(c.excerpt for c in citations).lower()
                ans_tokens = {
                    t
                    for t in re.findall(r"[a-z0-9.]+", answer.lower())
                    if len(t) >= 3
                    and t
                    not in {
                        "the",
                        "and",
                        "for",
                        "with",
                        "that",
                        "this",
                        "from",
                        "are",
                        "was",
                    }
                }
                exc_tokens = set(re.findall(r"[a-z0-9.]+", excerpt_text))
                overlap = sorted(ans_tokens & exc_tokens)
                overlap_ok = len(overlap) >= 2
                findings.append(
                    VerificationFindingRecord(
                        verifier="citation-lexical-overlap",
                        status="verified" if overlap_ok else "inconclusive",
                        reason=(
                            "lexical_overlap_supported"
                            if overlap_ok
                            else "citations_attached_nli_unavailable"
                        ),
                        wall_ms=(perf_counter() - started) * 1000,
                        details={"matched_terms": overlap[:8], "nli_enabled": False},
                    )
                )

        # Determine honest VerificationStatus
        statuses = {f.status for f in findings}
        if "contradicted" in statuses or "invalid" in statuses:
            status: VerificationStatus = "verification_failed"
            explanation = "One or more deterministic or NLI verification checks failed."
        elif "verified" in statuses and any(
            f.verifier == "exact-math-equivalence" and f.status == "verified"
            for f in findings
        ):
            status = "exact_verified"
            explanation = "Answer matched exact deterministic computation."
        elif (
            assessment.requires_retrieval
            and citations
            and (
                any(
                    f.verifier == "evidence-nli" and f.status == "verified"
                    for f in findings
                )
                or not (self.nli_enabled and nli.readiness().available)
            )
        ):
            status = (
                "evidence_supported"
                if any(f.status == "verified" for f in findings)
                else "verification_inconclusive"
            )
            explanation = (
                "Grounded in retrieved document citations with supporting NLI signal."
                if status == "evidence_supported"
                else "Document citations attached; independent NLI verification inconclusive or unavailable."
            )
        elif not findings:
            status = "not_independently_verified"
            explanation = "Generated without an external deterministic oracle; no calibrated answer confidence is claimed."
        else:
            status = "verification_inconclusive"
            explanation = (
                "Structural or evidence checks ran without certifying semantic truth."
            )

        return (
            VerificationSummary(
                status=status,
                route_success_estimate=route_success_estimate,
                route_estimate_scope=route_estimate_scope,
                evidence_sufficiency=evidence_sufficiency,
                calibrated_answer_confidence=None,
                explanation=explanation,
                findings=tuple(findings),
                wall_ms=(perf_counter() - started) * 1000,
            ),
            escalation_trigger,
        )


class _RegistryShim:
    def __init__(self, symbolic: Any) -> None:
        self._symbolic = symbolic

    def get(self, _name: str) -> Any:
        class _Adapter:
            def __init__(self, s: Any) -> None:
                self._s = s

            async def execute(self, val: Any, ctx: Any) -> Any:
                return await self._s.execute(val, ctx)

        return _Adapter(self._symbolic)
