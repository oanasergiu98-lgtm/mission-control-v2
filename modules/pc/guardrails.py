"""Security guardrails for PC filesystem access and shell execution."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from orchestrator.config import Settings

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".avi"}

BLOCKED_PATTERNS = [
    re.compile(r"\b(format|diskpart|bcdedit|cipher\s+/w)\b", re.I),
    re.compile(r"\b(shutdown|stop-computer|restart-computer)\b", re.I),
    re.compile(r"\breg\s+delete\b", re.I),
    re.compile(r"remove-item\s+.*-recurse.*[a-z]:\\[\"'\s]*$", re.I),
    re.compile(r"\brm\s+-rf\s+[/\\]", re.I),
]


def classify_media(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    return "other"


def is_command_blocked(command: str) -> str | None:
    """Return a refusal message if the shell command matches a dangerous pattern."""
    for pat in BLOCKED_PATTERNS:
        if pat.search(command or ""):
            return f"Comandă blocată din motive de siguranță ({pat.pattern})."
    return None


def get_allowed_roots(settings: Settings) -> list[Path]:
    """Return allowed directories for media access and file operations."""
    custom = (settings.allowed_roots or "").strip()
    roots: list[Path] = []
    if custom:
        for item in custom.split(";"):
            raw = item.strip()
            if not raw:
                continue
            p = Path(raw).expanduser()
            if p.exists():
                roots.append(p.resolve())
        return roots

    home = Path.home()
    for name in ("Desktop", "Pictures", "Videos", "Downloads", "Documents"):
        p = home / name
        if p.exists():
            roots.append(p.resolve())
    data_dir = Path(settings.sqlite_path).resolve().parent
    data_dir.mkdir(parents=True, exist_ok=True)
    if data_dir not in roots:
        roots.append(data_dir)
    return roots


def resolve_safe_path(raw_path: str, settings: Settings) -> Path:
    """Resolve raw_path and enforce containment within allowed roots."""
    if not raw_path or not raw_path.strip():
        raise ValueError("Cale invalidă.")
    target = Path(raw_path.strip()).expanduser().resolve()
    for root in get_allowed_roots(settings):
        try:
            target.relative_to(root)
            return target
        except ValueError:
            continue
    raise PermissionError(f"Acces interzis în afara folderelor permise: {target}")
