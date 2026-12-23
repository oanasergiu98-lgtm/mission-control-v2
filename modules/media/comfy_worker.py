"""Local ComfyUI workflow builders and async queue submission."""

from __future__ import annotations

import asyncio
import random
from typing import TYPE_CHECKING
import requests

if TYPE_CHECKING:
    from orchestrator.config import Settings

_NEG_KIALA = (
    "An artificial 3D CGI render or anime illustration with overly smooth waxy plastic skin, "
    "heavy beauty filter airbrushing, glossy doll-like face, unnatural studio lighting, "
    "soft blurry focus, bad proportions, deformed anatomy, extra fingers, mutated hands, watermarks, text."
)

COMFY_PRESETS = [
    {"id": "kiala_chroma", "label": "Kiala Chroma + LoRA", "desc": "Chroma1-HD Q4 + LoRA Kiala 2500 (8GB safe)"},
    {"id": "realvis_sdxl", "label": "RealVisXL V5 + ReActor", "desc": "SDXL Fotorealist + FaceSwap Kiala HD"},
    {"id": "lustify_sdxl", "label": "Lustify SDXL + ReActor", "desc": "Lustify v2.0 + FaceSwap Kiala HD"},
]


def _aspect_dims(aspect_ratio: str) -> tuple[int, int]:
    mapping = {"9:16": (768, 1344), "4:5": (896, 1120), "1:1": (1024, 1024), "16:9": (1344, 768)}
    return mapping.get(aspect_ratio, (768, 1344))


def _safe_json(resp: requests.Response) -> dict:
    try:
        return resp.json() if resp.content else {}
    except Exception:
        return {}


def get_comfy_live_status(comfy_url: str) -> dict:
    """Fast status check for local ComfyUI server and queue."""
    base = (comfy_url or "http://127.0.0.1:8188").strip().rstrip("/")
    try:
        sr = requests.get(f"{base}/system_stats", timeout=2)
        if not sr.ok:
            return {"online": False, "url": base, "version": "", "running": 0, "pending": 0}
        sys_data = _safe_json(sr).get("system") or {}
        qr = requests.get(f"{base}/queue", timeout=2)
        q_data = _safe_json(qr) if qr.ok else {}
        return {
            "online": True,
            "url": base,
            "version": str(sys_data.get("comfyui_version") or ""),
            "running": len(q_data.get("queue_running") or []),
            "pending": len(q_data.get("queue_pending") or []),
        }
    except Exception:
        return {"online": False, "url": base, "version": "", "running": 0, "pending": 0}


def _attach_reactor(graph: dict, image_ref: list, start_id: int = 21) -> list:
    fid, sid = str(start_id), str(start_id + 1)
    graph[fid] = {"class_type": "ReActorLoadFaceModel", "inputs": {"face_model": "kiala_chroma_hd.safetensors"}}
    graph[sid] = {
        "class_type": "ReActorFaceSwap",
        "inputs": {
            "enabled": True,
            "input_image": image_ref,
            "swap_model": "inswapper_128.onnx",
            "facedetection": "retinaface_resnet50",
            "face_restore_model": "codeformer-v0.1.0.pth",
            "face_restore_visibility": 0.35,
            "codeformer_weight": 0.85,
            "detect_gender_input": "no",
            "detect_gender_source": "no",
            "input_faces_index": "0",
            "source_faces_index": "0",
            "console_log_level": 1,
            "face_model": [fid, 0],
        },
    }
    return [sid, 0]


