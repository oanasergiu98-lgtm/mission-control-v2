"""Shared pytest fixtures for Mission Control v2 gRPC tests."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator
import fakeredis.aioredis
import grpc
import pytest
from orchestrator.config import Settings
from orchestrator.generated import mission_control_pb2_grpc as pb_grpc
from orchestrator.server import ServerRuntime, build_runtime

TEST_TOKEN = "test-secret-token-12345"


@dataclass
class GrpcEnv:
    runtime: ServerRuntime
    target: str
    token: str
    meta: list[tuple[str, str]]


@pytest.fixture
async def grpc_env(tmp_path: Path) -> AsyncIterator[GrpcEnv]:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        grpc_host="127.0.0.1",
        grpc_port=0,
        grpc_auth_token=TEST_TOKEN,
        redis_fallback_memory=False,
        embed_worker=True,
        sim_step_delay=0.01,
        sqlite_path=str(tmp_path / "test_mc.db"),
        gemini_api_key="",
        gemini_model="",
        gemini_stt_model="",
        xai_api_key="",
        xai_model="",
    )
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    runtime = await build_runtime(settings, redis_client=fake_redis)
    env = GrpcEnv(
        runtime=runtime,
        target=f"127.0.0.1:{runtime.port}",
        token=TEST_TOKEN,
        meta=[("authorization", f"Bearer {TEST_TOKEN}")],
    )
    try:
        yield env
    finally:
        await runtime.shutdown()


@pytest.fixture
async def stub(grpc_env: GrpcEnv) -> AsyncIterator[pb_grpc.MissionControlStub]:
    async with grpc.aio.insecure_channel(grpc_env.target) as channel:
        yield pb_grpc.MissionControlStub(channel)
