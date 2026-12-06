"""Deterministic and authorized tools for NeuroRoute."""

import asyncio
import csv
import io
import json
import math
import re
from datetime import UTC, datetime, timedelta
from statistics import mean, median
from time import perf_counter
from typing import Any, Literal

import httpx
from pydantic import Field

from backend.app.adapters.contracts import ExecutionContext
from backend.app.adapters.symbolic import Symbolic
from backend.app.schemas import Contract, RunBudgetV1, SymbolicInput, SymbolicOutput
from backend.app.tools.contracts import ToolInvocationResult, ToolMetadata


class CalculatorInput(Contract):
    expression: str = Field(min_length=1, max_length=160)


class CalculatorOutput(Contract):
    exact: str
    numeric: float | None = None


class UnitConvertInput(Contract):
    value: float = Field(allow_inf_nan=False)
    from_unit: str = Field(min_length=1, max_length=24)
    to_unit: str = Field(min_length=1, max_length=24)


class UnitConvertOutput(Contract):
    value: float
    unit: str
    formula: str


class DateTimeInput(Contract):
    operation: Literal["diff_days", "add_days", "weekday", "now_utc"]
    date_a: str | None = Field(default=None, max_length=40)
    date_b: str | None = Field(default=None, max_length=40)
    days: int | None = Field(default=None, ge=-36500, le=36500)


class DateTimeOutput(Contract):
    result: str


class StructuredDataInput(Contract):
    format: Literal["csv", "json"]
    content: str = Field(min_length=1, max_length=131_072)


class StructuredDataOutput(Contract):
    rows: int
    columns: list[str]
    numeric_summary: dict[str, dict[str, float]]


class WebSearchInput(Contract):
    query: str = Field(min_length=2, max_length=240)
    max_results: int = Field(default=3, ge=1, le=5)


class WebSearchOutput(Contract):
    results: list[dict[str, str]]


UNIT_FACTORS: dict[str, tuple[str, float]] = {
    # length -> meters
    "m": ("length", 1.0),
    "meter": ("length", 1.0),
    "meters": ("length", 1.0),
    "km": ("length", 1000.0),
    "kilometer": ("length", 1000.0),
    "kilometers": ("length", 1000.0),
    "cm": ("length", 0.01),
    "mm": ("length", 0.001),
    "mi": ("length", 1609.344),
    "mile": ("length", 1609.344),
    "miles": ("length", 1609.344),
    "ft": ("length", 0.3048),
    "foot": ("length", 0.3048),
    "feet": ("length", 0.3048),
    "in": ("length", 0.0254),
    "inch": ("length", 0.0254),
    "inches": ("length", 0.0254),
    # mass -> grams
    "g": ("mass", 1.0),
    "gram": ("mass", 1.0),
    "grams": ("mass", 1.0),
    "kg": ("mass", 1000.0),
    "kilogram": ("mass", 1000.0),
    "kilograms": ("mass", 1000.0),
    "mg": ("mass", 0.001),
    "lb": ("mass", 453.59237),
    "lbs": ("mass", 453.59237),
    "pound": ("mass", 453.59237),
    "pounds": ("mass", 453.59237),
    "oz": ("mass", 28.349523125),
    # time -> seconds
    "s": ("time", 1.0),
    "sec": ("time", 1.0),
    "second": ("time", 1.0),
    "seconds": ("time", 1.0),
    "min": ("time", 60.0),
    "minute": ("time", 60.0),
    "minutes": ("time", 60.0),
    "hr": ("time", 3600.0),
    "hour": ("time", 3600.0),
    "hours": ("time", 3600.0),
    "day": ("time", 86400.0),
    "days": ("time", 86400.0),
    # data -> bytes (IEC/decimal SI clearly labeled)
    "b": ("data", 1.0),
    "byte": ("data", 1.0),
    "bytes": ("data", 1.0),
    "kb": ("data", 1000.0),
    "mb": ("data", 1_000_000.0),
    "gb": ("data", 1_000_000_000.0),
    "tb": ("data", 1_000_000_000_000.0),
    "kib": ("data", 1024.0),
    "mib": ("data", 1024.0**2),
    "gib": ("data", 1024.0**3),
    # speed -> m/s
    "m/s": ("speed", 1.0),
    "km/h": ("speed", 1000.0 / 3600.0),
    "kph": ("speed", 1000.0 / 3600.0),
    "mph": ("speed", 1609.344 / 3600.0),
}