def build_kiala_chroma_graph(
    prompt: str,
    aspect_ratio: str = "9:16",
    use_reactor: bool = False,
    seed: int | None = None,
) -> dict:
    """Build 8GB-VRAM-safe Chroma1-HD + Kiala LoRA API workflow."""
    w, h = _aspect_dims(aspect_ratio)
    chosen_seed = seed if seed is not None else random.randint(1, 2**31 - 1)
    full_prompt = prompt.strip()
    if "kiala" not in full_prompt.lower():
        full_prompt = f"A raw candid photograph of Kiala woman, {full_prompt}"

    g: dict = {
        "5": {"class_type": "UnetLoaderGGUFAdvanced", "inputs": {"unet_name": "Chroma1-HD-Q4_K_M.gguf", "dequant_dtype": "float16", "patch_dtype": "float16", "patch_on_device": False}},
        "6": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["5", 0], "lora_name": r"LoRAs_Me\Kiala_chroma_2500_final.safetensors", "strength_model": 0.9}},
        "7": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["6", 0], "shift": 1.73}},
        "8": {"class_type": "CLIPLoader", "inputs": {"clip_name": "t5xxl_fp8_e4m3fn_scaled.safetensors", "type": "chroma", "device": "cpu"}},
        "9": {"class_type": "T5TokenizerOptions", "inputs": {"clip": ["8", 0], "min_padding": 1, "min_length": 0}},
        "10": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "11": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["9", 0], "text": full_prompt}},
        "12": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["9", 0], "text": _NEG_KIALA}},
        "13": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "14": {"class_type": "RandomNoise", "inputs": {"noise_seed": chosen_seed}},
        "15": {"class_type": "CFGGuider", "inputs": {"model": ["7", 0], "positive": ["11", 0], "negative": ["12", 0], "cfg": 3.5}},
        "16": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "17": {"class_type": "LyingSigmaSampler", "inputs": {"sampler": ["16", 0], "dishonesty_factor": -0.05, "start_percent": 0.1, "end_percent": 0.9}},
        "18": {"class_type": "BetaSamplingScheduler", "inputs": {"model": ["7", 0], "steps": 28, "alpha": 0.6, "beta": 0.6}},
        "19": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["14", 0], "guider": ["15", 0], "sampler": ["17", 0], "sigmas": ["18", 0], "latent_image": ["13", 0]}},
        "20": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["19", 0], "vae": ["10", 0], "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}},
    }
    img_ref: list = ["20", 0]
    if use_reactor:
        img_ref = _attach_reactor(g, img_ref, start_id=21)
    g["25"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "kiala_app", "images": img_ref}}
    return g


def build_sdxl_graph(
    prompt: str,
    aspect_ratio: str = "9:16",
    checkpoint: str = "RealVisXL_V5.0_fp16.safetensors",
    use_reactor: bool = True,
    seed: int | None = None,
) -> dict:
    """Build SDXL (RealVisXL / Lustify) + optional ReActor Kiala face swap graph."""
    w, h = _aspect_dims(aspect_ratio)
    chosen_seed = seed if seed is not None else random.randint(1, 2**31 - 1)
    g: dict = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt.strip(), "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": _NEG_KIALA, "clip": ["4", 1]}},
        "8": {
            "class_type": "KSampler",
            "inputs": {
                "seed": chosen_seed,
                "steps": 26,
                "cfg": 5.5,
                "sampler_name": "dpmpp_2m_sde",
                "scheduler": "karras",
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["4", 2]}},
    }
    img_ref: list = ["9", 0]
    if use_reactor:
        img_ref = _attach_reactor(g, img_ref, start_id=10)
    g["15"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "kiala_sdxl", "images": img_ref}}
    return g


async def submit_comfy_prompt(settings: Settings, graph: dict, client_id: str = "mission-control") -> dict:
    """Submit a workflow graph asynchronously to the local ComfyUI server."""
    url = (settings.comfyui_url or "http://127.0.0.1:8188").strip().rstrip("/")

    def _post() -> dict:
        r = requests.post(f"{url}/prompt", json={"prompt": graph, "client_id": client_id}, timeout=15)
        data = _safe_json(r)
        if not r.ok or "prompt_id" not in data:
            raise RuntimeError(str(data.get("error") or r.text[:250] or f"HTTP {r.status_code}"))
        return {"ok": True, "prompt_id": str(data["prompt_id"]), "url": url}

    return await asyncio.to_thread(_post)
