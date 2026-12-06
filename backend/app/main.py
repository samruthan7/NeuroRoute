import asyncio
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import Error as DatabaseError

from backend.app.adapters.ollama import Ollama
from backend.app.adapters.registry import create_registry
from backend.app.api.benchmarks import router as benchmark_router
from backend.app.api.graphs import router as graph_router
from backend.app.api.host_resources import HostResourceCache
from backend.app.api.middleware import RequestBoundary
from backend.app.api.routes import health, router
from backend.app.auth.quota import WriteLimit
from backend.app.config import Settings, load_runtime
from backend.app.execution.graph_executor import GraphExecutor
from backend.app.execution.guard import ProcessGuard
from backend.app.execution.runs import Runs
from backend.app.persistence.database import Database
from backend.app.persistence.graphs import GraphStore
from backend.app.routing.service import Routing


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            config = settings if settings is not None else load_runtime()
        except ValueError:
            raise RuntimeError(
                "Invalid runtime configuration. Check the documented settings."
            ) from None
        with ProcessGuard() as guard:
            async with httpx.AsyncClient(
                base_url=config.ollama_base_url,
                timeout=httpx.Timeout(130, connect=3),
                trust_env=False,
            ) as client:
                ollama = Ollama(config, client, guard.marker)
                database = Database(config)
                if config.neuroroute_mode == "production":
                    tls_version = await database.production_tls_version()
                    logging.getLogger(__name__).info(
                        "Production database TLS verified. PostgreSQL protocol %s.",
                        tls_version,
                    )
                app.state.database = database
                if config.neuroroute_mode != "development":
                    app.state.write_limit = WriteLimit()
                app.state.host_resources = HostResourceCache()
                app.state.registry = create_registry(ollama)
                app.state.runs = Runs(database, ollama)
                app.state.routing = Routing(
                    app.state.runs,
                    app.state.registry,
                    config.routing_experimental_owners,
                )
                app.state.graph_store = GraphStore(database)
                app.state.graph_executor = GraphExecutor(
                    app.state.registry, app.state.runs.dispatch_lock
                )
                app.state.graph_lock = asyncio.Lock()
                app.state.graph_jobs = {}
                try:
                    yield
                finally:
                    jobs = tuple(app.state.graph_jobs.values())
                    for job in jobs:
                        job.cancel()
                    await asyncio.gather(*jobs, return_exceptions=True)
                    await app.state.runs.close()
                    await ollama.close()

    app = FastAPI(title="NeuroRoute", version="0.1.0", lifespan=lifespan)
    app.add_middleware(RequestBoundary)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"error": "invalid_request", "request_id": request.state.request_id},
            status_code=422,
        )

    @app.exception_handler(HTTPException)
    async def failure(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            {"error": exc.detail, "request_id": request.state.request_id},
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(DatabaseError)
    async def unavailable(request: Request, exc: DatabaseError) -> JSONResponse:
        return JSONResponse(
            {"error": "database_unavailable", "request_id": request.state.request_id},
            status_code=503,
        )

    app.include_router(health)
    app.include_router(graph_router, prefix="/api/v1")
    app.include_router(benchmark_router, prefix="/api/v1")
    app.include_router(router, prefix="/api/v1")
    app.include_router(router, prefix="/v1", include_in_schema=False)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        settings = load_runtime()
    except (ValueError, OSError):
        raise SystemExit(
            "Invalid runtime configuration. Check the deployment guide."
        ) from None
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings),
            host="0.0.0.0" if settings.neuroroute_mode == "container" else "127.0.0.1",
            port=8000,
            access_log=False,
            workers=1,
            timeout_graceful_shutdown=15,
            limit_concurrency=32,
            proxy_headers=False,
        )
    )
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        runner.run(server.serve())
    if not server.started:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
