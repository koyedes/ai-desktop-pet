from PySide6.QtCore import QPoint, QPropertyAnimation, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent, QPaintEvent, QPainter
from PySide6.QtWidgets import QLabel, QWidget
from ..emotion import parse_emotion


class SpeechBubble(QLabel):
    speaking = Signal(bool)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint |
                         Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("""
            QLabel {
                background: transparent;
                border: none;
                padding: 10px 14px;
                color: #47365f;
                font: 15px "Microsoft YaHei UI";
            }
        """)
        self.timer = QTimer(self, singleShot=True)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(350)
        self.fade.setStartValue(1.0)
        self.fade.setEndValue(0.0)
        self.fade.finished.connect(self.hide)
        self.timer.timeout.connect(self.fade.start)
        self.timer.timeout.connect(lambda: self.speaking.emit(False))

    def paintEvent(self, event: QPaintEvent) -> None:
        # A translucent top-level label may skip the stylesheet background on Windows.
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setBrush(QColor(252, 249, 255, 244))
            painter.setPen(QColor("#c7b4df"))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 16, 16)
        super().paintEvent(event)

    def say(self, message: str, anchor: QRect, *, thinking: bool = False) -> None:
        _, message = parse_emotion(message)
        self.timer.stop()
        self.fade.stop()
        self.setWindowOpacity(1.0)
        self.setText(message)
        self.ensurePolished()
        width = min(290, max(120, self.fontMetrics().horizontalAdvance(message) + 36))
        self.resize(width, max(46, self.heightForWidth(width) + 4))
        self.place(anchor)
        self.show()
        self.raise_()
        if not thinking:
            self.timer.start(8000)
        self.speaking.emit(not thinking)

    def hideEvent(self, event) -> None:
        self.timer.stop()
        self.speaking.emit(False)
        super().hideEvent(event)

    def place(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or self.screen()
        area = screen.availableGeometry()
        x = anchor.center().x() - self.width() // 2
        y = anchor.top() - self.height() - 8
        if y < area.top():
            y = anchor.bottom() + 8
        self.move(QPoint(max(area.left(), min(x, area.right() - self.width() + 1)),
                         max(area.top(), min(y, area.bottom() - self.height() + 1))))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.timer.stop()
        self.fade.stop()
        self.hide()
        event.accept()
