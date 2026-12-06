"""Typed tool contracts for NeuroRoute."""

from collections.abc import Awaitable, Callable
from typing import Any, Literal

from pydantic import Field

from backend.app.schemas import Contract

ToolPermission = Literal["public_safe", "owner_scoped", "authorized_external"]


class ToolMetadata(Contract):
    id: str
    name: str
    description: str
    category: Literal[
        "math", "conversion", "datetime", "data", "document", "retrieval", "search"
    ]
    permission: ToolPermission = "public_safe"
    timeout_seconds: float = Field(default=5.0, ge=0.1, le=30.0)
    available: bool = True
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    limitations: tuple[str, ...] = ()


class ToolInvocationResult(Contract):
    tool_id: str
    status: Literal["completed", "failed", "unavailable", "rejected"]
    output: dict[str, Any] | None = None
    summary: str = ""
    error_code: str | None = None
    wall_ms: float = 0.0


ToolHandler = Callable[[dict[str, Any], float], Awaitable[ToolInvocationResult]]
