"""A bounded FIFO for head pats with one independent, interruptible producer."""
from collections import deque
from collections.abc import Callable
import logging
from threading import Condition, Thread

from .base import AIProvider, CharacterProfile, InteractionEvent


class PrefetchPool:
    def __init__(self, provider: AIProvider, character: CharacterProfile,
                 load_context: Callable[[], str] = str, target: int = 3, *,
                 owns_provider: bool = True, on_reply: Callable[[], None] | None = None,
                 on_store: Callable[[str], None] | None = None) -> None:
        if target < 1:
            raise ValueError("target must be positive")
        self._provider = provider
        self._owns_provider = owns_provider
        self._character = character
        self._load_context = load_context
        self._on_reply = on_reply
        self._on_store = on_store
        self._target = target
        self._queue: deque[str] = deque()
        self._condition = Condition()
        self._closed = False
        self._paused = False
        self._generation = 0
        self._thread = Thread(target=self._produce, name="pet-pat-cache", daemon=True)
        self._thread.start()

    def __len__(self) -> int:
        with self._condition:
            return len(self._queue)

    def pop(self) -> str | None:
        """Never wait for inference. Wake the producer even on a cache miss."""
        with self._condition:
            self._paused = False
            self._condition.notify()
            return self._queue.popleft() if self._queue else None

    def invalidate(self) -> None:
        """Drop stale replies without making a local memory edit trigger an AI call."""
        with self._condition:
            self._generation += 1
            self._queue.clear()
            self._paused = True

    def _produce(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or (
                    not self._paused and len(self._queue) < self._target))
                if self._closed:
                    return
                generation = self._generation
            try:
                event = InteractionEvent("head_pat", memory_context=self._load_context())
                reply = self._provider.generate_reply(event, self._character).strip()
            except Exception:
                logging.warning("Pat prefetch unavailable")
                reply = ""
            with self._condition:
                if self._closed:
                    return
                if generation != self._generation:
                    continue
                if reply:
                    self._queue.append(reply)
                else:
                    self._paused = True
            if reply and self._on_store:
                try:
                    self._on_store(reply)
                except Exception:
                    logging.warning("Could not persist prefetched pat reply")
            if self._on_reply and reply:
                self._on_reply()

    def close(self) -> None:
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._queue.clear()
            self._condition.notify()
        if self._owns_provider:
            self._provider.close()
        self._thread.join(timeout=2)
