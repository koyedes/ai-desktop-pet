from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..ai.base import InteractionEvent


@dataclass(frozen=True, slots=True)
class CharacterProfile:
    id: str
    display_name: str
    art_path: Path
    persona_prompt: str
    head_region_ratio: float = 0.38
    default_provider: str = "codex_cli"
    live2d_id: str = ""


class AnimationController(Protocol):
    def play(self, animation: str) -> None: ...
    def walk_to(self, x: int, y: int) -> None: ...
    def next_frame(self, elapsed_ms: int) -> Path | None: ...


class ActionPlugin(Protocol):
    def handle(self, event: "InteractionEvent", character: CharacterProfile,
               controller: AnimationController) -> bool: ...
