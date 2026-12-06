"""Unit tests for NeuroRouteAgent, provider adapters, tools, routing, verification, and assistant API."""

import asyncio
import io
import json
import zipfile
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.app.agent import AgentRouter, InputAnalyzer, NeuroRouteAgent
from backend.app.agent.contracts import AgentTurnRequest
from backend.app.agent.router import BudgetAllocator
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.persistence.graphs import GraphStore
from backend.app.providers import (
    InferenceDelta,
    InferenceRequest,
    InferenceResult,
    ModelProviderRegistry,
    ProviderError,
)
from backend.app.providers.gemini import GeminiProvider
from backend.app.providers.openai_compat import OpenAICompatibleProvider
from backend.app.routing.service import Routing
from backend.app.tools import (
    ToolRegistry,
    chunk_text,
    detect_format,
    extract_document_text,
)


class _FakeRuns:
    def __init__(self, settings: Settings) -> None:
        self.ollama = type("OllamaStub", (), {"settings": settings})()
        self.dispatch_lock = asyncio.Lock()
        self.jobs: set[Any] = set()
        self.ollama_waiters = 0


def _test_settings(**overrides: Any) -> Settings:
    base = {
        "database_url": SecretStr(
            "postgresql://neuroroute_app:fixture@db.invalid/fixture?sslmode=require"
        ),
        "gemini_api_key": SecretStr("gemini-test-key"),
        "groq_api_key": SecretStr("groq-test-key"),
    }
    base.update(overrides)
    return Settings(**base)


def test_input_analyzer_detects_math_units_csv_and_complexity() -> None:
    analyzer = InputAnalyzer()

    math_res = analyzer.analyze(
        AgentTurnRequest(prompt="Solve x^2 - 5x + 6 = 0 and verify.")
    )
    assert math_res.task_category == "math_symbolic"
    assert any(t.tool_id == "sympy" for t in math_res.detected_tools)
    assert math_res.requires_verification is True

    unit_res = analyzer.analyze(AgentTurnRequest(prompt="Convert 42 miles to km"))
    assert any(t.tool_id == "unit_converter" for t in unit_res.detected_tools)

    csv_res = analyzer.analyze(
        AgentTurnRequest(prompt="month,rev\nJan,100\nFeb,200\nMar,300")
    )
    assert csv_res.task_category == "data_analysis"
    assert any(t.tool_id == "structured_data" for t in csv_res.detected_tools)

    ambig = analyzer.analyze(AgentTurnRequest(prompt="fix it"))
    assert ambig.ambiguity_detected is True


@pytest.mark.asyncio
async def test_builtin_tools_execute_deterministically() -> None:
    settings = _test_settings()
    async with httpx.AsyncClient() as client:
        tools = ToolRegistry(settings, client)
        deadline = asyncio.get_running_loop().time() + 10.0

        calc = await tools.invoke("calculator", {"expression": "18% * 2450"}, deadline)
        assert calc.status == "completed"
        assert calc.output and calc.output["exact"] == "441"

        unit = await tools.invoke(
            "unit_converter",
            {"value": 100.0, "from_unit": "C", "to_unit": "F"},
            deadline,
        )
        assert unit.status == "completed"
        assert unit.output and unit.output["value"] == 212.0

        dt = await tools.invoke(
            "datetime_calc",
            {"operation": "diff_days", "date_a": "2026-01-01", "date_b": "2026-01-11"},
            deadline,
        )
        assert dt.status == "completed"
        assert dt.output and dt.output["result"] == "10"

        data = await tools.invoke(
            "structured_data",
            {"format": "csv", "content": "a,b\n1,10\n2,20\n3,30"},
            deadline,
        )
        assert data.status == "completed"
        assert data.output and data.output["numeric_summary"]["b"]["mean"] == 20.0

        search = await tools.invoke("web_search", {"query": "NeuroRoute"}, deadline)
        assert search.status == "unavailable"


