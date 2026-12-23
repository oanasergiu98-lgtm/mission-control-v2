"""gRPC MissionControlServicer implementation (Phase 2 + Phase 3 complete)."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator
import grpc
from ai_router import AIRouter
from modules.social.approvals import execute_approved_item
from orchestrator import __version__, rpc_pc, rpc_social
from orchestrator.config import Settings
from orchestrator.db import Database, now_ms
from orchestrator.event_bus import EventBus, approval_dict_to_proto, event_dict_to_proto
from orchestrator.generated import mission_control_pb2 as pb
from orchestrator.generated import mission_control_pb2_grpc as pb_grpc
from orchestrator.queue import TaskQueue

_DECISION_TO_STATUS = {
    pb.APPROVAL_DECISION_APPROVE: pb.APPROVAL_STATUS_APPROVED,
    pb.APPROVAL_DECISION_EDIT_AND_APPROVE: pb.APPROVAL_STATUS_APPROVED,
    pb.APPROVAL_DECISION_REJECT: pb.APPROVAL_STATUS_REJECTED,
}


class MissionControlServicer(pb_grpc.MissionControlServicer):
    """Implements all MissionControl gRPC endpoints cleanly via modular handlers."""

    def __init__(
        self, settings: Settings, db: Database, queue: TaskQueue, event_bus: EventBus, ai_router: AIRouter
    ) -> None:
        self._settings = settings
        self._db = db
        self._queue = queue
        self._event_bus = event_bus
        self._ai_router = ai_router

    async def Ping(self, request: pb.PingRequest, context: grpc.aio.ServicerContext) -> pb.PingResponse:
        del request, context
        sqlite_ok = await self._db.health_check()
        return pb.PingResponse(
            ok=sqlite_ok,
            server_version=__version__,
            server_timestamp_ms=now_ms(),
            redis_connected=self._queue.redis_connected,
            sqlite_connected=sqlite_ok,
            active_gemini_model=self._settings.gemini_model,
            active_grok_model=self._settings.xai_model,
        )

    async def _enqueue_command(self, request: pb.CommandRequest) -> pb.CommandAck:
        task_id = request.task_id.strip() or f"task_{uuid.uuid4().hex[:12]}"
        job = {
            "task_id": task_id,
            "session_id": request.session_id.strip(),
            "text": request.text.strip(),
            "route": int(request.route),
            "provider": int(request.provider),
            "model_override": request.model_override.strip(),
            "attachment_paths": list(request.attachment_paths),
            "require_approval": bool(request.require_approval),
            "status": pb.TASK_STATUS_QUEUED,
        }
        await self._db.create_task(job)
        await self._event_bus.emit(
            task_id=task_id, session_id=job["session_id"], status=pb.TASK_STATUS_QUEUED,
            source="orchestrator", message=f"Comandă pusă în coadă: {job['text'][:80]}",
        )
        await self._queue.enqueue_task(job)
        return pb.CommandAck(task_id=task_id, status=pb.TASK_STATUS_QUEUED, message="Queued", timestamp_ms=now_ms())

    async def SendCommand(self, request: pb.CommandRequest, context: grpc.aio.ServicerContext) -> pb.CommandAck:
        if not request.text.strip():
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Command text cannot be empty.")
        return await self._enqueue_command(request)

    async def _cancel_task(self, task_id: str) -> pb.CommandAck:
        await self._queue.mark_cancelled(task_id)
        existing = await self._db.get_task(task_id)
        session_id = str(existing.get("session_id", "")) if existing else ""
        if existing:
            await self._db.update_task(task_id, status=pb.TASK_STATUS_CANCELLED)
        await self._event_bus.emit(
            task_id=task_id, session_id=session_id, status=pb.TASK_STATUS_CANCELLED,
            source="orchestrator", message="Task anulat la cererea clientului.",
        )
        return pb.CommandAck(task_id=task_id, status=pb.TASK_STATUS_CANCELLED, message="Cancelled", timestamp_ms=now_ms())

    async def CancelTask(self, request: pb.CancelTaskRequest, context: grpc.aio.ServicerContext) -> pb.CommandAck:
        if not request.task_id.strip():
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "task_id is required.")
        return await self._cancel_task(request.task_id.strip())

    async def StreamEvents(self, request: pb.StreamEventsRequest, context: grpc.aio.ServicerContext):
        seen_ids: set[str] = set()
        tid, sid = request.task_id.strip(), request.session_id.strip()
        for row in await self._db.list_events(task_id=tid, session_id=sid, since_timestamp_ms=int(request.since_timestamp_ms)):
            seen_ids.add(str(row["event_id"]))
            yield event_dict_to_proto(row)
        async for evt in self._event_bus.subscribe(task_id=tid, session_id=sid):
            eid = str(evt.get("event_id", ""))
            if eid in seen_ids:
                continue
            seen_ids.add(eid)
            yield event_dict_to_proto(evt)
            if context.done():
                break

    async def ControlChannel(
        self, request_iterator: AsyncIterator[pb.ClientFrame], context: grpc.aio.ServicerContext
    ) -> AsyncIterator[pb.ServerFrame]:
        out_q: asyncio.Queue[pb.ServerFrame | None] = asyncio.Queue()

        async def _forward_events() -> None:
            async for item in self._event_bus.subscribe(include_approvals=True):
                if item.get("__kind") == "approval_update":
                    await out_q.put(pb.ServerFrame(approval_update=approval_dict_to_proto(item["approval"])))
                else:
                    await out_q.put(pb.ServerFrame(event=event_dict_to_proto(item)))

        async def _consume_client() -> None:
            try:
                async for frame in request_iterator:
                    kind = frame.WhichOneof("payload")
                    if kind == "ping":
                        await out_q.put(pb.ServerFrame(pong=await self.Ping(frame.ping, context)))
                    elif kind == "command":
                        await out_q.put(pb.ServerFrame(ack=await self._enqueue_command(frame.command)))
                    elif kind == "cancel":
                        await out_q.put(pb.ServerFrame(ack=await self._cancel_task(frame.cancel.task_id)))
                    elif kind == "resolve_approval":
                        item = await self._resolve_approval_item(frame.resolve_approval)
                        if item is not None:
                            await out_q.put(pb.ServerFrame(approval_update=item))
                    elif kind == "pc_action":
                        res = await rpc_pc.handle_execute_pc_action(
                            self._settings, self._db, self._event_bus, frame.pc_action
                        )
                        await self._event_bus.emit(
                            status=pb.TASK_STATUS_DONE if res.ok else pb.TASK_STATUS_ERROR,
                            source="pc_action",
                            message=res.output or res.error,
                        )
            finally:
                await out_q.put(None)

        ev_task = asyncio.create_task(_forward_events())
        in_task = asyncio.create_task(_consume_client())
        try:
            while True:
                frame = await out_q.get()
                if frame is None:
                    break
                yield frame
        finally:
            ev_task.cancel()
            in_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.gather(ev_task, in_task, return_exceptions=True)

    async def ListApprovals(
        self, request: pb.ListApprovalsRequest, context: grpc.aio.ServicerContext
    ) -> pb.ListApprovalsResponse:
        del context
        rows = await self._db.list_approvals(status_filter=int(request.status_filter), limit=int(request.limit or 50))
        return pb.ListApprovalsResponse(items=[approval_dict_to_proto(r) for r in rows])

    async def _resolve_approval_item(self, request: pb.ResolveApprovalRequest) -> pb.ApprovalItem | None:
        status = _DECISION_TO_STATUS.get(request.decision)
        if status is None:
            return None
        row = await self._db.resolve_approval(
            approval_id=request.approval_id.strip(), status=status,
            edited_payload_json=request.edited_payload_json.strip(), note=request.note.strip(),
        )
        if row is None:
            return None
        if status == pb.APPROVAL_STATUS_APPROVED and row.get("kind") in ("social_post", "shell_command"):
            exec_res = await execute_approved_item(self._db, self._settings, row)
            await self._event_bus.emit(
                task_id=str(row.get("task_id", "")),
                status=pb.TASK_STATUS_DONE if exec_res.get("ok") else pb.TASK_STATUS_ERROR,
                source=f"approval:{row['kind']}", message=f"Executat după aprobare: {row['approval_id']}",
                payload=exec_res,
            )
        await self._event_bus.emit_approval_update(row)
        return approval_dict_to_proto(row)

    async def ResolveApproval(
        self, request: pb.ResolveApprovalRequest, context: grpc.aio.ServicerContext
    ) -> pb.ApprovalItem:
        if request.decision not in _DECISION_TO_STATUS:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Invalid approval decision.")
        item = await self._resolve_approval_item(request)
        if item is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, f"Approval not found: {request.approval_id}")
        return item

    # ---- Phase 3 RPCs (PC, STT, Social & Inbox) ----
    async def GetTelemetry(self, request, context):
        del request, context
        return await rpc_pc.handle_get_telemetry(self._settings, self._queue)

    async def StreamTelemetry(self, request, context):
        async for snap in rpc_pc.handle_stream_telemetry(self._settings, self._queue, request, context):
            yield snap

    async def CaptureScreenshot(self, request, context):
        del context
        async for chunk in rpc_pc.handle_capture_screenshot(request):
            yield chunk

    async def ExecutePCAction(self, request, context):
        del context
        return await rpc_pc.handle_execute_pc_action(self._settings, self._db, self._event_bus, request)

    async def TranscribeAudio(self, request_iterator, context):
        del context
        return await rpc_pc.handle_transcribe_audio(self._ai_router, self._enqueue_command, request_iterator)

    async def ListPosts(self, request, context):
        del context
        return await rpc_social.handle_list_posts(self._db, request)

    async def SyncInbox(self, request, context):
        del context
        return await rpc_social.handle_sync_inbox(self._db, self._settings, request)

    async def ListInbox(self, request, context):
        del context
        return await rpc_social.handle_list_inbox(self._db, request)

    async def ReplyInbox(self, request, context):
        del context
        return await rpc_social.handle_reply_inbox(self._db, self._settings, self._ai_router, request)
