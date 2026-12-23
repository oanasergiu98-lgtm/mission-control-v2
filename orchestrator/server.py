"""Async gRPC server runtime and CLI entrypoint for Mission Control v2."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any
import grpc
from ai_router import AIRouter
from orchestrator.auth import BearerTokenInterceptor
from orchestrator.config import Settings, get_settings
from orchestrator.db import Database
from orchestrator.event_bus import EventBus
from orchestrator.generated import mission_control_pb2_grpc as pb_grpc
from orchestrator.queue import TaskQueue
from orchestrator.servicer import MissionControlServicer
from orchestrator.worker import TaskWorker

logger = logging.getLogger("mission_control.server")


@dataclass
class ServerRuntime:
    server: grpc.aio.Server
    port: int
    db: Database
    queue: TaskQueue
    event_bus: EventBus
    worker: TaskWorker
    ai_router: AIRouter

    async def shutdown(self) -> None:
        await self.worker.stop()
        await self.server.stop(grace=2.0)
        await self.queue.close()
        await self.db.close()


async def build_runtime(
    settings: Settings,
    *,
    redis_client: Any | None = None,
    ai_router: AIRouter | None = None,
) -> ServerRuntime:
    db = Database(settings.sqlite_path)
    await db.connect()

    queue = TaskQueue(
        redis_url=settings.redis_url,
        fallback_memory=settings.redis_fallback_memory,
        redis_client=redis_client,
    )
    await queue.connect()

    event_bus = EventBus(db=db, queue=queue)
    router = ai_router or AIRouter.from_settings(settings)
    worker = TaskWorker(settings=settings, db=db, queue=queue, event_bus=event_bus, ai_router=router)

    server = grpc.aio.server(interceptors=[BearerTokenInterceptor(settings.grpc_auth_token)])
    pb_grpc.add_MissionControlServicer_to_server(
        MissionControlServicer(
            settings=settings,
            db=db,
            queue=queue,
            event_bus=event_bus,
            ai_router=router,
        ),
        server,
    )
    bound_port = server.add_insecure_port(f"{settings.grpc_host}:{settings.grpc_port}")
    await server.start()

    if settings.embed_worker:
        worker.start()

    logger.info(
        "Mission Control v2 gRPC listening on %s:%s (redis=%s, embed_worker=%s)",
        settings.grpc_host,
        bound_port,
        queue.redis_connected,
        settings.embed_worker,
    )
    return ServerRuntime(
        server=server,
        port=bound_port,
        db=db,
        queue=queue,
        event_bus=event_bus,
        worker=worker,
        ai_router=router,
    )


async def serve() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    runtime = await build_runtime(settings)
    try:
        await runtime.server.wait_for_termination()
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("Shutting down Mission Control v2...")
    finally:
        await runtime.shutdown()


if __name__ == "__main__":
    asyncio.run(serve())