TEMP_ALIASES = {
    "c": "C",
    "°c": "C",
    "celsius": "C",
    "f": "F",
    "°f": "F",
    "fahrenheit": "F",
    "k": "K",
    "kelvin": "K",
}


async def run_sympy_tool(
    symbolic: Symbolic, payload: dict[str, Any], deadline: float
) -> ToolInvocationResult:
    clock = perf_counter()
    try:
        parsed = SymbolicInput.model_validate(payload)
    except Exception:  # noqa: BLE001
        return ToolInvocationResult(
            tool_id="sympy",
            status="failed",
            error_code="invalid_input",
            wall_ms=(perf_counter() - clock) * 1000,
        )
    res = await symbolic.execute(
        parsed,
        ExecutionContext(deadline=deadline, budget=RunBudgetV1(), max_attempts=1),
    )
    wall = (perf_counter() - clock) * 1000
    if isinstance(res.output, SymbolicOutput):
        return ToolInvocationResult(
            tool_id="sympy",
            status="completed",
            output={"result": res.output.result},
            summary=f"SymPy {parsed.operation}({parsed.expression}) = {res.output.result}",
            wall_ms=wall,
        )
    return ToolInvocationResult(
        tool_id="sympy",
        status="failed",
        error_code=res.attempts[-1].error_code or "symbolic_failed",
        wall_ms=wall,
    )


async def run_calculator_tool(
    symbolic: Symbolic, payload: dict[str, Any], deadline: float
) -> ToolInvocationResult:
    clock = perf_counter()
    try:
        parsed = CalculatorInput.model_validate(payload)
    except Exception:  # noqa: BLE001
        return ToolInvocationResult(
            tool_id="calculator",
            status="failed",
            error_code="invalid_input",
            wall_ms=(perf_counter() - clock) * 1000,
        )
    expr = (
        parsed.expression.strip().replace("^", "**").replace("×", "*").replace("÷", "/")
    )
    expr = re.sub(r"(\d+(?:\.\d+)?)%", r"(\1/100)", expr)
    if re.fullmatch(r"[0-9+\-*/(). \t]+", expr) is None:
        return ToolInvocationResult(
            tool_id="calculator",
            status="failed",
            error_code="invalid_expression",
            wall_ms=(perf_counter() - clock) * 1000,
        )
    # Use integer-scaled expression if decimals appear, since symbolic_worker accepts integers.
    if "." in expr:
        # Safe pure numeric evaluation via AST whitelist with floats bounded
        import ast
        import operator

        ops = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.Pow: operator.pow,
        }
        try:
            tree = ast.parse(expr, mode="eval")
            if sum(1 for _ in ast.walk(tree)) > 48:
                raise OverflowError

            def ev(node: ast.AST, depth: int = 0) -> float:
                if depth > 10:
                    raise OverflowError
                if isinstance(node, ast.Constant) and isinstance(
                    node.value, (int, float)
                ):
                    if abs(node.value) > 1e12:
                        raise OverflowError
                    return float(node.value)
                if isinstance(node, ast.UnaryOp) and isinstance(
                    node.op, (ast.UAdd, ast.USub)
                ):
                    val = ev(node.operand, depth + 1)
                    return -val if isinstance(node.op, ast.USub) else val
                if isinstance(node, ast.BinOp) and type(node.op) in ops:
                    left, right = ev(node.left, depth + 1), ev(node.right, depth + 1)
                    if isinstance(node.op, ast.Pow) and abs(right) > 16:
                        raise OverflowError
                    res = ops[type(node.op)](left, right)
                    if not math.isfinite(res):
                        raise ValueError
                    return float(res)
                raise ValueError

            val = ev(tree.body)
            rendered = str(int(val)) if val.is_integer() else f"{val:.10g}"
            return ToolInvocationResult(
                tool_id="calculator",
                status="completed",
                output=CalculatorOutput(exact=rendered, numeric=val).model_dump(),
                summary=f"{parsed.expression} = {rendered}",
                wall_ms=(perf_counter() - clock) * 1000,
            )
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
            return ToolInvocationResult(
                tool_id="calculator",
                status="failed",
                error_code="invalid_expression",
                wall_ms=(perf_counter() - clock) * 1000,
            )
    sym_res = await run_sympy_tool(
        symbolic, {"operation": "arithmetic", "expression": expr}, deadline
    )
    if sym_res.status != "completed" or not sym_res.output:
        return sym_res.model_copy(update={"tool_id": "calculator"})
    exact = str(sym_res.output["result"])
    num = None
    try:
        if "/" in exact:
            n, d = exact.split("/", 1)
            num = float(n) / float(d)
        else:
            num = float(exact)
    except ValueError:
        pass
    return ToolInvocationResult(
        tool_id="calculator",
        status="completed",
        output=CalculatorOutput(exact=exact, numeric=num).model_dump(),
        summary=f"{parsed.expression} = {exact}",
        wall_ms=sym_res.wall_ms,
    )


