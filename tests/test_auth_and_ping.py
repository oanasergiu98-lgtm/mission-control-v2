"""Tests for Bearer token authentication and Ping RPC."""

from __future__ import annotations

import grpc
import pytest
from orchestrator.generated import mission_control_pb2 as pb
from tests.conftest import GrpcEnv


async def test_ping_missing_token_unauthenticated(stub) -> None:
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await stub.Ping(pb.PingRequest(client_id="no-auth"), timeout=5)
    assert exc_info.value.code() == grpc.StatusCode.UNAUTHENTICATED


async def test_ping_invalid_token_unauthenticated(stub) -> None:
    bad_meta = [("authorization", "Bearer wrong-token")]
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await stub.Ping(pb.PingRequest(client_id="bad-auth"), metadata=bad_meta, timeout=5)
    assert exc_info.value.code() == grpc.StatusCode.UNAUTHENTICATED


async def test_stream_events_missing_token_unauthenticated(stub) -> None:
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        async for _ in stub.StreamEvents(pb.StreamEventsRequest(), timeout=5):
            pass
    assert exc_info.value.code() == grpc.StatusCode.UNAUTHENTICATED


async def test_ping_valid_token_reports_health(grpc_env: GrpcEnv, stub) -> None:
    resp = await stub.Ping(pb.PingRequest(client_id="pytest"), metadata=grpc_env.meta, timeout=5)
    assert resp.ok is True
    assert resp.server_version == "2.0.0"
    assert resp.redis_connected is True
    assert resp.sqlite_connected is True
    assert resp.active_gemini_model == ""
    assert resp.active_grok_model == ""
