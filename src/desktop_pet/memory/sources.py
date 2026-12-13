from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from .base import MemorySource
from .importer import write_snapshot


@dataclass
class MarkdownFileMemorySource(MemorySource):
    path: Path
    label: str

    def load_context(self, max_chars: int = 16000) -> str:
        if max_chars <= 0:
            return ""
        try:
            with self.path.open(encoding="utf-8-sig") as stream:
                return stream.read(max_chars).strip()
        except (OSError, UnicodeError):
            return ""

    def sync(self) -> tuple[bool, str]:
        try:
            text = self.path.read_text(encoding="utf-8-sig").strip()
        except FileNotFoundError:
            return False, f"{self.label}：未找到文件"
        except (OSError, UnicodeError):
            return False, f"{self.label}：无法读取 UTF-8 文件"
        return True, f"{self.label}：{len(text)} 字"


def _stage_entries(path: Path) -> list[str]:
    """Collect prose from stage1_outputs, excluding thread identifiers and bookkeeping."""
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.execute("PRAGMA query_only=ON")
        columns = [row[1] for row in db.execute("PRAGMA table_info(stage1_outputs)")]
        if not columns:
            return []
        order = next((name for name in ("source_updated_at", "generated_at", "updated_at")
                      if name in columns), None)
        query = "SELECT * FROM stage1_outputs"
        if order:
            query += f" ORDER BY {order} DESC"
        metadata = {"id", "thread_id", "rollout_slug", "source_updated_at", "generated_at",
                    "updated_at", "created_at", "last_usage", "usage_count"}
        entries = []
        for row in db.execute(query):
            parts = [value.strip() for key, value in zip(columns, row)
                     if key not in metadata and isinstance(value, str) and value.strip()]
            if parts:
                entries.append("\n\n".join(parts))
        return entries


class CodexLocalMemorySource(MarkdownFileMemorySource):
    def __init__(self, codex_home: Path, cache_path: Path) -> None:
        super().__init__(cache_path, "Codex 本地")
        self.codex_home = codex_home

    def sync(self) -> tuple[bool, str]:
        sections = []
        failures = []
        agents = self.codex_home / "AGENTS.md"
        database = self.codex_home / "memories_1.sqlite"
        try:
            text = agents.read_text(encoding="utf-8-sig").strip()
            if text:
                sections.append(f"## AGENTS.md\n\n{text}")
        except FileNotFoundError:
            pass
        except (OSError, UnicodeError):
            failures.append("AGENTS.md")
        try:
            if database.is_file():
                entries = _stage_entries(database)
                if entries:
                    sections.append("## Codex 记忆\n\n" + "\n\n---\n\n".join(entries))
        except (sqlite3.Error, OSError, UnicodeError):
            failures.append("SQLite")
        warning = "、".join(failures) + " 无法读取" if failures else ""
        if not sections:
            return False, f"{self.label}：{warning or '未找到可同步的记忆'}"
        snapshot = "\n\n".join(sections)
        try:
            write_snapshot(self.path, snapshot + "\n")
        except OSError:
            return False, f"{self.label}：无法写入快照"
        result = f"{self.label}：已同步 {len(snapshot)} 字"
        return True, f"{result}，{warning}" if warning else result


@dataclass
class CompositeMemorySource(MemorySource):
    sources: list[MemorySource]
    label: str

    def load_context(self, max_chars: int = 16000) -> str:
        if max_chars <= 0:
            return ""
        parts = []
        for source in self.sources:
            text = source.load_context(max_chars).strip()
            if text:
                parts.append(f"【{source.label}】\n{text}")
        # Share the budget, redistributing spare room from shorter sections.
        budget = max_chars - 2 * max(0, len(parts) - 1)
        if budget < len(parts):
            return "\n\n".join(parts)[:max_chars].rstrip()
        shortest_first = sorted(range(len(parts)), key=lambda i: len(parts[i]))
        for n, index in enumerate(shortest_first):
            remaining = len(parts) - n
            parts[index] = parts[index][:budget // remaining].rstrip()
            budget -= len(parts[index])
        return "\n\n".join(parts)

    def sync(self) -> tuple[bool, str]:
        results = [source.sync() for source in self.sources]
        # Notes and imports are optional. Surface individual failures in the details.
        if not results:
            return False, "未配置记忆来源"
        count = sum(ok for ok, _ in results)
        details = "\n".join(message for _, message in results)
        return bool(count), f"同步 {count}/{len(results)} 项\n{details}"
