"""Local Markdown imports. No cloud credentials or network access."""
from datetime import datetime
from pathlib import Path

from .files import clean_text, validate_id, write_snapshot
from .sync_bridge import append_note, replace_cloud

__all__ = ["append_note", "import_cloud_memory_file", "import_cloud_memory_text",
           "validate_id", "write_snapshot"]


def import_cloud_memory_text(character_id: str, raw_text: str, memory_dir: Path) -> Path:
    text = clean_text(raw_text)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    path, _ = replace_cloud(character_id, f"# 云端记忆 · {stamp}\n\n{text}", memory_dir, "云端导入")
    return path


def read_cloud_file(source_file: Path) -> str:
    if source_file.suffix.lower() not in {".md", ".txt"}:
        raise ValueError("请选择 UTF-8 的 .md 或 .txt 文件")
    return source_file.read_text(encoding="utf-8-sig")


def import_cloud_memory_file(character_id: str, source_file: Path, memory_dir: Path) -> Path:
    return import_cloud_memory_text(character_id, read_cloud_file(source_file), memory_dir)
