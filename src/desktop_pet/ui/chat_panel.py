"""Floating chat archive, composer and session controls."""
from datetime import date, datetime
import logging
import re
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QPropertyAnimation, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QMouseEvent, QShowEvent
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from ..ai.quota import QuotaSnapshot, format_quota, format_reset, window_label
from ..history import ChatHistory, ChatRecord
from ..emotion import parse_emotion
from ..i18n import normalize_lang, tr

STYLE = """
QWidget { font: 13px "Microsoft YaHei UI"; color: #514568; }
QFrame#drawer {
    background: qlineargradient(x1:0,y1:0,x2:0.5,y2:1,
        stop:0 rgba(255,255,255,249), stop:1 rgba(244,239,255,245));
    border: 1px solid #CDBEEB; border-radius: 21px;
}
QLabel#name { font-size: 17px; font-weight: bold; color: #513C7B; }
QLabel#quota { font-size: 11px; background: #EEE8FF; color: #6746BB;
    border-radius: 11px; padding: 3px 7px; }
QPushButton { border: none; color: #775BB6; background: transparent;
    padding: 4px; border-radius: 10px; font-size: 12px; }
QPushButton:hover { background: #EAE1FF; }
QPushButton#send { background: #8B6CE8; color: white; border-radius: 15px; font-size: 13px; }
QPushButton#send:hover { background: #7956DF; }
QPushButton#clearConfirm { background: #E85D75; color: white; font-weight: bold; }
QPushButton#clearConfirm:hover { background: #D94862; }
QPushButton:disabled, QPushButton#send:disabled { color: #A59ABF; background: #EDE8F9; }
QPlainTextEdit { border: 1px solid #DCD1F6; background: white; border-radius: 14px;
    padding: 4px 7px; selection-background-color: #967AE4; }
QPlainTextEdit:focus { border-color: #AA90EC; }
QScrollArea, QWidget#messages { background: transparent; border: none; }
QScrollBar:vertical { width: 5px; background: transparent; }
QScrollBar::handle:vertical { background: #D6C9F3; border-radius: 2px; min-height: 22px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QLabel#user, QLabel#assistant { border-radius: 13px; padding: 7px 11px; }
QLabel#user { background: #8B6CE8; color: white; }
QLabel#assistant { background: rgba(255,255,255,235); border: 1px solid #E0D6F7; }
QLabel#meta { font-size: 11px; color: #897BA3; }
QLabel#typing { font-size: 12px; color: #795BB7; }
QFrame#offlineBanner {
    background: rgba(243, 236, 255, 225);
    border: 1px solid #D9C9F5;
    border-radius: 12px;
}
QLabel#offlineText { font-size: 11px; color: #6B4DA8; }
QPushButton#offlineLink {
    font-size: 11px; color: #7752C8; background: rgba(255,255,255,210);
    border: 1px solid #D5C5F4; border-radius: 9px; padding: 2px 8px;
}
QPushButton#offlineLink:hover { background: #EDE3FF; }
"""


class Composer(QPlainTextEdit):
    submit = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if event.modifiers() & Qt.ShiftModifier:
                self.insertPlainText("\n")
            else:
                self.submit.emit()
            return
        super().keyPressEvent(event)