async def run_unit_converter(
    payload: dict[str, Any], _deadline: float
) -> ToolInvocationResult:
    clock = perf_counter()
    try:
        parsed = UnitConvertInput.model_validate(payload)
    except Exception:  # noqa: BLE001
        return ToolInvocationResult(
            tool_id="unit_converter", status="failed", error_code="invalid_input"
        )
    src = parsed.from_unit.strip().lower()
    dst = parsed.to_unit.strip().lower()
    if src in TEMP_ALIASES and dst in TEMP_ALIASES:
        s, d = TEMP_ALIASES[src], TEMP_ALIASES[dst]
        v = parsed.value
        celsius = v if s == "C" else (v - 32.0) * 5.0 / 9.0 if s == "F" else v - 273.15
        result = (
            celsius
            if d == "C"
            else celsius * 9.0 / 5.0 + 32.0
            if d == "F"
            else celsius + 273.15
        )
        out = UnitConvertOutput(
            value=round(result, 6), unit=d, formula=f"{v} {s} -> {round(result, 6)} {d}"
        )
        return ToolInvocationResult(
            tool_id="unit_converter",
            status="completed",
            output=out.model_dump(),
            summary=out.formula,
            wall_ms=(perf_counter() - clock) * 1000,
        )
    if src in UNIT_FACTORS and dst in UNIT_FACTORS:
        cat_a, fac_a = UNIT_FACTORS[src]
        cat_b, fac_b = UNIT_FACTORS[dst]
        if cat_a == cat_b:
            result = parsed.value * fac_a / fac_b
            out = UnitConvertOutput(
                value=round(result, 8),
                unit=parsed.to_unit,
                formula=f"{parsed.value} {parsed.from_unit} = {round(result, 8)} {parsed.to_unit}",
            )
            return ToolInvocationResult(
                tool_id="unit_converter",
                status="completed",
                output=out.model_dump(),
                summary=out.formula,
                wall_ms=(perf_counter() - clock) * 1000,
            )
    return ToolInvocationResult(
        tool_id="unit_converter",
        status="failed",
        error_code="incompatible_units",
        wall_ms=(perf_counter() - clock) * 1000,
    )


async def run_datetime_tool(
    payload: dict[str, Any], _deadline: float
) -> ToolInvocationResult:
    clock = perf_counter()
    try:
        parsed = DateTimeInput.model_validate(payload)
        if parsed.operation == "now_utc":
            res = datetime.now(UTC).isoformat()
        elif parsed.operation == "diff_days":
            assert parsed.date_a and parsed.date_b
            a = datetime.fromisoformat(parsed.date_a)
            b = datetime.fromisoformat(parsed.date_b)
            res = str((b - a).days)
        elif parsed.operation == "add_days":
            assert parsed.date_a and parsed.days is not None
            a = datetime.fromisoformat(parsed.date_a)
            res = (a + timedelta(days=parsed.days)).date().isoformat()
        elif parsed.operation == "weekday":
            assert parsed.date_a
            a = datetime.fromisoformat(parsed.date_a)
            res = a.strftime("%A")
        else:
            raise ValueError("unsupported")
        return ToolInvocationResult(
            tool_id="datetime_calc",
            status="completed",
            output=DateTimeOutput(result=res).model_dump(),
            summary=f"DateTime {parsed.operation}: {res}",
            wall_ms=(perf_counter() - clock) * 1000,
        )
    except Exception:  # noqa: BLE001
        return ToolInvocationResult(
            tool_id="datetime_calc",
            status="failed",
            error_code="invalid_datetime_input",
            wall_ms=(perf_counter() - clock) * 1000,
        )


