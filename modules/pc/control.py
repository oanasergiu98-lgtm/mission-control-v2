"""Remote Windows PC actions: keys, clicks, typing, lock, ComfyUI, and shell."""

from __future__ import annotations

import ctypes
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING
import requests
from modules.pc.guardrails import is_command_blocked
from modules.pc.telemetry import get_comfyui_status

if TYPE_CHECKING:
    from orchestrator.config import Settings

_VK_MAP: dict[str, list[int]] = {
    "enter": [0x0D], "escape": [0x1B], "space": [0x20], "tab": [0x09], "backspace": [0x08],
    "alt_tab": [0x12, 0x09], "win_d": [0x5B, 0x44], "ctrl_c": [0x11, 0x43], "ctrl_v": [0x11, 0x56],
    "media_play": [0xB3], "vol_up": [0xAF], "vol_down": [0xAE], "vol_mute": [0xAD],
}


def lock_pc() -> dict:
    ctypes.windll.user32.LockWorkStation()
    return {"ok": True, "message": "Ecranul PC-ului a fost blocat."}


def remote_key(key: str) -> dict:
    codes = _VK_MAP.get((key or "").strip().lower())
    if not codes:
        raise ValueError(f"Tastă nepermisă sau necunoscută: {key}")
    u32 = ctypes.windll.user32
    for vk in codes:
        u32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.04)
    for vk in reversed(codes):
        u32.keybd_event(vk, 0, 0x0002, 0)
    return {"ok": True, "key": key}


def remote_click(x: int, y: int, button: str = "left") -> dict:
    if x < 0 or y < 0:
        raise ValueError("Coordonatele click trebuie să fie >= 0.")
    u32 = ctypes.windll.user32
    u32.SetCursorPos(int(x), int(y))
    down, up = (0x0008, 0x0010) if button == "right" else (0x0002, 0x0004)
    u32.mouse_event(down, 0, 0, 0, 0)
    u32.mouse_event(up, 0, 0, 0, 0)
    return {"ok": True, "x": int(x), "y": int(y)}


def remote_type(text: str) -> dict:
    clean = (text or "")[:300]
    if not clean:
        raise ValueError("Textul este gol.")
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
        input=clean,
        text=True,
        encoding="utf-8",
        timeout=5,
    )
    remote_key("ctrl_v")
    return {"ok": True, "chars": len(clean)}


def control_comfyui(action: str, settings: Settings) -> dict:
    act = (action or "").strip().lower()
    url = (settings.comfyui_url or "http://127.0.0.1:8188").rstrip("/")
    if act == "interrupt":
        r = requests.post(f"{url}/interrupt", timeout=5)
        return {"ok": r.ok, "action": act, "message": "Generarea curentă ComfyUI a fost oprită."}
    if act == "free_vram":
        r = requests.post(f"{url}/free", json={"unload_models": True, "free_memory": True}, timeout=5)
        return {"ok": r.ok, "action": act, "message": "VRAM-ul ComfyUI a fost eliberat."}
    if act == "start":
        if get_comfyui_status(url)["online"]:
            return {"ok": True, "action": act, "message": "ComfyUI este deja pornit."}
        cwd = Path(settings.comfyui_dir)
        py = cwd / "venv" / "Scripts" / "python.exe"
        if not py.exists() or not cwd.exists():
            raise RuntimeError(f"Nu am găsit instalarea ComfyUI în {cwd}.")
        args = [
            str(py), "main.py", "--listen", "127.0.0.1", "--port", "8188",
            "--enable-dynamic-vram", "--reserve-vram", "1.2",
            "--use-pytorch-cross-attention", "--preview-method", "latent2rgb",
            "--cache-lru", "2", "--output-directory", str(cwd / "output"),
        ]
        subprocess.Popen(args, cwd=str(cwd), creationflags=0x00000008 | 0x00000200, close_fds=True)
        return {"ok": True, "action": act, "message": "ComfyUI pornește pe PC (~5-10s)."}
    if act == "stop":
        ps = (
            "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
            "Where-Object { $_.CommandLine -match 'ComfyUI' -and $_.CommandLine -match 'main\\.py' } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=8)
        return {"ok": True, "action": act, "message": "ComfyUI a fost oprit."}
    raise ValueError(f"Acțiune ComfyUI necunoscută: {action}")


def execute_shell(command: str, timeout: int = 25) -> dict:
    """Run a PowerShell command after checking safety guardrails."""
    cmd = (command or "").strip()
    if not cmd:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": "Comandă goală."}
    blocked = is_command_blocked(cmd)
    if blocked:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": blocked}
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "")[-4000:],
            "stderr": (proc.stderr or "")[-2000:],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": f"Timeout după {timeout}s."}
    except Exception as exc:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": str(exc)}
