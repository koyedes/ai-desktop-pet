"""Persistent, per-character interaction totals."""
from dataclasses import asdict, dataclass, field
from datetime import date
import json
from pathlib import Path
from typing import Literal

from .i18n import tr
from .memory.importer import validate_id, write_snapshot
from .settings import ROOT, Settings


@dataclass
class CompanionState:
    pat_count: int = 0
    chat_count: int = 0
    poke_count: int = 0
    first_seen_date: str = field(default_factory=lambda: date.today().isoformat())
    affinity_points: int = 0

    @property
    def affinity_level(self) -> str:
        return self.affinity_label("zh")

    def affinity_label(self, lang: str = "zh") -> str:
        level = sum(self.affinity_points >= threshold for threshold in (20, 60, 150))
        return tr(f"affinity.{level}", lang)

    def record(self, kind: Literal["pat", "chat", "poke"]) -> None:
        points = {"pat": 2, "chat": 3, "poke": 1}[kind]
        key = f"{kind}_count"
        setattr(self, key, getattr(self, key) + 1)
        self.affinity_points += points

    @classmethod
    def load(cls, character_id: str, root: Path = ROOT, *, directory: Path | None = None) -> "CompanionState":
        validate_id(character_id)
        path = (directory or Settings.resolve_path("", Settings.state_dir, root)) / f"{character_id}.json"
        if not path.exists():
            return cls()
        return cls(**json.loads(path.read_text(encoding="utf-8-sig")))

    def save(self, character_id: str, root: Path = ROOT, *, directory: Path | None = None) -> None:
        validate_id(character_id)
        path = (directory or Settings.resolve_path("", Settings.state_dir, root)) / f"{character_id}.json"
        write_snapshot(path, json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n")
