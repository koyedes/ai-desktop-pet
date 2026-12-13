from abc import ABC, abstractmethod


class MemorySource(ABC):
    """Read cached context for replies. Only explicit sync may update snapshots."""

    label: str

    @abstractmethod
    def load_context(self, max_chars: int = 16000) -> str:
        """Return at most max_chars of background text, or empty if unavailable."""

    @abstractmethod
    def sync(self) -> tuple[bool, str]:
        """Refresh or verify the source and return success and a short status."""
