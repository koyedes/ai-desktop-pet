"""Hover controls and placement for the two floating tool windows."""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QPushButton, QVBoxLayout, QWidget

from ..i18n import normalize_lang, tr
from .settings_popover import SettingsPopover

STYLE = """
QFrame#dock {
    background: rgba(255,255,255,236); border: 1px solid rgba(176,152,226,190);
    border-radius: 26px;
}
QPushButton {
    border: none; border-radius: 19px; background: transparent;
    color: #71599E; font: 21px "Segoe UI Symbol";
}
QPushButton:hover { background: #F1ECFF; color: #8B6CE8; }
QPushButton:checked { background: #E4DAFF; color: #623BC4; }
QPushButton:pressed { background: #D9CBFF; }
QPushButton#lock, QPushButton#chat { font: 17px "Segoe UI Emoji"; }
QPushButton#quit { font-size: 17px; }
"""


class _DockTooltip(QWidget):
    """Paint in logical pixels so Qt rasterizes at the target monitor's DPI."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(13)
        self.setFont(font)
        self._text = ""

    def setText(self, text: str) -> None:
        self._text = text
        metrics = self.fontMetrics()
        self.resize(metrics.horizontalAdvance(text) + 26, max(30, metrics.height() + 12))
        self.update()

    def text(self) -> str:
        return self._text

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            pill = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            radius = pill.height() / 2
            painter.setPen(QColor(196, 178, 240, 180))
            painter.setBrush(QColor(58, 42, 92, 240))
            painter.drawRoundedRect(pill, radius, radius)
            painter.setPen(Qt.white)
            painter.drawText(self.rect(), Qt.AlignCenter, self._text)


class HoverDock(QWidget):
    def __init__(self, pet: QWidget, popover: SettingsPopover) -> None:
        super().__init__(pet, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.pet = pet
        self.popover = popover
        self.setStyleSheet(STYLE)
        self._lang = "zh"
        self._locked = False
        self._tip = _DockTooltip(self)
        self._tip_button: QPushButton | None = None
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        frame = QFrame(objectName="dock")
        shell.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(7, 8, 7, 8)
        layout.setSpacing(4)
        self.buttons: dict[str, QPushButton] = {}
        for name, symbol, tip in [
            ("chat", "💬", "聊天"),
            ("pat", "♡", "摸摸头"), ("settings", "⚙", "设置与模型"),
            ("lock", "🔓", "锁定位置"), ("quit", "✕", "退出桌宠"),
        ]:
            button = QPushButton(symbol, objectName=name)
            button.setAccessibleName(tip)
            button.setFixedSize(38, 38)
            button.setCursor(Qt.PointingHandCursor)
            button.installEventFilter(self)
            layout.addWidget(button)
            self.buttons[name] = button
        self.buttons["lock"].setCheckable(True)
        self.buttons["settings"].clicked.connect(self.toggle_settings)
        self.setFixedSize(54, 226)
        self.grace = QTimer(self, singleShot=True, interval=420)
        self.grace.timeout.connect(self._hide_if_idle)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setEasingCurve(QEasingCurve.InOutQuad)
        self.fade.setDuration(160)
        self.fade.finished.connect(self._finished)
        self.setWindowOpacity(0.0)
        self.hovered: set[QObject] = set()
        for widget in (pet, self, popover):
            widget.installEventFilter(self)

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self.buttons["chat"].setAccessibleName(tr("dock.chat", self._lang))
        self.buttons["pat"].setAccessibleName(tr("dock.pat", self._lang))
        self.buttons["settings"].setAccessibleName(tr("dock.settings", self._lang))
        self.buttons["lock"].setAccessibleName(
            tr("dock.unlock" if self._locked else "dock.lock", self._lang)
        )
        self.buttons["quit"].setAccessibleName(tr("dock.quit", self._lang))
        if self._tip_button is not None and self._tip.isVisible():
            self._show_tip(self._tip_button)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        button = self.buttons["lock"]
        button.setChecked(locked)
        button.setText("🔒" if locked else "🔓")
        tip = tr("dock.unlock" if locked else "dock.lock", self._lang)
        button.setAccessibleName(tip)
        if self._tip_button is button:
            self._show_tip(button)

    def _show_tip(self, button: QPushButton) -> None:
        self._tip_button = button
        self._tip.setText(button.accessibleName())
        rect = button.rect()
        top_left = button.mapToGlobal(rect.topLeft())
        screen = QGuiApplication.screenAt(top_left) or self.screen()
        area = screen.availableGeometry()
        gap = 8
        dock_on_right = self.geometry().center().x() >= self.pet.geometry().center().x()
        right_x = self.geometry().right() + 1 + gap
        left_x = self.x() - gap - self._tip.width()
        if dock_on_right and right_x + self._tip.width() <= area.right() + 1:
            x = right_x
        elif not dock_on_right and left_x >= area.left():
            x = left_x
        else:
            x = left_x if left_x >= area.left() else right_x
        y = top_left.y() + (rect.height() - self._tip.height()) // 2
        self._tip.move(
            max(area.left(), min(x, area.right() + 1 - self._tip.width())),
            max(area.top(), min(y, area.bottom() + 1 - self._tip.height())),
        )
        self._tip.show()
        self._tip.raise_()

    def _hide_tip(self) -> None:
        self._tip_button = None
        self._tip.hide()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        kind = event.type()
        if isinstance(obj, QPushButton) and obj in self.buttons.values():
            if kind in (QEvent.Enter, QEvent.HoverEnter) and self._tip_button is not obj:
                self._show_tip(obj)
            elif kind in (QEvent.Leave, QEvent.HoverLeave, QEvent.Hide) and self._tip_button is obj:
                self._hide_tip()
            return False
        if obj is self and kind in (QEvent.Leave, QEvent.Hide):
            self._hide_tip()
            self.hovered.discard(self)
        if obj is self.popover:
            if kind == QEvent.Hide:
                self.grace.start()
            elif kind == QEvent.Resize and self.popover.isVisible():
                self.place()
        elif kind == QEvent.Enter:
            self.hovered.add(obj)
            self.reveal()
        elif kind == QEvent.Leave:
            self.hovered.discard(obj)
            self.grace.start()
        elif obj is self.pet and kind in (QEvent.Move, QEvent.Resize):
            self.place()
        return False

    def place(self) -> None:
        # Follow the visible portrait, excluding transparent motion padding.
        pet = self.pet.contentsRect().translated(self.pet.pos())
        screen = QGuiApplication.screenAt(pet.center()) or self.pet.screen()
        area = screen.availableGeometry()
        gap = 8

        def position(widget: QWidget, x: int) -> None:
            y = pet.center().y() - widget.height() // 2
            widget.move(max(area.left(), min(x, area.right() + 1 - widget.width())),
                        max(area.top(), min(y, area.bottom() + 1 - widget.height())))

        right = pet.right() + 1 + gap
        left = pet.left() - gap - self.width()
        on_right = right + self.width() <= area.right() + 1
        position(self, right if on_right else left)
        group = pet.united(self.geometry())
        card = self.popover
        after = group.right() + 1 + gap
        before = group.left() - gap - card.width()
        if on_right and after + card.width() > area.right() + 1:
            on_right = before < area.left() and area.right() - group.right() >= group.left() - area.left()
        position(card, after if on_right else before)

    def _animate(self, opacity: float) -> None:
        self.fade.stop()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(opacity)
        self.fade.start()

    def reveal(self) -> None:
        self.grace.stop()
        self.place()
        self.show()
        self._animate(1.0)

    def _hide_if_idle(self) -> None:
        if not self.hovered and not self.popover.isVisible() and self.isVisible():
            self._animate(0.0)

    def _finished(self) -> None:
        if self.fade.endValue() == 0.0:
            self.hide()

    def open_settings(self) -> None:
        self.popover._fit_height()
        self.reveal()
        self.popover.show()
        self.place()
        self.popover.raise_()

    def toggle_settings(self) -> None:
        if self.popover.isVisible():
            self.popover.hide()
        else:
            self.open_settings()
