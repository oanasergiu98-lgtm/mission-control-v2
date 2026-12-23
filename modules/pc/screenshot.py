"""Desktop screenshot capture and binary chunking for gRPC streaming."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path


def capture_screen_jpeg(
    max_width: int = 1280,
    quality: int = 75,
    temp_dir: Path | None = None,
) -> tuple[bytes, int, int]:
    """Capture active Windows desktop resized and compressed as JPEG bytes."""
    q = max(1, min(100, int(quality or 75)))
    mw = max(320, min(3840, int(max_width or 1280)))
    target_dir = Path(temp_dir) if temp_dir else Path(tempfile.gettempdir())
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = (target_dir / "_mc_live_frame.jpg").resolve()
    ps_out = str(out_path).replace("'", "''")

    script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        "$v = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
        "if ($v.Width -le 0 -or $v.Height -le 0) { throw 'Ecran blocat sau indisponibil.' }; "
        "$b = New-Object System.Drawing.Bitmap($v.Width, $v.Height); "
        "$g = [System.Drawing.Graphics]::FromImage($b); "
        "$g.CopyFromScreen($v.Left, $v.Top, 0, 0, $b.Size); "
        f"$tw = [Math]::Min({mw}, $v.Width); "
        "$th = [int][Math]::Round($v.Height * ($tw / [double]$v.Width)); "
        "$r = New-Object System.Drawing.Bitmap($b, $tw, $th); "
        "$enc = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | "
        "Where-Object { $_.MimeType -eq 'image/jpeg' } | Select-Object -First 1; "
        "$ep = New-Object System.Drawing.Imaging.EncoderParameters(1); "
        f"$ep.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, [long]{q}); "
        f"$r.Save('{ps_out}', $enc, $ep); "
        "Write-Output \"$tw,$th\"; "
        "$r.Dispose(); $g.Dispose(); $b.Dispose()"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        timeout=12,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0 or not out_path.exists():
        err = (proc.stderr or proc.stdout or "Eroare captură JPEG").strip()
        raise RuntimeError(err[:200])

    width, height = 0, 0
    last_line = (proc.stdout or "").strip().splitlines()
    if last_line and "," in last_line[-1]:
        parts = last_line[-1].split(",", 1)
        width, height = int(parts[0]), int(parts[1])
    return out_path.read_bytes(), width, height


def chunk_bytes(data: bytes, chunk_size: int = 65536) -> list[bytes]:
    """Split raw bytes into fixed-size chunks for gRPC streaming."""
    if not data:
        return [b""]
    size = max(1024, int(chunk_size))
    return [data[i : i + size] for i in range(0, len(data), size)]
