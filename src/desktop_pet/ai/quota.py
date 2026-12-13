"""Read local Codex usage events. No API or account credentials are needed."""
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from heapq import nlargest
import json
from math import isfinite
import os
from pathlib import Path
import time


@dataclass(frozen=True, slots=True)
class QuotaWindow:
    remaining_pct: float
    used_percent: float
    window_minutes: int
    resets_at: int | None


@dataclass(frozen=True, slots=True)
class QuotaSnapshot:
    plan_type: str
    primary: QuotaWindow | None
    secondary: QuotaWindow | None
    updated_at: float


def _files(root: Path) -> Iterator[tuple[float, str]]:
    # DirEntry.stat uses the file metadata already supplied by Windows.
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        yield from _files(Path(entry.path))
                    elif entry.name.endswith(".jsonl") and entry.is_file(follow_symlinks=False):
                        yield entry.stat().st_mtime, entry.path
                except OSError:
                    continue
    except OSError:
        return


def _tail(path: str) -> Iterator[bytes]:
    """Read backwards in 64 KiB blocks, keeping partial lines across boundaries."""
    with open(path, "rb") as stream:
        pos = stream.seek(0, os.SEEK_END)
        carry = b""
        while pos:
            size = min(pos, 65536)
            pos -= size
            stream.seek(pos)
            block = stream.read(size) + carry
            end = len(block)
            while (start := block.rfind(b"\n", 0, end)) >= 0:
                yield block[start + 1:end]
                end = start
            # Bound memory even when a session contains a multi-megabyte image line.
            carry = block[:min(end, 131072)]
        yield carry


def _window(data: object, now: float) -> QuotaWindow | None:
    if not isinstance(data, dict):
        return None
    try:
        used = float(data["used_percent"])
        minutes = int(data["window_minutes"])
        reset = int(data["resets_at"]) if data.get("resets_at") else None
        if not isfinite(used) or minutes <= 0:
            return None
    except (KeyError, ValueError, TypeError, OverflowError):
        return None
    remaining = 100.0 if reset and reset <= now else max(0.0, min(100.0, 100.0 - used))
    return QuotaWindow(remaining, used, minutes, reset)


def read_codex_quota(sessions_root: Path | None = None,
                     now: float | None = None) -> QuotaSnapshot | None:
    root = sessions_root or Path.home() / ".codex/sessions"
    now = time.time() if now is None else now
    fallback = None
    for modified, path in nlargest(6, _files(root)):
        try:
            for line in _tail(path):
                if b'"token_count"' not in line or b'"rate_limits"' not in line:
                    continue
                try:
                    event = json.loads(line)
                except (ValueError, UnicodeError):
                    continue
                if not isinstance(event, dict):
                    continue
                payload = event.get("payload", event)
                if not isinstance(payload, dict) or payload.get("type") != "token_count":
                    continue
                limits = payload.get("rate_limits")
                if not isinstance(limits, dict):
                    continue
                primary = _window(limits.get("primary"), now)
                secondary = _window(limits.get("secondary"), now)
                if not (primary or secondary):
                    continue
                stamp = event.get("timestamp")
                try:
                    updated = (datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
                               if isinstance(stamp, str) else float(stamp))
                except (ValueError, TypeError, OSError, OverflowError):
                    updated = modified
                result = QuotaSnapshot(str(limits.get("plan_type") or "Codex"),
                                       primary, secondary, updated)
                if limits.get("limit_id") == "codex":
                    return result
                fallback = fallback or result
        except OSError:
            continue
    return fallback


def window_label(minutes: int) -> str:
    if minutes % 1440 == 0:
        return f"{minutes // 1440}天"
    if minutes % 60 == 0:
        return f"{minutes // 60}h"
    return f"{minutes}分钟"


def format_reset(resets_at: int | None, now: float | None = None) -> str:
    if not resets_at:
        return "重置时间未知"
    now = time.time() if now is None else now
    if resets_at <= now:
        return "已重置"
    try:
        reset = datetime.fromtimestamp(resets_at)
        today = datetime.fromtimestamp(now).date()
        return reset.strftime("%H:%M 重置" if reset.date() == today else "%m-%d %H:%M 重置")
    except (OverflowError, OSError, ValueError):
        return "重置时间未知"


def format_quota(snapshot: QuotaSnapshot | None, *, compact: bool = False) -> str:
    if not snapshot:
        return "暂无额度数据"
    parts = []
    for window in (snapshot.primary, snapshot.secondary):
        if window:
            label = window_label(window.window_minutes)
            if compact and label == "7天":
                label = "周"
            parts.append(f"{label} {'' if compact else '剩余 '}{window.remaining_pct:.0f}%")
    return " · ".join(parts)
