"""Background task worker consuming jobs from Redis/memory queue."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any
from ai_router import AIRequest, AIRouter, ProviderName, TaskRole
from orchestrator.config import Settings, get_settings
from orchestrator.db import Database
from orchestrator.event_bus import EventBus
from orchestrator.generated import mission_control_pb2 as pb
from orchestrator.queue import TaskQueue

logger = logging.getLogger("mission_control.worker")


def _route_to_role(route_val: int) -> TaskRole:
    if route_val == pb.TASK_ROUTE_ARCHITECTURE:
        return TaskRole.ARCHITECTURE
    if route_val == pb.TASK_ROUTE_SOCIAL:
        return TaskRole.SOCIAL
    if route_val == pb.TASK_ROUTE_INBOX:
        return TaskRole.INBOX
    return TaskRole.DEFAULT


def _proto_to_provider(provider_val: int) -> ProviderName:
    if provider_val == pb.AI_PROVIDER_GEMINI:
        return ProviderName.GEMINI
    if provider_val == pb.AI_PROVIDER_GROK:
        return ProviderName.GROK
    return ProviderName.AUTO


class TaskWorker:
    """Processes queued tasks using ai_router or clean step simulation."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        queue: TaskQueue,
        event_bus: EventBus,
        ai_router: AIRouter,
    ) -> None:
        self._settings = settings
        self._db = db
        self._queue = queue
        self._event_bus = event_bus
        self._ai_router = ai_router
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self.run_forever(), name="mc-task-worker")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(asyncio.shield(self._task), timeout=2.0)
            except asyncio.TimeoutError:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            except asyncio.CancelledError:
                pass
            self._task = None

    async def run_forever(self) -> None:
        logger.info("TaskWorker started.")
        while not self._stop_event.is_set():
            job = await self._queue.dequeue_task(timeout=0.25)
            if job is None:
                continue
            try:
                await self.process_job(job)
            except Exception as exc:
                task_id = str(job.get("task_id", ""))
                logger.exception("Task %s failed: %s", task_id, exc)
                await self._db.update_task(task_id, status=pb.TASK_STATUS_ERROR, error_message=str(exc))
                await self._event_bus.emit(
                    task_id=task_id,
                    session_id=str(job.get("session_id", "")),
                    status=pb.TASK_STATUS_ERROR,
                    level=pb.LOG_LEVEL_ERROR,
                    source="worker",
                    message=f"Eroare la execuție: {exc}",
                )

    async def process_job(self, job: dict[str, Any]) -> None:
        task_id = str(job["task_id"])
        session_id = str(job.get("session_id", ""))
        text = str(job.get("text", ""))
        route_val = int(job.get("route", 0))
        provider_val = int(job.get("provider", 0))
        model_override = str(job.get("model_override", ""))
        require_approval = bool(job.get("require_approval", False))

        if await self._queue.is_cancelled(task_id):
            await self._db.update_task(task_id, status=pb.TASK_STATUS_CANCELLED)
            await self._event_bus.emit(
                task_id=task_id,
                session_id=session_id,
                status=pb.TASK_STATUS_CANCELLED,
                source="worker",
                message="Task anulat înainte de execuție.",
            )
            return

        await self._db.update_task(task_id, status=pb.TASK_STATUS_RUNNING)
        await self._event_bus.emit(
            task_id=task_id,
            session_id=session_id,
            status=pb.TASK_STATUS_RUNNING,
            source="worker",
            message=f"Execuție pornită: {text[:80]}",
        )

        if require_approval:
            approval_id = f"apr_{uuid.uuid4().hex[:10]}"
            row = await self._db.create_approval(
                {
                    "approval_id": approval_id,
                    "task_id": task_id,
                    "kind": "command",
                    "platform": pb.SOCIAL_PLATFORM_UNSPECIFIED,
                    "summary": f"Aprobare necesară: {text[:120]}",
                    "payload_json": json.dumps({"text": text, "route": route_val}),
                    "status": pb.APPROVAL_STATUS_PENDING,
                }
            )
            await self._db.update_task(task_id, status=pb.TASK_STATUS_AWAITING_APPROVAL)
            await self._event_bus.emit(
                task_id=task_id,
                session_id=session_id,
                status=pb.TASK_STATUS_AWAITING_APPROVAL,
                source="worker",
                message=f"Așteaptă aprobare manuală ({approval_id}).",
                payload={"approval_id": approval_id},
            )
            await self._event_bus.emit_approval_update(row)
            return

        ai_req = AIRequest(
            prompt=text,
            role=_route_to_role(route_val),
            provider=_proto_to_provider(provider_val),
            model_override=model_override,
        )

        if self._ai_router.is_request_configured(ai_req):
            resp = await self._ai_router.generate(ai_req)
            if await self._queue.is_cancelled(task_id):
                return
            await self._db.update_task(task_id, status=pb.TASK_STATUS_DONE, result_text=resp.text)
            await self._event_bus.emit(
                task_id=task_id,
                session_id=session_id,
                status=pb.TASK_STATUS_DONE,
                source=f"ai_router:{resp.provider.value}",
                message=resp.text,
                payload={"model": resp.model, "prompt_tokens": resp.prompt_tokens, "output_tokens": resp.output_tokens},
            )
            return

        delay = max(0.0, float(self._settings.sim_step_delay))
        steps = [
            "Analizez comanda și verific ruta AI...",
            "Pregătesc contextul în orchestrator...",
            "Finalizare execuție simulată (configurează GEMINI/XAI în .env pentru răspuns AI real).",
        ]
        for msg in steps:
            if await self._queue.is_cancelled(task_id):
                await self._db.update_task(task_id, status=pb.TASK_STATUS_CANCELLED)
                return
            await self._event_bus.emit(
                task_id=task_id,
                session_id=session_id,
                status=pb.TASK_STATUS_RUNNING,
                source="worker:sim",
                message=msg,
            )
            if delay > 0:
                await asyncio.sleep(delay)

        summary = f"[SIM] Comanda procesată: {text}"
        await self._db.update_task(task_id, status=pb.TASK_STATUS_DONE, result_text=summary)
        await self._event_bus.emit(
            task_id=task_id,
            session_id=session_id,
            status=pb.TASK_STATUS_DONE,
            source="worker:sim",
            message=summary,
        )


async def _main() -> None:  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    db = Database(settings.sqlite_path)
    queue = TaskQueue(settings.redis_url, fallback_memory=settings.redis_fallback_memory)
    await db.connect()
    await queue.connect()
    bus = EventBus(db, queue)
    worker = TaskWorker(settings, db, queue, bus, AIRouter.from_settings(settings))
    try:
        await worker.run_forever()
    finally:
        await queue.close()
        await db.close()


if __name__ == "__main__":  # pragma: no cover
    asyncio.run(_main())
