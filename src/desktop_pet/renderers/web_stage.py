"""Local model discovery and the transparent Studio host."""
from collections.abc import Callable
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode

from PySide6.QtCore import QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QWidget

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
except (ImportError, OSError):
    QWebEngineView = None

from ..emotion import Emotion
from ..settings import Settings
from .base import AvatarRenderer, RendererKind, normalized


HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<style>html,body,canvas{margin:0;width:100%;height:100%;overflow:hidden;background:transparent}</style>
<canvas id="avatar"></canvas>
<script>
const canvas = document.getElementById("avatar");
const gl = canvas.getContext("webgl2", {alpha:true, premultipliedAlpha:true});
const state = { emotion: "idle", gaze: [0, 0] };
let model = null;
// A host supplies an Iki or Cubism wrapper once its assets are ready.
function attachModel(adapter) {
  model = adapter;
  model.setEmotion(state.emotion);
  model.setGaze(...state.gaze);
}
function setEmotion(value) { state.emotion = value; model?.setEmotion(value); }
function setGaze(x, y) { state.gaze = [x, y]; model?.setGaze(x, y); }
function triggerMotion(name) { model?.triggerMotion(name); }
function setSpeaking(active) { model?.setSpeaking?.(active); }
window.petBridge = { setEmotion, setGaze, triggerMotion, setSpeaking };
new ResizeObserver(() => {
  canvas.width = Math.round(canvas.clientWidth * devicePixelRatio);
  canvas.height = Math.round(canvas.clientHeight * devicePixelRatio);
  gl?.viewport(0, 0, canvas.width, canvas.height);
}).observe(canvas);
</script>
</html>"""


class WebStageAdapter(AvatarRenderer):
    pattern: str
    html_template = HTML_TEMPLATE

    def __init__(self, character_dir: Path, send_script: Callable[[str], None] | None = None):
        self.model_dir = character_dir / self.kind.value
        self.send_script = send_script

    def available_model_path(self) -> Path | None:
        return next((p for p in sorted(self.model_dir.glob(self.pattern)) if p.is_file()), None)

    def _send(self, method: str, *args: str | float | bool) -> None:
        if self.send_script:
            self.send_script(f"window.petBridge.{method}(...{json.dumps(args)});")

    def set_emotion(self, emotion: Emotion) -> None:
        self._send("setEmotion", emotion.value)

    def set_gaze(self, dx: float, dy: float) -> None:
        self._send("setGaze", normalized(dx), normalized(dy))

    def trigger_motion(self, motion: str) -> None:
        self._send("triggerMotion", motion)

    def set_speaking(self, active: bool) -> None:
        self._send("setSpeaking", active)


class IkiRenderer(WebStageAdapter):
    kind = RendererKind.IKI
    pattern = "*.iki"


class _StudioFiles(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".css": "text/css", ".wasm": "application/wasm"}

    def log_message(self, format, *args):
        logging.debug(format, *args)

    def list_directory(self, path):
        self.send_error(404)

    def send_head(self):
        path = Path(self.translate_path(self.path)).resolve()
        root = Path(self.directory).resolve()
        # A custom dist directory can contain unrelated personal files.
        # Serve only the pet entry point, web assets and character resources.
        relative = path.relative_to(root) if path.is_relative_to(root) else None
        if relative is None or (relative.parts and relative.parts[0] not in {
                "index.html", "assets", "characters", "manifest.webmanifest",
                "icon-192.png", "icon-512.png", "apple-touch-icon.png"}):
            self.send_error(404)
            return None
        return super().send_head()


class Live2DRenderer(WebStageAdapter):
    kind = RendererKind.LIVE2D
    pattern = "*.model3.json"

    def __init__(self, character_dir: Path, send_script: Callable[[str], None] | None = None,
                 *, dist: Path | None = None, character_id: str = ""):
        super().__init__(character_dir, send_script)
        self.character_id = character_id or character_dir.name
        self.dist = dist or Settings.resolve_path("", Settings.live2d_dist_dir, character_dir.parent.parent)
        self.view: QWebEngineView | None = None
        self.server: ThreadingHTTPServer | None = None
        self.ready = False
        self._pending: dict[str, tuple[str | float | bool, ...]] = {}

    def studio_rig(self) -> Path | None:
        rig = self.dist / "characters" / self.character_id / "rig.json"
        if (self.dist / "index.html").is_file() and rig.is_file():
            return rig
        return None

    def available_model_path(self) -> Path | None:
        # Keep standalone Cubism discovery for callers supplying their own adapter.
        return self.studio_rig() or super().available_model_path()

    def supported(self) -> bool:
        return (self.studio_rig() is not None and QWebEngineView is not None
                and QApplication.platformName() not in {"offscreen", "minimal"})

    def start_server(self) -> str:
        if self.server is None:
            server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_StudioFiles, directory=self.dist))
            try:
                Thread(target=server.serve_forever, args=(.05,), daemon=True,
                       name="pet-studio").start()
            except RuntimeError:
                server.server_close()
                raise
            self.server = server
        query = urlencode({"char": self.character_id, "embedPet": 1})
        return f"http://127.0.0.1:{self.server.server_port}/?{query}"

    def set_geometry(self, rect: QRect) -> None:
        if self.view is not None:
            # The embed reserves 3% per side for animation. Align the painted
            # silhouette with PetWindow's original seven-zone hit rectangle.
            dx, dy = round(rect.width()*.032), round(rect.height()*.032)
            self.view.setGeometry(rect.adjusted(-dx, -dy, dx, dy))

    def attach(self, parent: QWidget, failed: Callable[[], None],
               on_ready: Callable[[], None] | None = None) -> None:
        url = self.start_server()
        view = self.view = QWebEngineView(parent)
        view.setAttribute(Qt.WA_TranslucentBackground)
        view.setAttribute(Qt.WA_TransparentForMouseEvents)
        view.setFocusPolicy(Qt.NoFocus)
        view.page().setBackgroundColor(QColor(Qt.transparent))
        self.set_geometry(parent.contentsRect())
        self.send_script = view.page().runJavaScript
        probe = QTimer(view, interval=40)
        deadline = QTimer(view, interval=15000, singleShot=True)

        def fail(*details):
            if self.view is view:
                logging.warning("Studio WebGL view failed to initialize or stopped: %s", details)
                failed()

        def status(result):
            if self.view is not view or self.ready:
                return
            if result == "failed":
                fail("WebGL initialization failed")
            elif result == "ready":
                probe.stop()
                deadline.stop()
                self.ready = True
                for method, args in self._pending.items():
                    self._send(method, *args)
                self._pending.clear()
                if on_ready is not None:
                    on_ready()
                parent.update()

        def check():
            if self.view is view:
                view.page().runJavaScript("document.documentElement.dataset.petStatus", status)

        def loaded(ok):
            if self.view is view:
                if ok:
                    probe.start()
                else:
                    fail("page load failed")

        probe.timeout.connect(check)
        deadline.timeout.connect(fail)
        view.renderProcessTerminated.connect(fail)
        view.loadFinished.connect(loaded)
        deadline.start()
        view.load(QUrl(url))
        view.show()

    def _send(self, method: str, *args: str | float | bool) -> None:
        if self.view is not None and not self.ready:
            # Only the latest gaze/emotion/motion/speech matters during loading.
            self._pending[method] = args
        else:
            super()._send(method, *args)

    def close(self) -> None:
        self.send_script = None
        self.ready = False
        self._pending.clear()
        if self.view is not None:
            view, self.view = self.view, None
            view.stop()
            view.hide()
            view.deleteLater()
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
