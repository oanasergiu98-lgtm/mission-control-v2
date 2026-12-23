"""PC hardware telemetry: RTX GPU, RAM, disk, ComfyUI queue, and network IPs."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING
import requests

if TYPE_CHECKING:
    from orchestrator.config import Settings

_GPU_CACHE: tuple[float, dict | None] = (0.0, None)


def get_ram_info() -> dict:
    """Read system RAM via Win32 GlobalMemoryStatusEx with safe fallback."""
    if platform.system() != "Windows":
        return {"ram_total_gb": 0.0, "ram_used_gb": 0.0, "ram_percent": 0}
    try:
        class _MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_uint32),
                ("dwMemoryLoad", ctypes.c_uint32),
                ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64),
            ]

        st = _MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        tot = round(st.ullTotalPhys / (1024**3), 2)
        free = round(st.ullAvailPhys / (1024**3), 2)
        return {
            "ram_total_gb": tot,
            "ram_used_gb": round(tot - free, 2),
            "ram_percent": int(st.dwMemoryLoad),
        }
    except Exception:
        return {"ram_total_gb": 0.0, "ram_used_gb": 0.0, "ram_percent": 0}


def get_disk_info() -> tuple[float, float]:
    """Return (disk_free_gb, disk_total_gb) for the primary system drive."""
    drive_root = Path(os.getenv("SystemDrive", "C:") + "\\") if platform.system() == "Windows" else Path("/")
    usage = shutil.disk_usage(str(drive_root))
    return round(usage.free / (1024**3), 2), round(usage.total / (1024**3), 2)


def get_gpu_info() -> dict | None:
    """Query NVIDIA RTX telemetry with a 2-second TTL cache."""
    global _GPU_CACHE
    now = time.monotonic()
    if now - _GPU_CACHE[0] < 2.0:
        return _GPU_CACHE[1]
    if not shutil.which("nvidia-smi"):
        return None
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 5:
                info = {
                    "available": True,
                    "name": parts[0],
                    "utilization_pct": int(float(parts[1])),
                    "vram_used_mb": int(float(parts[2])),
                    "vram_total_mb": int(float(parts[3])),
                    "temperature_c": int(float(parts[4])),
                }
                _GPU_CACHE = (now, info)
                return info
    except Exception:
        pass
    return None


def get_comfyui_status(comfy_url: str) -> dict:
    url = (comfy_url or "http://127.0.0.1:8188").rstrip("/")
    try:
        r = requests.get(f"{url}/queue", timeout=1.5)
        if r.ok:
            data = r.json() if r.content else {}
            return {
                "online": True,
                "running_count": len(data.get("queue_running") or []),
                "pending_count": len(data.get("queue_pending") or []),
                "url": url,
            }
    except Exception:
        pass
    return {"online": False, "running_count": 0, "pending_count": 0, "url": url}


def get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.5)
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def get_tailscale_ip() -> str:
    ts_bin = shutil.which("tailscale") or (
        r"C:\Program Files\Tailscale\tailscale.exe"
        if Path(r"C:\Program Files\Tailscale\tailscale.exe").exists()
        else ""
    )
    if not ts_bin:
        return ""
    try:
        proc = subprocess.run(
            [ts_bin, "ip", "-4"],
            capture_output=True,
            text=True,
            timeout=2,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0:
            for ln in proc.stdout.splitlines():
                ip = ln.strip()
                if ip.startswith("100."):
                    return ip
    except Exception:
        pass
    return ""


def collect_telemetry(settings: Settings, redis_queue_depth: int = 0) -> dict:
    """Collect a full PC telemetry snapshot suitable for gRPC serialization."""
    ram = get_ram_info()
    disk_free, disk_total = get_disk_info()
    gpu = get_gpu_info() or {
        "available": False,
        "name": "",
        "utilization_pct": 0,
        "vram_used_mb": 0,
        "vram_total_mb": 0,
        "temperature_c": 0,
    }
    return {
        "hostname": socket.gethostname(),
        "ram_used_gb": ram["ram_used_gb"],
        "ram_total_gb": ram["ram_total_gb"],
        "ram_percent": ram["ram_percent"],
        "disk_free_gb": disk_free,
        "disk_total_gb": disk_total,
        "gpu": gpu,
        "comfyui": get_comfyui_status(settings.comfyui_url),
        "lan_ip": get_lan_ip(),
        "tailscale_ip": get_tailscale_ip(),
        "redis_queue_depth": int(redis_queue_depth),
        "timestamp_ms": int(time.time() * 1000),
    }
