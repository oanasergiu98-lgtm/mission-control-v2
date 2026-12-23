"""Tests for Redis queue task execution, StreamEvents, CancelTask, and bidirectional ControlChannel."""

from __future__ import annotations

import asyncio
from orchestrator.generated import mission_control_pb2 as pb
from tests.conftest import GrpcEnv


async def test_send_command_and_stream_events_lifecycle(grpc_env: GrpcEnv, stub) -> None:
    ack = await stub.SendCommand(
        pb.CommandRequest(text="Testeaza pipeline", session_id="s-life", route=pb.TASK_ROUTE_ARCHITECTURE),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert ack.status == pb.TASK_STATUS_QUEUED
    assert ack.task_id

    statuses: list[int] = []
    async for evt in stub.StreamEvents(
        pb.StreamEventsRequest(task_id=ack.task_id),
        metadata=grpc_env.meta,
        timeout=5,
    ):
        statuses.append(evt.status)
        if evt.status in (pb.TASK_STATUS_DONE, pb.TASK_STATUS_ERROR):
            break

    assert pb.TASK_STATUS_QUEUED in statuses
    assert pb.TASK_STATUS_RUNNING in statuses
    assert statuses[-1] == pb.TASK_STATUS_DONE


async def test_cancel_task_prevents_done(grpc_env: GrpcEnv, stub) -> None:
    await grpc_env.runtime.worker.stop()
    ack = await stub.SendCommand(
        pb.CommandRequest(text="De anulat", session_id="s-cancel"),
        metadata=grpc_env.meta,
        timeout=5,
    )
    cancel_ack = await stub.CancelTask(
        pb.CancelTaskRequest(task_id=ack.task_id),
        metadata=grpc_env.meta,
        timeout=5,
    )
    assert cancel_ack.status == pb.TASK_STATUS_CANCELLED

    job = await grpc_env.runtime.queue.dequeue_task(timeout=1.0)
    assert job is not None
    await grpc_env.runtime.worker.process_job(job)

    task_row = await grpc_env.runtime.db.get_task(ack.task_id)
    assert task_row is not None
    assert task_row["status"] == pb.TASK_STATUS_CANCELLED


async def test_control_channel_bidi_ping_and_command(grpc_env: GrpcEnv, stub) -> None:
    async def _client_frames():
        yield pb.ClientFrame(ping=pb.PingRequest(client_id="bidi-test"))
        await asyncio.sleep(0.05)
        yield pb.ClientFrame(
            command=pb.CommandRequest(text="Bidi cmd", session_id="s-bidi")
        )
        await asyncio.sleep(0.3)

    got_pong = False
    got_ack = False
    got_done = False

    async for frame in stub.ControlChannel(_client_frames(), metadata=grpc_env.meta, timeout=5):
        kind = frame.WhichOneof("payload")
        if kind == "pong":
            got_pong = frame.pong.ok
        elif kind == "ack":
            got_ack = frame.ack.status == pb.TASK_STATUS_QUEUED
        elif kind == "event" and frame.event.status == pb.TASK_STATUS_DONE:
            got_done = True
            break

    assert got_pong is True
    assert got_ack is True
    assert got_done is True
