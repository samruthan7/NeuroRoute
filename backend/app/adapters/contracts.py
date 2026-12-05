from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from backend.app.schemas import ComponentId, Contract, NodeResultV1, RunBudgetV1

DispatchGate = Callable[[], Awaitable[None]]


@dataclass(frozen=True)
class ExecutionContext:
    deadline: float
    budget: RunBudgetV1
    max_attempts: Literal[1, 2] = 2
    before_dispatch: DispatchGate | None = None


@dataclass(frozen=True)
class Component[Input: Contract]:
    id: ComponentId
    resource: Literal["ollama", "isolated_cpu"]
    capability: str
    input_schema: type[Input]
    output_schema: type[Contract]
    execute: Callable[[Input, ExecutionContext], Awaitable[NodeResultV1]]
    model: str | None = None
    version: str = "1"

    def describe(self) -> dict[str, object]:
        return {
            "id": self.id,
            "version": self.version,
            "model": self.model,
            "resource": self.resource,
            "capability": self.capability,
            "input_schema": self.input_schema.model_json_schema(),
            "output_schema": self.output_schema.model_json_schema(),
            "budget_schema": RunBudgetV1.model_json_schema(),
        }


class Registry:
    def __init__(self, components: list[Component[Any]]) -> None:
        self.components = {item.id: item for item in components}
        if len(self.components) != len(components):
            raise ValueError("duplicate component identifier")

    def get(self, component_id: ComponentId) -> Component[Any]:
        return self.components[component_id]

    def describe(self) -> list[dict[str, object]]:
        return [component.describe() for component in self.components.values()]
