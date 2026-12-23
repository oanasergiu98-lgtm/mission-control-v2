"""Local CLI smoke-test client for Mission Control v2 gRPC server."""

from __future__ import annotations

import asyncio
import grpc
from orchestrator.config import get_settings
from orchestrator.generated import mission_control_pb2 as pb
from orchestrator.generated import mission_control_pb2_grpc as pb_grpc


async def run_smoke_test(host: str | None = None, port: int | None = None, token: str | None = None) -> int:
    settings = get_settings()
    raw_host = host or settings.grpc_host
    if host is None and raw_host in ("0.0.0.0", "::"):
        raw_host = "127.0.0.1"
    target = f"{raw_host}:{port or settings.grpc_port}"
    auth_token = token if token is not None else settings.grpc_auth_token
    meta = [("authorization", f"Bearer {auth_token}")]

    async with grpc.aio.insecure_channel(target) as channel:
        stub = pb_grpc.MissionControlStub(channel)

        print(f"[1/6] Ping -> {target}")
        pong = await stub.Ping(pb.PingRequest(client_id="cli-test"), metadata=meta, timeout=5)
        print(
            f"      ok={pong.ok} ver={pong.server_version} redis={pong.redis_connected} sqlite={pong.sqlite_connected}"
        )

        print("[2/6] SendCommand + StreamEvents")
        ack = await stub.SendCommand(
            pb.CommandRequest(text="Verificare flux Faza 3", session_id="smoke-1", route=pb.TASK_ROUTE_ARCHITECTURE),
            metadata=meta,
            timeout=5,
        )
        print(f"      ack task_id={ack.task_id} status={pb.TaskStatus.Name(ack.status)}")

        statuses: list[str] = []
        stream = stub.StreamEvents(pb.StreamEventsRequest(task_id=ack.task_id), metadata=meta, timeout=10)
        async for evt in stream:
            st = pb.TaskStatus.Name(evt.status)
            statuses.append(st)
            print(f"      event [{st}] ({evt.source}): {evt.message}")
            if evt.status in (pb.TASK_STATUS_DONE, pb.TASK_STATUS_ERROR, pb.TASK_STATUS_CANCELLED):
                break
        assert "TASK_STATUS_DONE" in statuses, f"Expected DONE event, got {statuses}"

        print("[3/6] ControlChannel (bidirectional ping)")
        async def _req_iter():
            yield pb.ClientFrame(ping=pb.PingRequest(client_id="cli-bidi"))
            await asyncio.sleep(0.1)

        got_pong = False
        async for frame in stub.ControlChannel(_req_iter(), metadata=meta, timeout=5):
            if frame.WhichOneof("payload") == "pong":
                got_pong = frame.pong.ok
                print(f"      bidi pong ok={got_pong}")
                break
        assert got_pong, "Did not receive bidi pong"

        print("[4/6] GetTelemetry")
        tel = await stub.GetTelemetry(pb.TelemetryRequest(), metadata=meta, timeout=10)
        print(
            f"      host={tel.hostname} ram={tel.ram_percent}% gpu={tel.gpu.available} "
            f"({tel.gpu.name or 'N/A'}) comfy={tel.comfyui.online} q={tel.redis_queue_depth}"
        )

        print("[5/6] ListPosts & ListInbox")
        posts = await stub.ListPosts(pb.ListPostsRequest(), metadata=meta, timeout=5)
        inbox = await stub.ListInbox(pb.ListInboxRequest(), metadata=meta, timeout=5)
        print(f"      posts={len(posts.posts)} inbox={len(inbox.items)}")

        print("[6/6] ListApprovals")
        approvals = await stub.ListApprovals(pb.ListApprovalsRequest(), metadata=meta, timeout=5)
        print(f"      approvals={len(approvals.items)}")

    print("SMOKE_TEST_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_smoke_test()))
