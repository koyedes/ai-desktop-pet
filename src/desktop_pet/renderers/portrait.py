"""Lightweight portrait rig. Positions are logical pixels, angles are degrees."""
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRadialGradient, QTransform

from ..emotion import Emotion
from .base import AvatarRenderer, RendererKind, normalized


class PortraitRenderer(AvatarRenderer):
    kind = RendererKind.PORTRAIT_25D

    def __init__(self, path: Path) -> None:
        self.path = path
        self.emotion = Emotion.IDLE
        self.gaze = (0.0, 0.0)
        self.target = (0.0, 0.0)
        self.swing = self.speed = self.pull = 0.0
        self.motion = ""
        self.elapsed = 10.0
        self.direction = 1

    def available_model_path(self) -> Path | None:
        return self.path if self.path.is_file() else None

    def set_emotion(self, emotion: Emotion) -> None:
        self.emotion = emotion

    def set_gaze(self, dx: float, dy: float) -> None:
        self.target = (normalized(dx), normalized(dy))

    def trigger_motion(self, motion: str) -> None:
        self.motion = motion
        self.elapsed = 0.0

    def drag_velocity(self, pixels_per_second: float) -> None:
        self.pull = 10 * normalized(pixels_per_second / 1050)

    def release(self) -> None:
        self.pull = 0.0

    @property
    def tilt(self) -> float:
        return 4.5 * self.gaze[0]

    def advance(self, seconds: float) -> bool:
        """Exponential gaze easing and a damped, substepped angular spring."""
        dt = max(0.0, min(seconds, 0.1))
        old = self.gaze, self.swing
        blend = 1 - math.exp(-10 * dt)
        x, y = self.gaze
        dx, dy = self.target
        self.gaze = (dx if abs(dx - x) < .002 else x + (dx - x) * blend,
                     dy if abs(dy - y) < .002 else y + (dy - y) * blend)
        steps = max(1, math.ceil(dt * 120))
        h = dt / steps
        for _ in range(steps):
            self.speed += (210 * (self.pull - self.swing) - 16 * self.speed) * h
            self.swing = max(-10.0, min(10.0, self.swing + self.speed * h))
            self.pull *= math.exp(-7 * h)
        if abs(self.pull) + abs(self.swing) + abs(self.speed) < .02:
            self.swing = self.speed = self.pull = 0.0
        moving = self.elapsed < (2.6 if self.emotion == Emotion.SHY else 1.5)
        self.elapsed += dt
        return moving or old != (self.gaze, self.swing)

    def transform(self, rect: QRectF, shift: float, rise: float) -> QTransform:
        t = self.elapsed
        dx, dy = self.gaze
        lean, tilt = 4 * dx, self.tilt
        stretch = 0.0
        if self.motion == "dodge" and t < .85:
            step = math.sin(math.pi * (t / .85) ** .65) ** 2
            lean += self.direction * 12 * step
            tilt += self.direction * 2.5 * step
        elif self.motion == "nuzzle" and t < 1.5:
            amount = math.sin(math.pi * t / 1.5) ** 2
            tilt += self.direction * 4 * amount
            lean += self.direction * 6 * amount
            rise += 3 * amount
        elif self.emotion == Emotion.SLEEPY:
            tilt += 2.0
            stretch = -.018
        transform = QTransform()
        center = rect.center()
        transform.translate(shift + lean, -rise + dy * 1.6)
        # A drag pulls from the horns. Gaze pivots closer to the waist.
        transform.translate(center.x(), rect.top() + rect.height() * .17)
        transform.rotate(self.swing)
        transform.translate(0, rect.height() * .39)
        transform.rotate(tilt)
        transform.translate(0, rect.height() * .44)
        transform.scale(1 - .65 * stretch, 1 + stretch)
        transform.translate(-center.x(), -rect.bottom())
        return transform

    def paint(self, painter: QPainter, rect: QRectF, portrait: QImage, action: QImage) -> None:
        if not action.isNull():
            size = action.size().scaled(rect.size().toSize(), Qt.KeepAspectRatio)
            target = QRectF(0, 0, size.width(), size.height())
            target.moveCenter(rect.center())
            painter.drawImage(target, action)
            return
        painter.drawImage(rect, portrait)
        if self.emotion == Emotion.SHY:
            strength = min(1.0, self.elapsed * 5, max(0.0, (2.6 - self.elapsed) * 2))
            painter.setPen(Qt.NoPen)
            for x in (.37, .63):
                center = QPointF(rect.left() + x * rect.width(), rect.top() + .322 * rect.height())
                radius = rect.width() * .075
                glow = QRadialGradient(center, radius)
                glow.setColorAt(0, QColor(255, 93, 130, round(150 * strength)))
                glow.setColorAt(1, QColor(255, 135, 168, 0))
                painter.setBrush(glow)
                painter.drawEllipse(center, radius, radius * .74)
