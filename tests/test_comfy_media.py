"""Tests for local ComfyUI workflow builders and live status check."""

from __future__ import annotations

from types import SimpleNamespace
from modules.media import comfy_worker


def test_build_kiala_chroma_graph_with_and_without_reactor() -> None:
    g_no = comfy_worker.build_kiala_chroma_graph("sunset portrait", aspect_ratio="9:16", use_reactor=False, seed=42)
    assert g_no["13"]["inputs"]["width"] == 768
    assert g_no["13"]["inputs"]["height"] == 1344
    assert g_no["14"]["inputs"]["noise_seed"] == 42
    assert "kiala" in g_no["11"]["inputs"]["text"].lower()
    assert g_no["25"]["inputs"]["images"] == ["20", 0]

    g_yes = comfy_worker.build_kiala_chroma_graph("Kiala beach", aspect_ratio="1:1", use_reactor=True, seed=99)
    assert g_yes["13"]["inputs"]["width"] == 1024
    assert g_yes["21"]["class_type"] == "ReActorLoadFaceModel"
    assert g_yes["22"]["class_type"] == "ReActorFaceSwap"
    assert g_yes["25"]["inputs"]["images"] == ["22", 0]


def test_build_sdxl_graph() -> None:
    g = comfy_worker.build_sdxl_graph("editorial look", aspect_ratio="4:5", use_reactor=True, seed=7)
    assert g["5"]["inputs"]["width"] == 896
    assert g["5"]["inputs"]["height"] == 1120
    assert g["8"]["inputs"]["seed"] == 7
    assert g["10"]["class_type"] == "ReActorLoadFaceModel"
    assert g["15"]["inputs"]["images"] == ["11", 0]


def test_get_comfy_live_status_mocked(monkeypatch) -> None:
    def _fake_get(url: str, timeout: int = 2):
        del timeout
        if url.endswith("/system_stats"):
            return SimpleNamespace(ok=True, content=b"{}", json=lambda: {"system": {"comfyui_version": "0.3.1"}})
        return SimpleNamespace(ok=True, content=b"{}", json=lambda: {"queue_running": [["job1"]], "queue_pending": []})

    monkeypatch.setattr(comfy_worker.requests, "get", _fake_get)
    st = comfy_worker.get_comfy_live_status("http://127.0.0.1:8188")
    assert st["online"] is True
    assert st["version"] == "0.3.1"
    assert st["running"] == 1
    assert st["pending"] == 0
