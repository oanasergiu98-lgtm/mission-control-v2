"""gRPC RPC handlers for PC telemetry, screenshots, remote actions, and STT."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from ai_router import AIRouter
from modules.pc.control import (
    control_comfyui,
    execute_shell,
    lock_pc,
    remote_click,
    remote_key,
    remote_type,
)
from modules.pc.guardrails import is_command_blocked
from modules.pc.screenshot import capture_screen_jpeg, chunk_bytes
from modules.pc.telemetry import collect_telemetry
from modules.stt.transcriber import MAX_AUDIO_BYTES, transcribe_audio
from orchestrator.config import Settings
from orchestrator.db import Database, now_ms
from orchestrator.event_bus import EventBus
from orchestrator.generated import mission_control_pb2 as pb
from orchestrator.queue import TaskQueue


def telemetry_dict_to_proto(data: dict) -> pb.TelemetrySnapshot:
    gpu = data.get("gpu") or {}
    comfy = data.get("comfyui") or {}
    return pb.TelemetrySnapshot(
        hostname=str(data.get("hostname", "")),
        ram_used_gb=float(data.get("ram_used_gb", 0.0)),
        ram_total_gb=float(data.get("ram_total_gb", 0.0)),
        ram_percent=int(data.get("ram_percent", 0)),
        disk_free_gb=float(data.get("disk_free_gb", 0.0)),
        disk_total_gb=float(data.get("disk_total_gb", 0.0)),
        gpu=pb.GpuTelemetry(
            available=bool(gpu.get("available", False)),
            name=str(gpu.get("name", "")),
            utilization_pct=int(gpu.get("utilization_pct", 0)),
            vram_used_mb=int(gpu.get("vram_used_mb", 0)),
            vram_total_mb=int(gpu.get("vram_total_mb", 0)),
            temperature_c=int(gpu.get("temperature_c", 0)),
        ),
        comfyui=pb.ComfyStatus(
            online=bool(comfy.get("online", False)),
            running_count=int(comfy.get("running_count", 0)),
            pending_count=int(comfy.get("pending_count", 0)),
            url=str(comfy.get("url", "")),
        ),
        lan_ip=str(data.get("lan_ip", "")),
        tailscale_ip=str(data.get("tailscale_ip", "")),
        redis_queue_depth=int(data.get("redis_queue_depth", 0)),
        timestamp_ms=int(data.get("timestamp_ms", now_ms())),
    )


async def handle_get_telemetry(settings: Settings, queue: TaskQueue) -> pb.TelemetrySnapshot:
    depth = await queue.queue_depth()
    snap = await asyncio.to_thread(collect_telemetry, settings, depth)
    return telemetry_dict_to_proto(snap)


async def handle_stream_telemetry(
    settings: Settings,
    queue: TaskQueue,
    request: pb.TelemetryStreamRequest,
    context,
) -> AsyncIterator[pb.TelemetrySnapshot]:
    interval_s = max(0.5, float(request.interval_ms or 2000) / 1000.0)
    while not context.done():
        yield await handle_get_telemetry(settings, queue)
        await asyncio.sleep(interval_s)


async def handle_capture_screenshot(request: pb.ScreenshotRequest) -> AsyncIterator[pb.ScreenshotChunk]:
    jpeg_bytes, width, height = await asyncio.to_thread(
        capture_screen_jpeg,
        int(request.max_width or 1280),
        int(request.jpeg_quality or 75),
    )
    chunks = chunk_bytes(jpeg_bytes, chunk_size=65536)
    ts = now_ms()
    last_idx = len(chunks) - 1
    for idx, part in enumerate(chunks):
        yield pb.ScreenshotChunk(
            data=part,
            chunk_index=idx,
            is_last=(idx == last_idx),
            mime_type="image/jpeg",
            width=width,
            height=height,
            timestamp_ms=ts,
        )


async def handle_execute_pc_action(
    settings: Settings,
    db: Database,
    event_bus: EventBus,
    request: pb.PCActionRequest,
) -> pb.PCActionResponse:
    act = request.action
    try:
        if act == pb.PC_ACTION_LOCK_SCREEN:
            res = await asyncio.to_thread(lock_pc)
            return pb.PCActionResponse(ok=True, output=res["message"])
        if act in (pb.PC_ACTION_COMFY_START, pb.PC_ACTION_COMFY_INTERRUPT, pb.PC_ACTION_COMFY_FREE_VRAM):
            mapping = {
                pb.PC_ACTION_COMFY_START: "start",
                pb.PC_ACTION_COMFY_INTERRUPT: "interrupt",
                pb.PC_ACTION_COMFY_FREE_VRAM: "free_vram",
            }
            res = await asyncio.to_thread(control_comfyui, mapping[act], settings)
            return pb.PCActionResponse(ok=bool(res.get("ok")), output=str(res.get("message", "")))
        if act == pb.PC_ACTION_KEY_PRESS:
            res = await asyncio.to_thread(remote_key, request.argument)
            return pb.PCActionResponse(ok=True, output=f"Key sent: {res['key']}")
        if act == pb.PC_ACTION_CLICK:
            res = await asyncio.to_thread(remote_click, int(request.x), int(request.y))
            return pb.PCActionResponse(ok=True, output=f"Clicked ({res['x']}, {res['y']})")
        if act == pb.PC_ACTION_TYPE_TEXT:
            res = await asyncio.to_thread(remote_type, request.argument)
            return pb.PCActionResponse(ok=True, output=f"Typed {res['chars']} chars")
        if act == pb.PC_ACTION_RUN_SHELL:
            cmd = request.argument.strip()
            blocked = is_command_blocked(cmd)
            if blocked:
                return pb.PCActionResponse(ok=False, error=blocked)
            if not settings.auto_approve_commands:
                apr_id = f"apr_{uuid.uuid4().hex[:10]}"
                row = await db.create_approval(
                    {
                        "approval_id": apr_id,
                        "task_id": "",
                        "kind": "shell_command",
                        "platform": pb.SOCIAL_PLATFORM_UNSPECIFIED,
                        "summary": f"Comandă shell: {cmd[:120]}",
                        "payload_json": json.dumps({"command": cmd}),
                        "status": pb.APPROVAL_STATUS_PENDING,
                    }
                )
                await event_bus.emit_approval_update(row)
                return pb.PCActionResponse(ok=True, output="Așteaptă aprobare", approval_id=apr_id)
            res = await asyncio.to_thread(execute_shell, cmd)
            return pb.PCActionResponse(
                ok=bool(res.get("ok")),
                output=str(res.get("stdout", "")),
                error=str(res.get("stderr", "")),
            )
        return pb.PCActionResponse(ok=False, error="Acțiune PC necunoscută.")
    except Exception as exc:
        return pb.PCActionResponse(ok=False, error=str(exc))


async def handle_transcribe_audio(
    ai_router: AIRouter,
    enqueue_fn: Callable[[pb.CommandRequest], Awaitable[pb.CommandAck]],
    request_iterator: AsyncIterator[pb.AudioChunk],
) -> pb.TranscribeResponse:
    buf = bytearray()
    mime_type = "audio/mp4"
    lang_hint = "ro"
    auto_dispatch = False
    session_id = ""

    async for chunk in request_iterator:
        if chunk.data:
            buf.extend(chunk.data)
            if len(buf) > MAX_AUDIO_BYTES:
                return pb.TranscribeResponse(ok=False, error="Audio depășește limita de 12MB.")
        if chunk.mime_type:
            mime_type = chunk.mime_type
        if chunk.language_hint:
            lang_hint = chunk.language_hint
        if chunk.auto_dispatch:
            auto_dispatch = True
        if chunk.session_id:
            session_id = chunk.session_id

    try:
        res = await transcribe_audio(bytes(buf), mime_type=mime_type, language_hint=lang_hint, ai_router=ai_router)
        text = str(res.get("text", "")).strip()
        dispatched_id = ""
        if auto_dispatch and text:
            ack = await enqueue_fn(pb.CommandRequest(text=text, session_id=session_id))
            dispatched_id = ack.task_id
        return pb.TranscribeResponse(ok=True, text=text, dispatched_task_id=dispatched_id)
    except Exception as exc:
        return pb.TranscribeResponse(ok=False, error=str(exc))