async def run_structured_data_tool(
    payload: dict[str, Any], _deadline: float
) -> ToolInvocationResult:
    clock = perf_counter()
    try:
        parsed = StructuredDataInput.model_validate(payload)
        rows_list: list[dict[str, Any]] = []
        columns: list[str] = []
        if parsed.format == "csv":
            reader = csv.DictReader(io.StringIO(parsed.content))
            columns = list(reader.fieldnames or [])[:32]
            for idx, row in enumerate(reader):
                if idx >= 1000:
                    break
                rows_list.append(row)
        else:
            loaded = json.loads(parsed.content)
            if isinstance(loaded, list):
                rows_list = [r for r in loaded[:1000] if isinstance(r, dict)]
                if rows_list:
                    columns = list(rows_list[0].keys())[:32]
            elif isinstance(loaded, dict):
                rows_list = [loaded]
                columns = list(loaded.keys())[:32]
        summary: dict[str, dict[str, float]] = {}
        for col in columns:
            vals: list[float] = []
            for row in rows_list:
                raw = row.get(col)
                if raw is None or raw == "":
                    continue
                try:
                    val = float(raw)
                    if math.isfinite(val):
                        vals.append(val)
                except (ValueError, TypeError):
                    pass
            if vals:
                summary[col] = {
                    "count": float(len(vals)),
                    "min": min(vals),
                    "max": max(vals),
                    "mean": round(mean(vals), 6),
                    "median": round(median(vals), 6),
                }
        out = StructuredDataOutput(
            rows=len(rows_list), columns=columns, numeric_summary=summary
        )
        return ToolInvocationResult(
            tool_id="structured_data",
            status="completed",
            output=out.model_dump(),
            summary=f"Analyzed {out.rows} rows across {len(columns)} columns",
            wall_ms=(perf_counter() - clock) * 1000,
        )
    except Exception:  # noqa: BLE001
        return ToolInvocationResult(
            tool_id="structured_data",
            status="failed",
            error_code="invalid_structured_data",
            wall_ms=(perf_counter() - clock) * 1000,
        )


async def run_web_search_tool(
    api_key: str | None,
    client: httpx.AsyncClient,
    payload: dict[str, Any],
    deadline: float,
) -> ToolInvocationResult:
    clock = perf_counter()
    if not api_key:
        return ToolInvocationResult(
            tool_id="web_search",
            status="unavailable",
            error_code="web_search_not_configured",
        )
    try:
        parsed = WebSearchInput.model_validate(payload)
    except Exception:  # noqa: BLE001
        return ToolInvocationResult(
            tool_id="web_search", status="failed", error_code="invalid_input"
        )
    try:
        async with asyncio.timeout_at(
            min(deadline, asyncio.get_running_loop().time() + 8.0)
        ):
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": api_key,
                    "query": parsed.query,
                    "max_results": parsed.max_results,
                    "search_depth": "basic",
                },
            )
        if not resp.is_success:
            return ToolInvocationResult(
                tool_id="web_search",
                status="failed",
                error_code=f"search_http_{resp.status_code}",
                wall_ms=(perf_counter() - clock) * 1000,
            )
        data = resp.json()
        cleaned = [
            {
                "title": str(item.get("title") or "")[:160],
                "url": str(item.get("url") or "")[:300],
                "snippet": str(item.get("content") or "")[:500],
            }
            for item in (data.get("results") or [])[: parsed.max_results]
            if isinstance(item, dict)
        ]
        return ToolInvocationResult(
            tool_id="web_search",
            status="completed",
            output=WebSearchOutput(results=cleaned).model_dump(),
            summary=f"Retrieved {len(cleaned)} web results",
            wall_ms=(perf_counter() - clock) * 1000,
        )
    except (TimeoutError, httpx.HTTPError, ValueError):
        return ToolInvocationResult(
            tool_id="web_search",
            status="failed",
            error_code="search_unavailable",
            wall_ms=(perf_counter() - clock) * 1000,
        )


def build_tool_schemas() -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    return {
        "sympy": (
            SymbolicInput.model_json_schema(),
            SymbolicOutput.model_json_schema(),
        ),
        "calculator": (
            CalculatorInput.model_json_schema(),
            CalculatorOutput.model_json_schema(),
        ),
        "unit_converter": (
            UnitConvertInput.model_json_schema(),
            UnitConvertOutput.model_json_schema(),
        ),
        "datetime_calc": (
            DateTimeInput.model_json_schema(),
            DateTimeOutput.model_json_schema(),
        ),
        "structured_data": (
            StructuredDataInput.model_json_schema(),
            StructuredDataOutput.model_json_schema(),
        ),
        "web_search": (
            WebSearchInput.model_json_schema(),
            WebSearchOutput.model_json_schema(),
        ),
    }


__all__ = [
    "ToolMetadata",
    "build_tool_schemas",
    "run_calculator_tool",
    "run_datetime_tool",
    "run_structured_data_tool",
    "run_sympy_tool",
    "run_unit_converter",
    "run_web_search_tool",
]