def test_document_extract_supports_txt_csv_docx_and_rejects_unsafe_xml() -> None:
    assert detect_format("notes.md") == "md"
    txt, _ = extract_document_text(b"Hello NeuroRoute\nLine 2", "txt")
    assert "NeuroRoute" in txt
    assert len(chunk_text(txt, chunk_size=100)) >= 1

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
            "<w:body><w:p><w:r><w:t>Docx paragraph</w:t></w:r></w:p></w:body></w:document>",
        )
    docx_text, meta = extract_document_text(buf.getvalue(), "docx")
    assert docx_text == "Docx paragraph"
    assert meta["format"] == "docx"

    bad_buf = io.BytesIO()
    with zipfile.ZipFile(bad_buf, "w") as zf:
        zf.writestr("word/document.xml", "<!DOCTYPE foo><w:document/>")
    with pytest.raises(ValueError, match="unsafe_xml_entity"):
        extract_document_text(bad_buf.getvalue(), "docx")


@pytest.mark.asyncio
async def test_openai_compat_and_gemini_adapters_with_mock_transport() -> None:
    def openai_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat/completions"):
            body = json.loads(request.content)
            if body.get("stream"):
                sse = (
                    'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\n'
                    'data: {"choices":[{"delta":{"content":"world"},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2}}\n\n'
                    "data: [DONE]\n\n"
                )
                return httpx.Response(
                    200,
                    content=sse.encode(),
                    headers={"content-type": "text/event-stream"},
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": "Hi"}, "finish_reason": "stop"}
                    ],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 1},
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(openai_handler)
    ) as oai_client:
        prov = OpenAICompatibleProvider(
            name="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key="test-key",
            client=oai_client,
        )
        req = InferenceRequest(
            messages=({"role": "user", "content": "Say hello"},)  # type: ignore[arg-type]
        )
        deltas = [d async for d in prov.stream_generate("llama-3.1-8b-instant", req)]
        assert deltas[-1].done and deltas[-1].result is not None
        assert deltas[-1].result.text == "Hello world"
        assert deltas[-1].result.input_tokens == 5
        assert deltas[-1].result.output_tokens == 2
        assert deltas[-1].result.load_ms is None

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == "g-key"
        if "batchEmbedContents" in request.url.path:
            return httpx.Response(200, json={"embeddings": [{"values": [0.1] * 384}]})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"parts": [{"text": "Gemini ok"}]},
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2},
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(gemini_handler)
    ) as gem_client:
        gem = GeminiProvider("g-key", gem_client)
        emb = await gem.embed("text-embedding-004", ["hello"], dimensions=384)
        assert emb.dimensions == 384 and len(emb.vectors[0]) == 384
        res = await gem.generate(
            "gemini-2.5-flash",
            InferenceRequest(messages=({"role": "user", "content": "Hi"},)),  # type: ignore[arg-type]
        )
        assert res.text == "Gemini ok"


