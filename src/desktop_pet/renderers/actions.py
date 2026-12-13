"""Watch one character's actions without altering their original artwork."""
from io import BytesIO
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QFileSystemWatcher, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QImage

from ..emotion import Emotion


class ActionLibrary:
    extensions = (".webp", ".gif", ".apng", ".png")

    def __init__(self, character_dir: Path) -> None:
        self.directory = character_dir / "actions"
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # A read-only installation can still render the portrait.

    def path_for(self, emotion: Emotion) -> Path | None:
        for ext in self.extensions:
            path = self.directory / (emotion.value + ext)
            if path.is_file():
                return path
        return None


class ActionPlayer(QObject):
    changed = Signal()

    def __init__(self, library: ActionLibrary, parent: QObject) -> None:
        super().__init__(parent)
        self.library = library
        self.emotion = Emotion.IDLE
        self._frames: list[tuple[QImage, int]] = []
        self._index = 0
        self.frame = QImage()
        self.timer = QTimer(self, singleShot=True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._advance)
        self.reload_timer = QTimer(self, singleShot=True, interval=120)
        self.reload_timer.timeout.connect(self.reload)
        self.watcher = QFileSystemWatcher(self)
        if library.directory.is_dir():
            self.watcher.addPath(str(library.directory))
        self.watcher.directoryChanged.connect(lambda _: self.reload_timer.start())
        self.watcher.fileChanged.connect(lambda _: self.reload_timer.start())
        self.reload()

    def select(self, emotion: Emotion) -> None:
        self.emotion = emotion
        self.reload()

    def stop(self) -> None:
        self.timer.stop()
        self.reload_timer.stop()
        self._frames.clear()
        self._index = 0
        self.frame = QImage()
        self.changed.emit()

    def reload(self) -> None:
        self.stop()
        if self.watcher.files():
            self.watcher.removePaths(self.watcher.files())
        path = self.library.path_for(self.emotion)
        if not path:
            return
        self.watcher.addPath(str(path))
        # Close the Windows file handle immediately so artists can replace a playing asset.
        try:
            data = path.read_bytes()
        except OSError:
            return
        try:
            with Image.open(BytesIO(data)) as image:
                count = max(1, int(getattr(image, "n_frames", 1)))
                frames: list[tuple[QImage, int]] = []
                for idx in range(count):
                    image.seek(idx)
                    rgba = image.convert("RGBA")
                    qimg = QImage(
                        rgba.tobytes(), rgba.width, rgba.height, QImage.Format_RGBA8888
                    ).copy()
                    delay = max(16, int(image.info.get("duration", 67) or 67))
                    frames.append((qimg, delay))
        except (ValueError, SyntaxError, OSError, Image.DecompressionBombError):
            self.stop()
            return
        if not frames:
            return
        self._frames = frames
        self._index = 0
        self._advance()

    def total_duration_ms(self) -> int:
        return sum(delay for _, delay in self._frames)

    def _advance(self) -> None:
        if not self._frames:
            return
        qimg, delay = self._frames[self._index]
        self.frame = qimg
        self.changed.emit()
        if len(self._frames) > 1:
            self._index = (self._index + 1) % len(self._frames)
            self.timer.start(delay)
