"""Bridge connecting Mission Control PC server to the local Antigravity ConversationService."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
import httpx

DEFAULT_BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"


class AntigravityBridge:
    """Dispatches prompts to a local Antigravity conversation and reads the final reply."""

    def __init__(
        self,
        ls_address: str,
        csrf_token: str,
        *,
        model: str = "flash",
        brain_dir: Path | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.ls_address = ls_address.strip().rstrip("/")
        self.csrf_token = csrf_token.strip()
        self.model = model.strip() or "flash"
        self.brain_dir = brain_dir or DEFAULT_BRAIN_DIR
        self._client = client

    @property
    def configured(self) -> bool:
        return bool(self.ls_address and self.csrf_token)

    @classmethod
    def from_env(
        cls,
        *,
        model: str = "flash",
        brain_dir: Path | None = None,
    ) -> AntigravityBridge:
        return cls(
            ls_address=os.environ.get("ANTIGRAVITY_LS_ADDRESS", ""),
            csrf_token=os.environ.get("ANTIGRAVITY_CSRF_TOKEN", ""),
            model=model,
            brain_dir=brain_dir,
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": self.csrf_token,
        }

    def _url(self, method: str) -> str:
        base = self.ls_address if self.ls_address.startswith("http") else f"http://{self.ls_address}"
        return f"{base}/product.v1.ConversationService/{method}"

    async def _post(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Antigravity Bridge nu are ANTIGRAVITY_LS_ADDRESS / CSRF_TOKEN.")
        if self._client is not None:
            resp = await self._client.post(self._url(method), headers=self._headers(), json=payload, timeout=30.0)
            resp.raise_for_status()
            return resp.json()
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(self._url(method), headers=self._headers(), json=payload)
            resp.raise_for_status()
            return resp.json()

    async def create_conversation(
        self,
        *,
        title: str,
        prompt: str,
        tags: list[str] | None = None,
    ) -> str:
        body: dict[str, Any] = {
            "title": title[:80] or "Mission Control Task",
            "model": self.model,
            "tags": tags or ["mission-control", "mobile"],
            "prompt": [{"text": prompt}],
        }
        data = await self._post("CreateConversation", body)
        conv = data.get("conversation") or {}
        cid = str(conv.get("id") or data.get("id") or "").strip()
        if not cid:
            raise RuntimeError("Antigravity nu a returnat conversation id.")
        return cid

    async def get_conversation(self, conversation_id: str) -> dict[str, Any]:
        data = await self._post("GetConversation", {"conversationId": conversation_id})
        return data.get("conversation") or data

    async def archive_conversation(self, conversation_id: str) -> None:
        await self._post(
            "UpdateConversation",
            {"conversationId": conversation_id, "annotations": {"archived": True}},
        )

    def read_last_reply(self, conversation_id: str) -> str:
        log_path = self.brain_dir / conversation_id / ".system_generated" / "logs" / "transcript.jsonl"
        if not log_path.exists():
            return ""
        last_reply = ""
        try:
            with log_path.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    raw = line.strip()
                    if not raw:
                        continue
                    try:
                        item = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    if (
                        item.get("source") == "MODEL"
                        and item.get("type") == "PLANNER_RESPONSE"
                        and isinstance(item.get("content"), str)
                        and item["content"].strip()
                    ):
                        last_reply = item["content"].strip()
        except OSError:
            return ""
        return last_reply

    async def stream_execute(
        self,
        *,
        title: str,
        prompt: str,
        tags: list[str] | None = None,
        poll_interval: float = 2.0,
        timeout_sec: float = 180.0,
        auto_archive: bool = True,
    ) -> AsyncIterator[dict[str, Any]]:
        """Create an Antigravity conversation and yield progress + final reply events."""
        cid = await self.create_conversation(title=title, prompt=prompt, tags=tags)
        yield {
            "type": "status",
            "stage": "antigravity",
            "message": f"Antigravity pe PC execută comanda ({cid[:8]})...",
            "conversation_id": cid,
        }

        deadline = time.monotonic() + timeout_sec
        last_state = ""
        while time.monotonic() < deadline:
            await asyncio.sleep(poll_interval)
            info = await self.get_conversation(cid)
            state = str((info.get("state") or {}).get("runState") or "")
            if state and state != last_state:
                last_state = state
                if state == "RUN_STATE_RUNNING":
                    yield {
                        "type": "status",
                        "stage": "antigravity",
                        "message": "Antigravity lucrează pe PC...",
                        "conversation_id": cid,
                    }
            reply = self.read_last_reply(cid)
            if state == "RUN_STATE_IDLE" and reply:
                if auto_archive:
                    try:
                        await self.archive_conversation(cid)
                    except Exception:
                        pass
                yield {"type": "delta", "text": reply}
                yield {"type": "bridge_done", "text": reply, "antigravity_conversation_id": cid}
                return

        fallback = self.read_last_reply(cid)
        if fallback:
            yield {"type": "delta", "text": fallback}
            yield {"type": "bridge_done", "text": fallback, "antigravity_conversation_id": cid}
            return

        msg = (
            f"Antigravity (sesiunea `{cid[:8]}`) încă lucrează pe PC după {int(timeout_sec)}s. "
            "Verifică conversația direct în Antigravity."
        )
        yield {"type": "delta", "text": msg}
        yield {"type": "bridge_done", "text": msg, "antigravity_conversation_id": cid}