@pytest.mark.asyncio
async def test_agent_orchestration_escalation_fallback_and_preview() -> None:
    settings = _test_settings()
    async with httpx.AsyncClient() as client:
        registry = ModelProviderRegistry(settings, None, client)
        tools = ToolRegistry(settings, client)

        class _StubProvider:
            name = "groq"

            def __init__(self, answer: str, fail_first: bool = False) -> None:
                self.answer = answer
                self.fail_first = fail_first
                self.calls = 0

            async def generate(
                self, model_name: str, request: InferenceRequest
            ) -> InferenceResult:
                self.calls += 1
                if self.fail_first and self.calls == 1:
                    raise ProviderError(
                        "rate_limited", "429", retryable=True, status_code=429
                    )
                return InferenceResult(
                    text=self.answer,
                    model=model_name,
                    provider="groq",
                    input_tokens=10,
                    output_tokens=5,
                    wall_ms=42.0,
                    raw_usage_available=True,
                )

            async def stream_generate(self, model_name: str, request: InferenceRequest):
                res = await self.generate(model_name, request)
                yield InferenceDelta(text=res.text, done=False)
                yield InferenceDelta(text="", done=True, result=res)

        class _FallbackProvider(_StubProvider):
            name = "gemini"

        registry.providers["groq"] = _StubProvider(
            "999", fail_first=True
        )  # wrong math answer after fallback!
        registry.providers["gemini"] = _FallbackProvider("999")

        routing_service = Routing(_FakeRuns(settings), None, frozenset())  # type: ignore[arg-type]
        agent = NeuroRouteAgent(
            provider_registry=registry,
            tool_registry=tools,
            router=AgentRouter(routing_service, registry),
            graph_store=GraphStore(None),  # type: ignore[arg-type]
        )

        # 1. Preview-only compiles graph without calling models
        preview_events = [
            ev
            async for ev in agent.run_stream(
                uuid4(),
                AgentTurnRequest(
                    prompt="Explain routing trees.", preview_only=True, mode="adaptive"
                ),
            )
        ]
        assert any(e.kind == "graph.compiled" for e in preview_events)
        assert (
            preview_events[-1].payload["telemetry"]["termination_reason"]
            == "preview_only"
        )

        # 2. Math question triggers provider fallback + symbolic correction escalation!
        events = [
            ev
            async for ev in agent.run_stream(
                uuid4(),
                AgentTurnRequest(prompt="Calculate 17 * 13 exactly.", mode="adaptive"),
            )
        ]
        kinds = [e.kind for e in events]
        assert "routing.evaluated" in kinds
        assert "tool.completed" in kinds
        assert "escalation.triggered" in kinds
        assert "graph.revised" in kinds
        final = events[-1]
        assert final.kind == "execution.completed"
        assert "221" in final.payload["answer"]
        assert final.payload["verification"]["status"] == "exact_verified"
        assert final.payload["telemetry"]["escalation_count"] >= 1


def test_routing_integrates_trained_phase2b_artifacts_with_honest_scope() -> None:
    settings = _test_settings()
    with httpx.Client() as _:
        pass

    async def _check() -> None:
        async with httpx.AsyncClient() as client:
            reg = ModelProviderRegistry(settings, None, client)
            routing_svc = Routing(_FakeRuns(settings), None, frozenset())  # type: ignore[arg-type]
            router = AgentRouter(routing_svc, reg)
            req = AgentTurnRequest(prompt="What is 2 + 2?", mode="adaptive")
            assessment = InputAnalyzer().analyze(req)
            budget = BudgetAllocator().allocate(req, assessment)
            summary = router.select_route(req, assessment, budget)
            assert summary.trained_estimator_participated is True
            assert summary.selected_component is not None
            assert all(
                c.prediction_scope == "original_qwen_reference_only"
                for c in summary.candidates
                if c.provider != "ollama"
            )

    asyncio.run(_check())


