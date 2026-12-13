from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path

from ..emotion import Emotion


class RendererKind(str, Enum):
    PORTRAIT_25D = "portrait_25d"
    IKI = "iki"
    LIVE2D = "live2d"


def normalized(value: float) -> float:
    return min(1.0, max(-1.0, value))


class AvatarRenderer(ABC):
    kind: RendererKind

    @abstractmethod
    def set_emotion(self, emotion: Emotion) -> None: ...

    @abstractmethod
    def set_gaze(self, dx: float, dy: float) -> None: ...

    @abstractmethod
    def trigger_motion(self, motion: str) -> None: ...

    @abstractmethod
    def available_model_path(self) -> Path | None: ...