class ChatPanel(QWidget):
    submitted = Signal(str)
    opened = Signal()
    distill_requested = Signal()
    configure_ai_requested = Signal()

    def __init__(self, parent: QWidget, history: ChatHistory) -> None:
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.history = history
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(354, 456)
        self.setStyleSheet(STYLE)
        self._drag: QPoint | None = None
        self._placed = False
        self._loaded = False
        self._first = 0
        self._date: date | None = None
        self._clear_armed = False
        self._clear_timer = QTimer(self, singleShot=True, interval=4000)
        self._clear_timer.timeout.connect(self._reset_clear)
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        card = QFrame(objectName="drawer")
        shell.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(8)

        self.header = QWidget()
        header = QHBoxLayout(self.header)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(1)
        self.name = QLabel(objectName="name")
        self.name.setTextFormat(Qt.PlainText)
        self.quota = QLabel("暂无额度数据", objectName="quota")
        header.addWidget(self.name)
        header.addSpacing(3)
        header.addWidget(self.quota)
        header.addStretch()
        self.new_button = QPushButton("新对话")
        self.distill_button = QPushButton("✨ 记精华")
        self.distill_button.setToolTip("提炼本轮对话记忆")
        self.distill_button.clicked.connect(self.distill_requested.emit)
        self.clear_button = QPushButton("清空")
        self.close_button = QPushButton("✕")
        self.close_button.setToolTip("关闭聊天")
        for button in (self.new_button, self.distill_button, self.clear_button, self.close_button):
            header.addWidget(button)
        self.new_button.clicked.connect(self._new_session)
        self.clear_button.clicked.connect(self._clear)
        self.close_button.clicked.connect(self.hide)
        self.header.installEventFilter(self)
        layout.addWidget(self.header)

        self.offline_banner = QFrame(objectName="offlineBanner")
        banner_layout = QHBoxLayout(self.offline_banner)
        banner_layout.setContentsMargins(10, 5, 8, 5)
        banner_layout.setSpacing(6)
        self.offline_label = QLabel("离线陪伴中 · 本地互动与记录正常可用", objectName="offlineText")
        self.offline_label.setTextFormat(Qt.PlainText)
        self.offline_config_button = QPushButton("配置 AI", objectName="offlineLink")
        self.offline_config_button.setCursor(Qt.PointingHandCursor)
        self.offline_config_button.clicked.connect(self.configure_ai_requested.emit)
        banner_layout.addWidget(self.offline_label, 1)
        banner_layout.addWidget(self.offline_config_button)
        self.offline_banner.hide()
        layout.addWidget(self.offline_banner)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget(objectName="messages")
        self.rows = QVBoxLayout(content)
        self.rows.setContentsMargins(1, 6, 7, 6)
        self.rows.setAlignment(Qt.AlignTop)
        self.rows.setSpacing(7)
        self.earlier = QPushButton("加载更早的记录")
        self.earlier.clicked.connect(self._older)
        self.rows.addWidget(self.earlier, alignment=Qt.AlignHCenter)
        self.scroll.setWidget(content)
        layout.addWidget(self.scroll, 1)
        self.slide = QPropertyAnimation(self.scroll.verticalScrollBar(), b"value", self)
        self.slide.setDuration(170)
        # Let QScrollArea finish laying out newly added rows before reading its range.
        self._settle = QTimer(self, singleShot=True, interval=16)
        self._settle.timeout.connect(self._scroll_down)
        self._offset: int | None = None
        self._offline = False
        self._lang = "zh"
        self._display_name = ""
        self.status = QLabel(objectName="typing")
        self.status.hide()
        layout.addWidget(self.status)

        compose = QHBoxLayout()
        self.input = Composer()
        self.input.setFixedHeight(54)
        self.input.submit.connect(self._send)
        self.send_button = QPushButton("发送", objectName="send")
        self.send_button.setFixedSize(54, 34)
        self.send_button.clicked.connect(self._send)
        compose.addWidget(self.input)
        compose.addWidget(self.send_button)
        layout.addLayout(compose)

    def set_display_name(self, name: str) -> None:
        self._display_name = name
        self.setWindowTitle(tr("chat.window_title", self._lang, name=name))
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.ElideRight, 60))
        self.name.setToolTip(name)
        self.input.setPlaceholderText(tr("chat.placeholder", self._lang, name=name))

    def retranslate(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        if self._display_name:
            self.set_display_name(self._display_name)
        self.new_button.setText(tr("chat.new_session", self._lang))
        self.distill_button.setText(tr("chat.distill", self._lang))
        self.distill_button.setToolTip(tr("chat.distill_tip", self._lang))
        self.clear_button.setText(
            tr("chat.clear_confirm" if self._clear_armed else "chat.clear", self._lang)
        )
        self.close_button.setToolTip(tr("chat.close_tip", self._lang))
        self.earlier.setText(tr("chat.load_earlier", self._lang))
        self.send_button.setText(tr("chat.send", self._lang))
        self.offline_label.setText(tr("chat.offline_banner", self._lang))
        self.offline_config_button.setText(tr("chat.configure_ai", self._lang))
        if self._offline:
            self.quota.setText(tr("offline.badge", self._lang))

    def set_history(self, history: ChatHistory) -> None:
        self._reset_clear()
        self.history = history
        self._reload()

    def set_offline(self, offline: bool, reason: str = "") -> None:
        self._offline = offline
        self.offline_banner.setVisible(offline)
        if reason:
            self.offline_banner.setToolTip(reason)
        if offline:
            self.quota.setVisible(True)
            self.quota.setText(tr("offline.badge", self._lang))
            self.quota.setToolTip(reason or tr("offline.reason.default", self._lang))

    def set_quota(self, snapshot: QuotaSnapshot | None, local: bool) -> None:
        if self._offline:
            self.quota.setVisible(True)
            self.quota.setText(tr("offline.badge", self._lang))
            return
        self.quota.setVisible(local)
        self.quota.setText(format_quota(snapshot, compact=True))
        details = []
        if snapshot:
            for window in (snapshot.primary, snapshot.secondary):
                if window:
                    details.append(f"{window_label(window.window_minutes)} {format_reset(window.resets_at)}")
        self.quota.setToolTip("\n".join(details) or "尚未找到本地订阅额度")

    def toggle(self, dock: QWidget) -> None:
        if self.isVisible():
            self.hide()
            return
        pet = self.parentWidget().geometry()
        area = (QGuiApplication.screenAt(pet.center()) or self.screen()).availableGeometry()
        if not self._placed or self.geometry().intersects(pet) or not area.contains(self.geometry()):
            self.setFixedSize(354, 456)
            # On compact screens a centered pet can leave neither side wide enough.
            if max(pet.left() - area.left(), area.right() - pet.right()) < self.width() + 8:
                vertical = max(pet.top() - area.top(), area.bottom() - pet.bottom())
                self.setFixedHeight(min(self.height(), max(160, vertical - 8)))
            for anchor in (pet.united(dock.geometry()), pet):
                options = [
                    QPoint(anchor.right() + 9, pet.center().y() - self.height() // 2),
                    QPoint(anchor.left() - 8 - self.width(), pet.center().y() - self.height() // 2),
                    QPoint(pet.center().x() - self.width() // 2, pet.top() - 8 - self.height()),
                    QPoint(pet.center().x() - self.width() // 2, pet.bottom() + 9),
                ]
                for point in options:
                    self._move_inside(point, area)
                    if not self.geometry().intersects(anchor):
                        break
                else:
                    continue
                break
            self._placed = True
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def _move_inside(self, point: QPoint, area: QRect) -> None:
        self.move(max(area.left(), min(point.x(), area.right() + 1 - self.width())),
                  max(area.top(), min(point.y(), area.bottom() + 1 - self.height())))

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if obj is self.header and isinstance(event, QMouseEvent):
            pos = event.globalPosition().toPoint()
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag = pos - self.pos()
            elif event.type() == QEvent.MouseMove and self._drag is not None:
                screen = QGuiApplication.screenAt(pos) or self.screen()
                self._move_inside(pos - self._drag, screen.availableGeometry())
            elif event.type() == QEvent.MouseButtonRelease:
                self._drag = None
        return False

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._loaded:
            self._reload()
        elif self._offset is None:
            self._settle.start()
        self.opened.emit()

    def _send(self) -> None:
        text = self.input.toPlainText().strip()
        if text and self.send_button.isEnabled():
            self.submitted.emit(text)

    def set_busy(self, busy: bool, typing: bool = False) -> None:
        for button in (self.send_button, self.new_button, self.distill_button, self.clear_button):
            button.setEnabled(not busy)
        self.status.setText(f"{self.name.toolTip()}正在输入…")
        self.status.setVisible(typing)

    def show_status(self, message: str) -> None:
        self.status.setText(message)
        self.status.show()

    def storage_error(self) -> None:
        logging.exception("Could not access local chat history")
        self.status.setText("无法读写本地记录，请检查文件权限。")
        self.status.show()

    def _reset_clear(self) -> None:
        if not self._clear_armed:
            return
        self._clear_armed = False
        self._clear_timer.stop()
        self.clear_button.setObjectName("")
        self.clear_button.setText("清空")
        self.clear_button.style().unpolish(self.clear_button)
        self.clear_button.style().polish(self.clear_button)

    def _new_session(self) -> None:
        self._reset_clear()
        try:
            self.status.hide()
            self.add_record(self.history.insert_divider())
        except OSError:
            self.storage_error()

    def _clear(self) -> None:
        if not self._clear_armed:
            self._clear_armed = True
            self.clear_button.setObjectName("clearConfirm")
            self.clear_button.setText("确认清空?")
            self.clear_button.style().unpolish(self.clear_button)
            self.clear_button.style().polish(self.clear_button)
            self.show_status("再点一次「确认清空?」将永久删除全部聊天记录")
            self._clear_timer.start()
            return
        self._reset_clear()
        try:
            self.history.clear()
            self.status.hide()
            self._reload()
        except OSError:
            self.storage_error()

    def _older(self) -> None:
        self._reload(older=True)

    def _reload(self, older: bool = False) -> None:
        bar = self.scroll.verticalScrollBar()
        offset = bar.maximum() - bar.value()
        try:
            count = len(self.history)
            limit = count - self._first + 30 if older else 30
            records, more = self.history.load_page(limit)
        except OSError:
            self.storage_error()
            return
        self._loaded = True
        self._first = count - len(records)
        self._date = None
        self.earlier.setVisible(more)
        while self.rows.count() > 1:
            widget = self.rows.takeAt(1).widget()
            widget.hide()
            widget.deleteLater()
        for record in records:
            self._render(record)
        self.slide.stop()
        self._offset = offset if older else 0
        self._settle.start()

    def add_record(self, record: ChatRecord) -> None:
        self._render(record)
        self._offset = None
        self._settle.start()

    def _scroll_down(self) -> None:
        bar = self.scroll.verticalScrollBar()
        self.slide.stop()
        if self._offset is not None:
            bar.setValue(bar.maximum() - self._offset)
            self._offset = None
            return
        self.slide.setStartValue(bar.value())
        self.slide.setEndValue(bar.maximum())
        self.slide.start()

    def _meta(self, text: str) -> None:
        label = QLabel(objectName="meta")
        label.setTextFormat(Qt.PlainText)
        label.setText(text)
        self.rows.addWidget(label, alignment=Qt.AlignHCenter)

    def _render(self, record: ChatRecord) -> None:
        stamp = datetime.fromtimestamp(record.ts)
        if stamp.date() != self._date:
            self._date = stamp.date()
            days = (date.today() - self._date).days
            self._meta({0: "今天", 1: "昨天"}.get(days, self._date.isoformat()))
        if record.role == "divider":
            self._meta(f"— {record.text} —")
            return
        bubble = QLabel(self.scroll.widget(), objectName=record.role)
        bubble.setTextFormat(Qt.PlainText)
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bubble.setWordWrap(True)
        # Older archives may contain tags. Reading history must not replay motions.
        text = parse_emotion(record.text)[1] if record.role == "assistant" else record.text
        # QLabel wraps Chinese naturally but clips long unbroken URLs and identifiers.
        display = re.sub(r"[!-~]{16,}", lambda match: "\u200b".join(
            match[0][i:i + 15] for i in range(0, len(match[0]), 15)), text)
        bubble.setText(display)
        bubble.ensurePolished()
        width = max((bubble.fontMetrics().horizontalAdvance(line)
                     for line in text.splitlines()), default=0)
        bubble.setFixedWidth(min(252, max(48, width + 30)))
        bubble.setFixedHeight(max(36, bubble.heightForWidth(bubble.width())))
        user = record.role == "user"
        self.rows.addWidget(bubble, alignment=Qt.AlignRight if user else Qt.AlignLeft)
        if not user:
            self.rows.addWidget(QLabel(stamp.strftime("%H:%M"), objectName="meta"),
                                alignment=Qt.AlignLeft)
