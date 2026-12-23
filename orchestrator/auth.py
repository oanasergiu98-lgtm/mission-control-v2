"""Async gRPC Bearer token authentication interceptor."""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable
from typing import Any
import grpc


def _extract_bearer_token(metadata: tuple[tuple[str, str], ...] | None) -> str:
    if not metadata:
        return ""
    for key, value in metadata:
        if key.lower() == "authorization":
            raw = str(value).strip()
            if raw.lower().startswith("bearer "):
                return raw[7:].strip()
            return raw
    return ""


def _build_abort_handler(
    request_streaming: bool,
    response_streaming: bool,
    message: str,
) -> grpc.RpcMethodHandler:
    async def _abort_unary(_request: Any, context: grpc.aio.ServicerContext) -> None:
        await context.abort(grpc.StatusCode.UNAUTHENTICATED, message)

    async def _abort_stream(_request: Any, context: grpc.aio.ServicerContext) -> Any:
        await context.abort(grpc.StatusCode.UNAUTHENTICATED, message)
        if False:  # pragma: no cover - keeps function an async generator
            yield None

    if request_streaming and response_streaming:
        return grpc.stream_stream_rpc_method_handler(_abort_stream)
    if request_streaming and not response_streaming:
        return grpc.stream_unary_rpc_method_handler(_abort_unary)
    if not request_streaming and response_streaming:
        return grpc.unary_stream_rpc_method_handler(_abort_stream)
    return grpc.unary_unary_rpc_method_handler(_abort_unary)


class BearerTokenInterceptor(grpc.aio.ServerInterceptor):
    """Validates `authorization: Bearer <token>` metadata using constant-time compare."""

    def __init__(self, expected_token: str) -> None:
        self._expected_token = (expected_token or "").strip()

    async def intercept_service(
        self,
        continuation: Callable[[grpc.HandlerCallDetails], Awaitable[grpc.RpcMethodHandler | None]],
        handler_call_details: grpc.HandlerCallDetails,
    ) -> grpc.RpcMethodHandler | None:
        handler = await continuation(handler_call_details)
        if handler is None:
            return None

        if not self._expected_token:
            return _build_abort_handler(
                handler.request_streaming,
                handler.response_streaming,
                "Server authentication token is not configured in .env.",
            )

        provided = _extract_bearer_token(handler_call_details.invocation_metadata)
        if not provided or not hmac.compare_digest(provided, self._expected_token):
            return _build_abort_handler(
                handler.request_streaming,
                handler.response_streaming,
                "Invalid or missing bearer token.",
            )

        return handler
