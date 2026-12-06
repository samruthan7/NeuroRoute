"""Input understanding, phase2b feature extraction, and heuristic complexity estimation."""

import re

from backend.app.agent.contracts import (
    AgentTurnRequest,
    ComplexityAssessment,
    DetectedToolCall,
)
from backend.app.providers.contracts import Modality, ModelTier, TaskCategory
from backend.app.schemas import SymbolicInput
from ml.train.phase2b_features import FeatureInput, extract, symbolic_eligible

CODE_PATTERN = re.compile(
    r"```|\b(?:def |class |function |const |import |SELECT |async |await |python|typescript|javascript|sql|bug|refactor|algorithm|regex|stack trace)\b",
    re.IGNORECASE,
)
REASONING_PATTERN = re.compile(
    r"\b(?:why|compare|contrast|trade-?off|prove|derive|analyze|evaluate|step by step|explain how|design|architecture|implications)\b",
    re.IGNORECASE,
)
AMBIGUOUS_PATTERN = re.compile(
    r"^(?:fix it|help|explain this|what about that|do it|check this)[?.! ]*$",
    re.IGNORECASE,
)
CALC_EXPR_PATTERN = re.compile(
    r"(?:calculate|compute|evaluate|what is|solve)\s+([0-9+\-*/().^%\s]{3,80})",
    re.IGNORECASE,
)
SOLVE_PATTERN = re.compile(
    r"\bsolve\s+([0-9xX+\-*/().^\s]+=\s*[0-9xX+\-*/().^\s]+)",
    re.IGNORECASE,
)
DIFF_PATTERN = re.compile(
    r"\b(?:differentiate|derivative of)\s+([0-9xX+\-*/().^\s]{1,80}?)(?=\s+(?:and|with|for|at|using)\b|[?.!]|$)",
    re.IGNORECASE,
)
INT_PATTERN = re.compile(
    r"\b(?:integrate|integral of)\s+([0-9xX+\-*/().^\s]{1,80}?)(?=\s+(?:and|with|for|at|using)\b|[?.!]|$)",
    re.IGNORECASE,
)
UNIT_PATTERN = re.compile(
    r"\bconvert\s+([+-]?\d+(?:\.\d+)?)\s*([a-zA-Z°/]{1,12})\s+(?:to|into|in)\s+([a-zA-Z°/]{1,12})\b",
    re.IGNORECASE,
)
CSV_HINT_PATTERN = re.compile(r"^[^\n,]+,[^\n,]+\n[^\n,]+,[^\n,]+", re.MULTILINE)
MISSING_DATA_PATTERN = re.compile(
    r"\b(?:using|from)\s+(?:the\s+|available\s+|provided\s+|given\s+|these\s+)?(?:(?:test|experimental|lab|observed|measured|empirical|sample)\s+)?(?:data|measurements|readings|observations|dataset)\b",
    re.IGNORECASE,
)
NUMERIC_VALUE_PATTERN = re.compile(r"\b\d+(?:\.\d+)?\b")


def _normalize_math(expr: str) -> str:
    cleaned = (
        expr.strip()
        .rstrip("?.!")
        .replace("^", "**")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("X", "x")
    )
    cleaned = re.sub(r"(\d)\s*(x)\b", r"\1*\2", cleaned)
    return re.sub(r"\)\s*(x|\()", r")*\1", cleaned)


