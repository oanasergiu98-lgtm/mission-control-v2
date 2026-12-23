"""Tests for PC telemetry, screenshot streaming, PC actions/guardrails, and STT."""

from __future__ import annotations

from orchestrator import rpc_pc
from orchestrator.generated import mission_control_pb2 as pb
from tests.conftest import GrpcEnv


async def test_get_and_stream_telemetry(grpc_env: GrpcEnv, stub) -> None:
    snap = await stub.GetTelemetry(pb.TelemetryRequest(), metadata=grpc_env.meta, timeout=10)
    assert snap.hostname
    assert snap.disk_total_gb > 0
    assert snap.comfyui.url.startswith("http")
    assert snap.redis_queue_depth >= 0

    received = []
    async for item in stub.StreamTelemetry(
        pb.TelemetryStreamRequest(interval_ms=500),
        metadata=grpc_env.meta,
        timeout=10,
    ):
        received.append(item)
        if len(received) >= 2:
            break
    assert len(received) == 2


async def test_capture_screenshot_chunks_reassemble(grpc_env: GrpcEnv, stub, monkeypatch) -> None:
    fake_jpeg = b"\xff\xd8\xff\xe0" + (b"A" * 150_000)

    def _fake_capture(max_width: int = 1280, quality: int = 75):
        del max_width, quality
        return fake_jpeg, 1280, 720

    monkeypatch.setattr(rpc_pc, "capture_screen_jpeg", _fake_capture)

    chunks = [
        c
        async for c in stub.CaptureScreenshot(
            pb.ScreenshotRequest(max_width=1280, jpeg_quality=75),
            metadata=grpc_env.meta,
            timeout=5,
        )
    ]
    assert len(chunks) == 3
    assert chunks[0].chunk_index == 0 and chunks[0].is_last is False
    assert chunks[1].chunk_index == 1 and chunks[1].is_last is False
    assert chunks[2].chunk_index == 2 and chunks[2].is_last is True
    assert b"".join(c.data for c in chunks) == fake_jpeg
    assert chunks[0].width == 1280 and chunks[0].height == 720


async def test_execute_pc_actions_guardrails_and_approval(grpc_env: GrpcEnv, stub) -> None:
    blocked = await stub.ExecutePCAction(
        pb.PCActionRequest(action=pb.PC_ACTION_RUN_SHELL, argument="format c:"),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert blocked.ok is False
    assert "blocată" in blocked.error.lower()

    needs_apr = await stub.ExecutePCAction(
        pb.PCActionRequest(action=pb.PC_ACTION_RUN_SHELL, argument="echo hello"),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert needs_apr.ok is True
    assert needs_apr.approval_id.startswith("apr_")

    bad_key = await stub.ExecutePCAction(
        pb.PCActionRequest(action=pb.PC_ACTION_KEY_PRESS, argument="not_allowed_key"),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert bad_key.ok is False


async def test_transcribe_audio_dry_run_and_auto_dispatch(grpc_env: GrpcEnv, stub) -> None:
    async def _audio_stream(auto_dispatch: bool):
        yield pb.AudioChunk(data=b"chunk1-", mime_type="audio/mp4", language_hint="ro")
        yield pb.AudioChunk(
            data=b"chunk2",
            mime_type="audio/mp4",
            language_hint="ro",
            auto_dispatch=auto_dispatch,
            session_id="stt-s1",
        )

    res_dry = await stub.TranscribeAudio(_audio_stream(False), metadata=grpc_env.meta, timeout=5)
    assert res_dry.ok is True
    assert "DEMO STT" in res_dry.text
    assert res_dry.dispatched_task_id == ""

    res_auto = await stub.TranscribeAudio(_audio_stream(True), metadata=grpc_env.meta, timeout=5)
    assert res_auto.ok is True
    assert res_auto.dispatched_task_id.startswith("task_")
