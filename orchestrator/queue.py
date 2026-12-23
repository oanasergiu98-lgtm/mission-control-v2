"""Redis task queue and Pub/Sub wrapper with optional in-memory fallback."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from redis.asyncio import Redis

logger = logging.getLogger("mission_control.queue")

TASKS_KEY = "mc:tasks"
CANCELLED_KEY = "mc:cancelled"
EVENTS_CHANNEL = "mc:events"


class TaskQueue:
    """Async Redis queue/pubsub with explicit fallback status reporting."""

    def __init__(
        self,
        redis_url: str = "redis://127.0.0.1:6379/0",
        fallback_memory: bool = True,
        redis_client: Any | None = None,
    ) -> None:
        self._redis_url = redis_url
        self._fallback_memory = fallback_memory
        self._redis: Any | None = redis_client
        self._using_redis = False
        self._mem_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._mem_cancelled: set[str] = set()
        self._mem_subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    @property
    def redis_connected(self) -> bool:
        return self._using_redis

    async def connect(self) -> bool:
        if self._redis is None:
            self._redis = Redis.from_url(self._redis_url, decode_responses=True, socket_connect_timeout=1.5)
        try:
            ok = await self._redis.ping()
            if ok:
                self._using_redis = True
                logger.info("Connected to Redis queue at %s", self._redis_url)
                return True
        except Exception as exc:
            if not self._fallback_memory:
                raise RuntimeError(f"Redis unavailable and fallback disabled: {exc}") from exc
            logger.warning("Redis unavailable (%s). Using in-memory fallback queue.", exc)
        self._using_redis = False
        return False

    async def close(self) -> None:
        if self._redis is not None:
            close_fn = getattr(self._redis, "aclose", None) or getattr(self._redis, "close", None)
            if close_fn is not None:
                res = close_fn()
                if asyncio.iscoroutine(res):
                    await res
        self._using_redis = False

    async def enqueue_task(self, payload: dict[str, Any]) -> None:
        if self._using_redis and self._redis is not None:
            await self._redis.rpush(TASKS_KEY, json.dumps(payload))
        else:
            await self._mem_queue.put(payload)

    async def dequeue_task(self, timeout: float = 1.0) -> dict[str, Any] | None:
        if self._using_redis and self._redis is not None:
            item = await self._redis.blpop(TASKS_KEY, timeout=max(1, int(timeout)))
            if not item:
                return None
            _, raw = item
            return json.loads(raw)
        try:
            return await asyncio.wait_for(self._mem_queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            return None

    async def queue_depth(self) -> int:
        if self._using_redis and self._redis is not None:
            return int(await self._redis.llen(TASKS_KEY))
        return self._mem_queue.qsize()

    async def mark_cancelled(self, task_id: str) -> None:
        if self._using_redis and self._redis is not None:
            await self._redis.sadd(CANCELLED_KEY, task_id)
        else:
            self._mem_cancelled.add(task_id)

    async def is_cancelled(self, task_id: str) -> bool:
        if self._using_redis and self._redis is not None:
            return bool(await self._redis.sismember(CANCELLED_KEY, task_id))
        return task_id in self._mem_cancelled

    async def publish_event(self, event: dict[str, Any]) -> None:
        if self._using_redis and self._redis is not None:
            await self._redis.publish(EVENTS_CHANNEL, json.dumps(event))
            return
        for sub in list(self._mem_subscribers):
            sub.put_nowait(event)

    async def subscribe_events(self) -> AsyncIterator[dict[str, Any]]:
        if self._using_redis and self._redis is not None:
            pubsub = self._redis.pubsub()
            await pubsub.subscribe(EVENTS_CHANNEL)
            try:
                async for message in pubsub.listen():
                    if message and message.get("type") == "message":
                        yield json.loads(message["data"])
            finally:
                await pubsub.unsubscribe(EVENTS_CHANNEL)
                close_fn = getattr(pubsub, "aclose", None) or getattr(pubsub, "close", None)
                if close_fn is not None:
                    res = close_fn()
                    if asyncio.iscoroutine(res):
                        await res
            return

        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._mem_subscribers.add(q)
        try:
            while True:
                yield await q.get()
        finally:
            self._mem_subscribers.discard(q)
