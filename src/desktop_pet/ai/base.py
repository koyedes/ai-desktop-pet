from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..characters.models import CharacterProfile as CharacterProfile


@dataclass(frozen=True, slots=True)
class InteractionEvent:
    """Open event names support head_pat, click, chat, idle, feed and plugins."""
    type: str
    text: str = ""
    history: tuple[tuple[str, str], ...] = ()
    memory_context: str = ""


class AIProvider(ABC):
    @abstractmethod
    def generate_reply(self, event: InteractionEvent, character: CharacterProfile) -> str:
        """Return plain text. Called on a worker thread."""

    def background_provider(self) -> "AIProvider":
        """Override for providers with mutable per-request resources."""
        return self

    def close(self) -> None:
        """Release resources and cancel pending work when supported."""