def test_guest_session_and_assistant_api_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.persistence.assistant import AssistantStore
    from backend.app.persistence.database import Database

    owner_a = uuid4()
    owner_b = uuid4()
    tokens: dict[str, UUID] = {}
    convs: dict[UUID, tuple[UUID, str]] = {}

    async def fake_authenticate(self: Database, token: str) -> UUID | None:
        return tokens.get(token)

    async def fake_provision(
        self: AssistantStore, *, subject: str, token: str, expires_at: datetime
    ) -> UUID:
        oid = owner_a if not tokens else owner_b
        tokens[token] = oid
        return oid

    async def fake_create_conv(
        self: AssistantStore, owner: UUID, *, title: str = "New"
    ) -> dict:
        cid = uuid4()
        convs[cid] = (owner, title)
        return {
            "id": cid,
            "title": title,
            "summary": None,
            "context_tokens_used": 0,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

    async def fake_list_conv(
        self: AssistantStore, owner: UUID, *, limit: int = 50
    ) -> list[dict]:
        return [
            {
                "id": cid,
                "title": title,
                "summary": None,
                "context_tokens_used": 0,
                "created_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            }
            for cid, (c_owner, title) in convs.items()
            if c_owner == owner
        ]

    monkeypatch.setattr(Database, "authenticate", fake_authenticate)
    monkeypatch.setattr(AssistantStore, "provision_guest", fake_provision)
    monkeypatch.setattr(AssistantStore, "create_conversation", fake_create_conv)
    monkeypatch.setattr(AssistantStore, "list_conversations", fake_list_conv)

    app = create_app(_test_settings())
    with TestClient(app) as client:
        st = client.get("/api/v1/assistant/status")
        assert st.status_code == 200
        assert st.json()["trained_estimators_available"] is True

        g1 = client.post("/api/v1/guest/session").json()
        g2 = client.post("/api/v1/guest/session").json()
        assert g1["workspace_id"] != g2["workspace_id"]

        created = client.post(
            "/api/v1/assistant/conversations",
            headers={"Authorization": f"Bearer {g1['token']}"},
            json={"title": "Guest A thread"},
        )
        assert created.status_code == 201

        list_a = client.get(
            "/api/v1/assistant/conversations",
            headers={"Authorization": f"Bearer {g1['token']}"},
        ).json()
        list_b = client.get(
            "/api/v1/assistant/conversations",
            headers={"Authorization": f"Bearer {g2['token']}"},
        ).json()
        assert len(list_a) == 1
        assert len(list_b) == 0


def test_embedding_space_id_separates_minilm_and_cloudflare_bge() -> None:
    from backend.app.persistence.graphs import embedding_space_id

    minilm = embedding_space_id("ollama", "all-minilm:l6-v2", 384)
    cf_bge = embedding_space_id("cloudflare", "@cf/baai/bge-small-en-v1.5", 384)
    assert minilm != cf_bge
    assert minilm == "ollama:all-minilm-l6-v2:d384"
    assert cf_bge == "cloudflare:cf-baai-bge-small-en-v1-5:d384"


def test_daily_quota_tracker_enforces_owner_and_global_limits() -> None:
    from backend.app.auth.quota import DailyQuotaTracker

    tracker = DailyQuotaTracker(per_owner_daily_requests=2, global_daily_neurons=300)
    owner_a = uuid4()
    owner_b = uuid4()
    assert tracker.check_and_reserve(owner_a, estimated_neurons=120) is None
    assert tracker.check_and_reserve(owner_a, estimated_neurons=120) is None
    assert (
        tracker.check_and_reserve(owner_a, estimated_neurons=120)
        == "owner_daily_quota_exceeded"
    )
    assert (
        tracker.check_and_reserve(owner_b, estimated_neurons=120)
        == "global_daily_quota_exceeded"
    )
    snap = tracker.snapshot()
    assert snap["global_neurons_used"] == 240
    assert snap["global_neurons_remaining"] == 60


def test_cloudflare_provider_registered_when_credentials_present() -> None:
    from backend.app.agent.verifier import VerificationEngine
    from backend.app.config import LocalSettings

    settings = LocalSettings(
        database_url="postgresql://user:pass@localhost:5432/neuroroute",
        neuroroute_cloud_mode="cloud_only",
        neuroroute_enable_nli=False,
        cloudflare_account_id="cf-acct-123",
        cloudflare_api_token=SecretStr("cf-token-xyz"),
    )

    async def _check() -> None:
        async with httpx.AsyncClient() as client:
            reg = ModelProviderRegistry(settings, None, client)
            ids = {m.id for m in reg.list_models()}
            assert {
                "cloud-fast-cf",
                "cloud-strong-cf",
                "cloud-vision-cf",
                "cloud-audio-cf",
                "cloud-embed-cf",
            }.issubset(ids)
            verifier = VerificationEngine(
                ToolRegistry(settings, client), nli_enabled=False
            )
            assert verifier.nli_enabled is False

    asyncio.run(_check())


def test_openai_compat_stream_preserves_numeric_tokens() -> None:
    import json

    from backend.app.providers.contracts import InferenceMessage, InferenceRequest
    from backend.app.providers.openai_compat import OpenAICompatibleProvider

    sse_lines = [
        'data: {"choices":[{"delta":{"content":"x="}}]}\n',
        'data: {"choices":[{"delta":{"content":0}}]}\n',
        'data: {"choices":[{"delta":{"content":", "}}]}\n',
        'data: {"choices":[{"delta":{"content":221},"finish_reason":"stop"}]}\n',
        "data: [DONE]\n",
    ]
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            content="".join(sse_lines).encode("utf-8"),
            headers={"content-type": "text/event-stream"},
        )
    )

    async def _run() -> str:
        async with httpx.AsyncClient(transport=transport) as client:
            prov = OpenAICompatibleProvider(
                name="cloudflare",
                base_url="https://api.cloudflare.com/client/v4/accounts/a/ai/v1",
                api_key="fixture",
                client=client,
            )
            req = InferenceRequest(
                messages=(InferenceMessage(role="user", content="test"),),
                max_output_tokens=32,
            )
            chunks: list[str] = []
            async for delta in prov.stream_generate("m", req):
                if delta.text:
                    chunks.append(delta.text)
            assert json.loads(json.dumps("".join(chunks))) == "x=0, 221"
            return "".join(chunks)

    assert asyncio.run(_run()) == "x=0, 221"


