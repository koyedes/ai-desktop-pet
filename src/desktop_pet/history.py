"""Per-character local archives. A divider limits prompt history, not pagination."""
from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
import time
from typing import Literal

from .settings import Settings


@dataclass(frozen=True, slots=True)
class ChatRecord:
    ts: float
    role: Literal["user", "assistant", "divider"]
    text: str
    source: str = "chat"
    model: str = ""


class ChatHistory:
    def __init__(self, character_id: str, root: Path | None = None) -> None:
        if not character_id or Path(character_id).name != character_id:
            raise ValueError("Invalid character id")
        self.path = (root or Settings.resolve_path("", Settings.history_dir)) / f"{character_id}.jsonl"
        self._records: list[ChatRecord] = []
        self._size = -1

    def _sync(self) -> None:
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            size = 0
        if size == self._size:
            return
        records = []
        if size:
            with self.path.open("rb") as stream:
                for line in stream:
                    try:
                        record = ChatRecord(**json.loads(line))
                        datetime.fromtimestamp(record.ts)
                        if record.role in ("user", "assistant", "divider") and isinstance(record.text, str):
                            records.append(record)
                    except (ValueError, TypeError, OverflowError, OSError):
                        continue
        self._records = records
        self._size = size

    def __len__(self) -> int:
        self._sync()
        return len(self._records)

    def append(self, record: ChatRecord) -> None:
        self._sync()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = json.dumps(asdict(record), ensure_ascii=False).encode("utf-8") + b"\n"
        with self.path.open("ab+") as stream:
            if stream.tell():
                stream.seek(-1, 2)
                if stream.read(1) != b"\n":
                    row = b"\n" + row
            stream.write(row)
        self._size += len(row)
        self._records.append(record)

    def load_page(self, limit: int = 30, before_index: int | None = None
                  ) -> tuple[list[ChatRecord], bool]:
        """Return chronological turns strictly before a zero-based archive index."""
        count = len(self)
        end = count if before_index is None else max(0, min(count, before_index))
        start = max(0, end - max(0, limit))
        return self._records[start:end], start > 0

    def recent_context(self, max_messages: int = 12) -> list[tuple[str, str]]:
        self._sync()
        turns = []
        for record in reversed(self._records):
            if record.role == "divider" or len(turns) >= max_messages:
                break
            # Commands and local acknowledgements are already represented by notes.
            if record.source != "remember":
                turns.append((record.role, record.text))
        return list(reversed(turns))

    def insert_divider(self, label: str = "开启新对话") -> ChatRecord:
        record = ChatRecord(time.time(), "divider", label)
        self.append(record)
        return record

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
        self._records.clear()
        self._size = 0
