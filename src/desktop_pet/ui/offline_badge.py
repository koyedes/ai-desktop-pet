"""Cute pastel lavender offline status pill pinned to the pet's top-right corner."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor, QFont, QGuiApplication, QLinearGradient, QMouseEvent,
    QPainter, QPainterPath, QPaintEvent, QPen,
)
from PySide6.QtWidgets import QWidget

from ..i18n import normalize_lang, tr


class OfflineBadge(QWidget):
    """Floating pastel pill with a cute cloud-and-star icon shown only when offline."""

    clicked = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self._lang = "zh"
        self._label = tr("offline.badge", "zh")
        self.setFixedSize(84, 28)
        self._hovered = False
        self._reason = tr("offline.reason.default", "zh")
        self.setToolTip(tr("offline.badge_hint", "zh", reason=self._reason))
        self.hide()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._label = tr("offline.badge", self._lang)
        width = {"zh": 84, "ja": 102, "en": 88}[self._lang]
        self.setFixedSize(width, 28)
        self.update()

    def set_reason(self, reason: str, lang: str | None = None) -> None:
        if lang is not None:
            self.set_language(lang)
        self._reason = reason or tr("offline.reason.default", self._lang)
        self.setToolTip(tr("offline.badge_hint", self._lang, reason=self._reason))

    def place(self, anchor: QRect) -> None:
        """Pin gently to the top-right corner of the pet portrait without leaving the screen."""
        screen = QGuiApplication.screenAt(anchor.center()) or self.screen()
        area = screen.availableGeometry()
        x = anchor.right() - self.width() + 8
        y = anchor.top() - 6
        x = max(area.left() + 6, min(x, area.right() - self.width() - 6))
        y = max(area.top() + 6, min(y, area.bottom() - self.height() - 6))
        self.move(x, y)

    def enterEvent(self, event: QEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.TextAntialiasing)

            # Soft outer glow shadow matching the character's lavender-white palette.
            pill = QRectF(2.5, 2.5, self.width() - 5.0, self.height() - 5.0)
            radius = pill.height() / 2.0
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(148, 120, 206, 46 if self._hovered else 30))
            painter.drawRoundedRect(pill.adjusted(-1.0, 0.5, 1.0, 1.5), radius + 1.0, radius + 1.0)

            # Pastel lavender-white frosted capsule fill.
            grad = QLinearGradient(pill.topLeft(), pill.bottomRight())
            if self._hovered:
                grad.setColorAt(0.0, QColor(255, 253, 255, 248))
                grad.setColorAt(0.55, QColor(246, 239, 255, 244))
                grad.setColorAt(1.0, QColor(236, 224, 255, 242))
            else:
                grad.setColorAt(0.0, QColor(255, 252, 255, 234))
                grad.setColorAt(0.55, QColor(247, 241, 255, 228))
                grad.setColorAt(1.0, QColor(238, 229, 255, 224))
            border_color = QColor("#AC8CE8") if self._hovered else QColor("#CFBDF2")
            painter.setBrush(grad)
            painter.setPen(QPen(border_color, 1.25))
            painter.drawRoundedRect(pill, radius, radius)

            # Subtle top inner gloss for a glassy charm feel.
            gloss = QRectF(pill.left() + 6, pill.top() + 1.6, pill.width() - 12, pill.height() * 0.36)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 115))
            painter.drawRoundedRect(gloss, gloss.height() / 2.0, gloss.height() / 2.0)

            # Cute sleepy cloud + tiny four-point pastel star icon on the left.
            self._draw_cute_cloud_icon(painter, pill.left() + 8.5, pill.center().y())

            # Soft rounded lavender-plum typography matching the dragon girl's hair & eyes.
            font = QFont()
            font.setFamilies(["YouYuan", "Yu Gothic UI", "PingFang SC", "Microsoft YaHei UI", "Segoe UI"])
            font.setPixelSize(11)
            font.setWeight(QFont.DemiBold)
            font.setLetterSpacing(QFont.AbsoluteSpacing, 0.3 if self._lang != "zh" else 0.5)
            painter.setFont(font)
            painter.setPen(QColor("#5B3C9A") if self._hovered else QColor("#6E4FA9"))
            text_rect = QRectF(pill.left() + 26.5, pill.top(), pill.width() - 32.0, pill.height())
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self._label)

    def _draw_cute_cloud_icon(self, painter: QPainter, x: float, cy: float) -> None:
        # Fluffy pastel cloud body
        cloud = QPainterPath()
        cloud.addEllipse(QRectF(x, cy - 2.0, 7.2, 6.6))
        cloud.addEllipse(QRectF(x + 3.4, cy - 5.2, 8.2, 8.2))
        cloud.addEllipse(QRectF(x + 8.2, cy - 2.4, 6.6, 6.8))
        cloud.addRoundedRect(QRectF(x + 2.4, cy + 0.6, 10.4, 4.0), 2.0, 2.0)
        cloud = cloud.simplified()

        cloud_grad = QLinearGradient(QPointF(x, cy - 5), QPointF(x + 14, cy + 5))
        cloud_grad.setColorAt(0.0, QColor("#FFFFFF"))
        cloud_grad.setColorAt(1.0, QColor("#E4D4FF"))
        painter.setBrush(cloud_grad)
        painter.setPen(QPen(QColor("#9E7EDB"), 1.05))
        painter.drawPath(cloud)

        # Tiny rosy-pink cheek dot & sleepy wink on the cloud for extra cuteness
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(248, 166, 206, 170))
        painter.drawEllipse(QPointF(x + 4.4, cy + 1.9), 1.15, 0.85)
        painter.drawEllipse(QPointF(x + 10.6, cy + 1.9), 1.15, 0.85)

        # Tiny four-point sparkle star tucked above-right of the cloud
        sx, sy = x + 13.8, cy - 4.8
        star = QPainterPath()
        star.moveTo(sx, sy - 2.7)
        star.quadTo(sx, sy, sx + 2.7, sy)
        star.quadTo(sx, sy, sx, sy + 2.7)
        star.quadTo(sx, sy, sx - 2.7, sy)
        star.quadTo(sx, sy, sx, sy - 2.7)
        painter.setBrush(QColor("#F29EC8") if self._hovered else QColor("#D5A6F5"))
        painter.drawPath(star)