def test_persistent_symbolic_worker_handles_multiple_calls() -> None:
    from backend.app.adapters.contracts import ExecutionContext
    from backend.app.adapters.symbolic import Symbolic
    from backend.app.schemas import RunBudgetV1, SymbolicInput

    sym = Symbolic(persistent=True)

    async def _run() -> None:
        ctx = ExecutionContext(
            deadline=asyncio.get_running_loop().time() + 30.0,
            budget=RunBudgetV1(),
        )
        r1 = await sym.execute(
            SymbolicInput(operation="solve", expression="x**2 - 7*x + 12 = 0"), ctx
        )
        assert r1.output is not None
        assert r1.output.result == ["3", "4"]
        r2 = await sym.execute(
            SymbolicInput(operation="arithmetic", expression="17 * 13"), ctx
        )
        assert r2.output is not None
        assert r2.output.result == "221"
        sym._kill_proc()

    asyncio.run(_run())


def test_verification_citation_lexical_overlap_when_nli_disabled() -> None:
    from backend.app.agent.analyzer import InputAnalyzer
    from backend.app.agent.contracts import RetrievedCitation
    from backend.app.agent.verifier import VerificationEngine
    from backend.app.config import LocalSettings

    settings = LocalSettings(
        database_url="postgresql://user:pass@localhost:5432/neuroroute",
        neuroroute_enable_nli=False,
    )

    async def _run() -> None:
        async with httpx.AsyncClient() as client:
            verifier = VerificationEngine(
                ToolRegistry(settings, client), nli_enabled=False
            )
            req = AgentTurnRequest(
                prompt="What is the Zephyr-9 threshold?",
                document_ids=(uuid4(),),
            )
            assessment = InputAnalyzer().analyze(req)
            citations = (
                RetrievedCitation(
                    document_id=uuid4(),
                    chunk_id=uuid4(),
                    source="zephyr_note.txt",
                    excerpt="The Zephyr-9 thermal threshold is 74.5 Celsius.",
                    similarity=0.89,
                    retrieval_method="pgvector_cosine",
                ),
            )
            summary, trigger = await verifier.verify(
                request=req,
                assessment=assessment,
                answer="The Zephyr-9 thermal threshold is 74.5 Celsius.",
                tool_results=(),
                citations=citations,
                route_success_estimate=None,
                route_estimate_scope="original_qwen_reference_only",
                deadline=asyncio.get_running_loop().time() + 10.0,
            )
            assert trigger is None
            assert summary.status == "evidence_supported"
            assert summary.calibrated_answer_confidence is None
            assert any(
                f.verifier == "citation-lexical-overlap" for f in summary.findings
            )

    asyncio.run(_run())