class InputAnalyzer:
    """Extracts phase2b features, modalities, tool opportunities, and heuristic complexity."""

    def analyze(self, request: AgentTurnRequest) -> ComplexityAssessment:
        prompt = request.prompt.strip()
        bounded_text = prompt[:768] if prompt else "empty"
        lexical = extract(FeatureInput(text=bounded_text, route="qwen-fast"))
        estimated_tokens = max(1, (len(prompt.encode("utf-8")) + 3) // 4) + sum(
            (len(turn.content.encode("utf-8")) + 3) // 4 for turn in request.history
        )

        modalities_list: list[Modality] = ["text"]
        if request.images:
            modalities_list.append("vision")
        if request.audio is not None:
            modalities_list.append("audio")

        code_hits = len(CODE_PATTERN.findall(prompt))
        reasoning_hits = len(REASONING_PATTERN.findall(prompt))
        math_indicators = int(lexical.get("operators") or 0) + int(
            lexical.get("equations") or 0
        )

        detected_tools: list[DetectedToolCall] = []
        if match := SOLVE_PATTERN.search(prompt):
            expr = _normalize_math(match.group(1))
            if "=" in expr and symbolic_eligible(
                SymbolicInput(operation="solve", expression=expr)
            ):
                detected_tools.append(
                    DetectedToolCall(
                        tool_id="sympy",
                        payload={"operation": "solve", "expression": expr},
                        reason="Detected polynomial equation for exact SymPy solver.",
                    )
                )
        elif match := DIFF_PATTERN.search(prompt):
            expr = _normalize_math(match.group(1))
            if symbolic_eligible(
                SymbolicInput(operation="differentiate", expression=expr)
            ):
                detected_tools.append(
                    DetectedToolCall(
                        tool_id="sympy",
                        payload={"operation": "differentiate", "expression": expr},
                        reason="Detected symbolic differentiation task for SymPy.",
                    )
                )
        elif match := INT_PATTERN.search(prompt):
            expr = _normalize_math(match.group(1))
            if symbolic_eligible(SymbolicInput(operation="integrate", expression=expr)):
                detected_tools.append(
                    DetectedToolCall(
                        tool_id="sympy",
                        payload={"operation": "integrate", "expression": expr},
                        reason="Detected symbolic integration task for SymPy.",
                    )
                )
        elif match := CALC_EXPR_PATTERN.search(prompt):
            expr = _normalize_math(match.group(1))
            if any(op in expr for op in "+-*/%") and len(expr) <= 120:
                detected_tools.append(
                    DetectedToolCall(
                        tool_id="calculator",
                        payload={"expression": expr},
                        reason="Detected arithmetic expression for deterministic evaluation.",
                    )
                )

        if unit_match := UNIT_PATTERN.search(prompt):
            try:
                val = float(unit_match.group(1))
                detected_tools.append(
                    DetectedToolCall(
                        tool_id="unit_converter",
                        payload={
                            "value": val,
                            "from_unit": unit_match.group(2),
                            "to_unit": unit_match.group(3),
                        },
                        reason="Detected deterministic unit conversion request.",
                    )
                )
            except ValueError:
                pass

        if CSV_HINT_PATTERN.search(prompt) and len(prompt) >= 24:
            detected_tools.append(
                DetectedToolCall(
                    tool_id="structured_data",
                    payload={"format": "csv", "content": prompt[:131_072]},
                    reason="Detected inline CSV data for deterministic summary stats.",
                )
            )

        requires_retrieval = bool(request.document_ids)
        if request.audio is not None:
            category: TaskCategory = "audio"
        elif request.images:
            category = "vision"
        elif requires_retrieval:
            category = "document_qa"
        elif request.structured_fields:
            category = "structured_output"
        elif detected_tools and detected_tools[0].tool_id in {"sympy", "calculator"}:
            category = "math_symbolic"
        elif detected_tools and detected_tools[0].tool_id == "structured_data":
            category = "data_analysis"
        elif code_hits >= 1:
            category = "coding"
        elif reasoning_hits >= 2 or estimated_tokens > 320:
            category = "multi_step_reasoning"
        else:
            category = "general_qa"

        subtasks = max(
            1,
            len(detected_tools)
            + int(requires_retrieval)
            + int(bool(request.images))
            + int(request.audio is not None)
            + (1 if reasoning_hits >= 2 else 0),
        )

        # Transparent heuristic complexity classification
        if (
            category in {"coding", "multi_step_reasoning", "vision"}
            or estimated_tokens > 450
            or subtasks >= 3
            or reasoning_hits >= 2
        ):
            complexity = "high"
        elif (
            category
            in {
                "document_qa",
                "structured_output",
                "math_symbolic",
                "data_analysis",
                "audio",
            }
            or estimated_tokens > 120
            or subtasks >= 2
            or code_hits >= 1
            or reasoning_hits >= 1
        ):
            complexity = "medium"
        else:
            complexity = "low"

        if request.mode == "fast":
            recommended_tier: ModelTier = (
                "tier3_specialized"
                if (request.images or request.audio)
                else "tier0_deterministic"
                if (
                    detected_tools and len(prompt) < 120 and category == "math_symbolic"
                )
                else "tier1_fast"
            )
        elif request.mode == "thorough":
            recommended_tier = (
                "tier3_specialized"
                if (request.images or request.audio)
                else "tier2_strong"
            )
        else:
            if request.images or request.audio:
                recommended_tier = "tier3_specialized"
            elif complexity == "high":
                recommended_tier = "tier2_strong"
            else:
                recommended_tier = "tier1_fast"

        req_caps: list[str] = ["text_generation"]
        if request.images:
            req_caps.append("vision")
        if request.audio is not None:
            req_caps.append("audio_transcription")
        if requires_retrieval:
            req_caps.extend(["embedding", "pgvector_retrieval"])
        for tool in detected_tools:
            req_caps.append(f"tool:{tool.tool_id}")
        if request.structured_fields:
            req_caps.append("structured_json")

        requires_verification = request.mode != "fast" and (
            requires_retrieval
            or bool(request.structured_fields)
            or any(t.tool_id in {"sympy", "calculator"} for t in detected_tools)
            or (request.mode == "thorough" and complexity != "low")
        )

        strategy = (
            f"Mode={request.mode}, category={category}, complexity={complexity}. "
            + (
                f"Detected {len(detected_tools)} deterministic tool(s). "
                if detected_tools
                else ""
            )
            + ("Document retrieval enabled. " if requires_retrieval else "")
            + f"Target tier: {recommended_tier}."
        )

        history_numbers = sum(
            len(NUMERIC_VALUE_PATTERN.findall(turn.content)) for turn in request.history
        )
        prompt_numbers = len(NUMERIC_VALUE_PATTERN.findall(prompt))
        missing_data = (
            bool(MISSING_DATA_PATTERN.search(prompt))
            and not request.document_ids
            and not CSV_HINT_PATTERN.search(prompt)
            and (prompt_numbers + history_numbers) < 2
        )
        missing_reason = (
            "The request asks to calculate or derive a result from experimental or test data, "
            "but no measurements, dataset, or document were provided."
            if missing_data
            else None
        )

        return ComplexityAssessment(
            task_category=category,
            complexity_level=complexity,
            modalities=tuple(dict.fromkeys(modalities_list)),
            required_capabilities=tuple(dict.fromkeys(req_caps)),
            estimated_input_tokens=estimated_tokens,
            estimated_subtasks=subtasks,
            requires_retrieval=requires_retrieval,
            requires_verification=requires_verification,
            math_indicators=math_indicators,
            code_indicators=code_hits,
            reasoning_indicators=reasoning_hits,
            ambiguity_detected=bool(AMBIGUOUS_PATTERN.match(prompt))
            and not request.images
            and not request.audio
            and not request.document_ids,
            missing_data_detected=missing_data,
            missing_data_reason=missing_reason,
            lexical_features=lexical,
            recommended_tier=recommended_tier,
            recommended_strategy=strategy,
            detected_tools=tuple(detected_tools),
        )
