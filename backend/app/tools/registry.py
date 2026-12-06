"""Extensible typed tool registry."""

from functools import partial
from typing import Any

import httpx

from backend.app.adapters.symbolic import Symbolic
from backend.app.config import Settings
from backend.app.tools.builtins import (
    build_tool_schemas,
    run_calculator_tool,
    run_datetime_tool,
    run_structured_data_tool,
    run_sympy_tool,
    run_unit_converter,
    run_web_search_tool,
)
from backend.app.tools.contracts import ToolHandler, ToolInvocationResult, ToolMetadata


class ToolRegistry:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient) -> None:
        self.symbolic = Symbolic(persistent=True)
        self.metadata: dict[str, ToolMetadata] = {}
        self.handlers: dict[str, ToolHandler] = {}
        schemas = build_tool_schemas()

        self._add(
            ToolMetadata(
                id="sympy",
                name="SymPy Symbolic Engine",
                description="Exact arithmetic, simplification, polynomial solving, differentiation, and integration in an isolated CPU worker.",
                category="math",
                permission="public_safe",
                timeout_seconds=25.0,
                available=True,
                input_schema=schemas["sympy"][0],
                output_schema=schemas["sympy"][1],
                limitations=("Bounded AST depth <= 10, polynomial degree <= 4.",),
            ),
            partial(run_sympy_tool, self.symbolic),
        )
        self._add(
            ToolMetadata(
                id="calculator",
                name="Safe Arithmetic Calculator",
                description="Exact rational and bounded decimal arithmetic evaluator with percentage and power support.",
                category="math",
                permission="public_safe",
                timeout_seconds=15.0,
                available=True,
                input_schema=schemas["calculator"][0],
                output_schema=schemas["calculator"][1],
            ),
            partial(run_calculator_tool, self.symbolic),
        )
        self._add(
            ToolMetadata(
                id="unit_converter",
                name="Unit Converter",
                description="Deterministic conversions for length, mass, temperature, time, data size, and speed.",
                category="conversion",
                permission="public_safe",
                timeout_seconds=2.0,
                available=True,
                input_schema=schemas["unit_converter"][0],
                output_schema=schemas["unit_converter"][1],
            ),
            run_unit_converter,
        )
        self._add(
            ToolMetadata(
                id="datetime_calc",
                name="Date & Time Calculator",
                description="Deterministic UTC timestamps, date deltas, day offsets, and weekday lookups.",
                category="datetime",
                permission="public_safe",
                timeout_seconds=2.0,
                available=True,
                input_schema=schemas["datetime_calc"][0],
                output_schema=schemas["datetime_calc"][1],
            ),
            run_datetime_tool,
        )
        self._add(
            ToolMetadata(
                id="structured_data",
                name="Structured Data Analyzer",
                description="Bounded CSV and JSON tabular profiling (row counts, columns, numeric min/max/mean/median).",
                category="data",
                permission="public_safe",
                timeout_seconds=5.0,
                available=True,
                input_schema=schemas["structured_data"][0],
                output_schema=schemas["structured_data"][1],
            ),
            run_structured_data_tool,
        )
        tavily_key = (
            settings.tavily_api_key.get_secret_value()
            if settings.tavily_api_key
            else None
        )
        self._add(
            ToolMetadata(
                id="web_search",
                name="Authorized Web Search",
                description="Bounded search via configured Tavily search provider.",
                category="search",
                permission="authorized_external",
                timeout_seconds=8.0,
                available=bool(tavily_key),
                input_schema=schemas["web_search"][0],
                output_schema=schemas["web_search"][1],
                limitations=(
                    ("Requires TAVILY_API_KEY configuration.",)
                    if not tavily_key
                    else ("Bounded snippet retrieval only; no arbitrary URL scraping.",)
                ),
            ),
            partial(run_web_search_tool, tavily_key, http_client),
        )

    def _add(self, meta: ToolMetadata, handler: ToolHandler) -> None:
        self.metadata[meta.id] = meta
        self.handlers[meta.id] = handler

    def list_tools(self) -> list[ToolMetadata]:
        return list(self.metadata.values())

    async def invoke(
        self, tool_id: str, payload: dict[str, Any], deadline: float
    ) -> ToolInvocationResult:
        meta = self.metadata.get(tool_id)
        if meta is None:
            return ToolInvocationResult(
                tool_id=tool_id, status="unavailable", error_code="unknown_tool"
            )
        if not meta.available:
            return ToolInvocationResult(
                tool_id=tool_id, status="unavailable", error_code="tool_unavailable"
            )
        return await self.handlers[tool_id](payload, deadline)