def test_missing_experimental_data_abstains_without_fabricating_numbers() -> None:
    from backend.app.agent.analyzer import InputAnalyzer

    analyzer = InputAnalyzer()
    a1 = analyzer.analyze(
        AgentTurnRequest(
            prompt="Calculate the value of Planck's constant using available test data."
        )
    )
    assert a1.missing_data_detected is True
    a2 = analyzer.analyze(
        AgentTurnRequest(
            prompt="Compute the specific heat capacity from the lab measurements."
        )
    )
    assert a2.missing_data_detected is True
    # Providing numeric measurements or attaching a document must NOT falsely abstain
    a3 = analyzer.analyze(
        AgentTurnRequest(
            prompt="Compute resistance from the measurements: V = 12.0 V, I = 2.5 A."
        )
    )
    assert a3.missing_data_detected is False
    a4 = analyzer.analyze(
        AgentTurnRequest(
            prompt="Calculate Planck's constant using available test data.",
            document_ids=(uuid4(),),
        )
    )
    assert a4.missing_data_detected is False

    settings = _test_settings()

    async def _run_abstain() -> None:
        async with httpx.AsyncClient() as client:
            reg = ModelProviderRegistry(settings, None, client)
            tools = ToolRegistry(settings, client)
            routing_svc = Routing(_FakeRuns(settings), None, frozenset())  # type: ignore[arg-type]
            agent = NeuroRouteAgent(
                provider_registry=reg,
                tool_registry=tools,
                router=AgentRouter(routing_svc, reg),
                graph_store=GraphStore(None),  # type: ignore[arg-type]
            )
            events = [
                ev
                async for ev in agent.run_stream(
                    uuid4(),
                    AgentTurnRequest(
                        prompt="Compute the specific heat capacity from the lab measurements."
                    ),
                )
            ]
            assert events[-1].kind == "execution.abstained"
            assert (
                events[-1].payload["telemetry"]["termination_reason"]
                == "insufficient_evidence_abstained"
            )
            assert (
                events[-1].payload["verification"]["status"] == "insufficient_evidence"
            )
            assert "User-provided data" in events[-1].payload["answer"]

    asyncio.run(_run_abstain())


def test_quota_reconciliation_prevents_double_refunds_and_charges_zero_for_abstention() -> (
    None
):
    from backend.app.auth.quota import DailyQuotaTracker

    tracker = DailyQuotaTracker(per_owner_daily_requests=5, global_daily_neurons=500)
    owner = uuid4()

    async def _run() -> None:
        assert await tracker.reserve_guest_request(owner) is None
        assert tracker.neurons_used == 0

        res = await tracker.reserve_neurons("cloudflare", "cloud-fast-cf", "text")
        assert res is not None and res.reserved == 90
        assert tracker.neurons_used == 90

        # Release once -> back to 0; second release is a strict no-op (no double refund!)
        await res.release()
        assert tracker.neurons_used == 0
        await res.release()
        assert tracker.neurons_used == 0

        # Reconcile actual usage -> adjusts from 240 reserved down to 85 actual
        res2 = await tracker.reserve_neurons("cloudflare", "cloud-strong-cf", "text")
        assert res2 is not None and res2.reserved == 240
        assert tracker.neurons_used == 240
        await res2.reconcile(85)
        assert tracker.neurons_used == 85
        await res2.release()  # already settled -> no-op
        assert tracker.neurons_used == 85

        # Missing-data abstention and preview_only consume 0 Neurons
        settings = _test_settings()
        async with httpx.AsyncClient() as client:
            reg = ModelProviderRegistry(settings, None, client)
            tools = ToolRegistry(settings, client)
            routing_svc = Routing(_FakeRuns(settings), None, frozenset())  # type: ignore[arg-type]
            agent = NeuroRouteAgent(
                provider_registry=reg,
                tool_registry=tools,
                router=AgentRouter(routing_svc, reg),
                graph_store=GraphStore(None),  # type: ignore[arg-type]
            )
            abstain_events = [
                ev
                async for ev in agent.run_stream(
                    owner,
                    AgentTurnRequest(
                        prompt="Calculate Planck's constant using available test data."
                    ),
                    quota_tracker=tracker,
                )
            ]
            assert abstain_events[-1].kind == "execution.abstained"
            assert tracker.neurons_used == 85
            assert abstain_events[-1].payload["telemetry"]["neurons_reserved"] == 0
            assert abstain_events[-1].payload["telemetry"]["neurons_actual"] is None

    asyncio.run(_run())
