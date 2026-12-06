import asyncio
import json
import logging
from uuid import uuid4

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("neuroroute")
MAX_BODY = 16 * 1024
MAX_ASSISTANT_BODY = 8 * 1024 * 1024


class RequestBoundary:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        state["request_started"] = asyncio.get_running_loop().time()

        started = False

        async def outbound(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message.setdefault("headers", []).append(
                    (b"x-request-id", request_id.encode())
                )
                logger.info(
                    json.dumps(
                        {
                            "event": "http_response",
                            "status": message["status"],
                            "request_id": request_id,
                        }
                    )
                )
            await send(message)

        async def forward(input_stream: Receive) -> None:
            try:
                await self.app(scope, input_stream, outbound)
            except Exception:  # noqa: BLE001 - exception details can contain secrets
                if not started:
                    await JSONResponse(
                        {"error": "internal_error", "request_id": request_id},
                        500,
                    )(scope, input_stream, outbound)

        if scope["method"] != "POST":
            await forward(receive)
            return
        path = scope.get("path", "")
        max_bytes = (
            MAX_ASSISTANT_BODY if path.startswith("/api/v1/assistant/") else MAX_BODY
        )
        read_timeout = 15 if path.startswith("/api/v1/assistant/") else 5
        body = bytearray()
        try:
            async with asyncio.timeout(read_timeout):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > max_bytes:
                        await JSONResponse(
                            {"error": "body_too_large", "request_id": request_id}, 413
                        )(scope, receive, outbound)
                        return
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await JSONResponse(
                {"error": "body_timeout", "request_id": request_id}, 408
            )(scope, receive, outbound)
            return
        delivered = False

        async def buffered() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await forward(buffered)
