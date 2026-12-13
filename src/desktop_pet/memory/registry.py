from pathlib import Path

from ..characters.presets import PRESETS
from ..characters.models import CharacterProfile
from ..settings import ROOT, Settings
from .base import MemorySource
from .importer import validate_id
from .sources import CodexLocalMemorySource, CompositeMemorySource, MarkdownFileMemorySource


def build_memory_source(character: CharacterProfile, settings: Settings,
                        root: Path = ROOT) -> MemorySource:
    return source_for_id(character.id, settings, root)


def source_for_id(character_id: str, settings: Settings, root: Path = ROOT) -> MemorySource:
    """Also supports reserved characters without artwork or a full profile."""
    validate_id(character_id)
    folder = settings.directory("memory_dir", root)
    external = []
    if settings.antigravity_memory_path.strip():
        path = settings.resolve_path(settings.antigravity_memory_path, "", root)
        external.append(MarkdownFileMemorySource(path, "Antigravity"))
    notes = MarkdownFileMemorySource(folder / f"{character_id}_notes.md", "桌宠笔记")
    if PRESETS.get(character_id):
        return CompositeMemorySource([
            CodexLocalMemorySource(Path.home() / ".codex", folder / f"{character_id}_codex_local.md"),
            MarkdownFileMemorySource(folder / f"{character_id}_cloud.md", "云端记忆"),
            notes, *external,
        ], "Codex 本地 · 云端 · 笔记" + (" · 外部" if external else ""))
    if character_id == "neon_cat":
        return CompositeMemorySource([*external, notes], "Antigravity · 笔记")
    return MarkdownFileMemorySource(folder / f"{character_id}.md", "本地记忆")
