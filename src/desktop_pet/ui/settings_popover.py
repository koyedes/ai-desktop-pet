"""Local settings card. The pet accepts or rejects each requested change."""
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QKeyEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar,
    QPushButton, QVBoxLayout, QWidget,
)

from ..ai.quota import QuotaSnapshot, format_reset, window_label
from ..characters.presets import DEFAULT, PRESETS, personal
from ..i18n import normalize_lang, tr
from ..memory.base import MemorySource
from ..memory.importer import read_cloud_file
from ..memory.sync_bridge import export_sync_bundle, import_merged_memory
from ..memory.registry import source_for_id
from ..settings import SIZES, Settings
from ..renderers.registry import RENDERERS

CHATGPT_MEMORY_URL = "https://chatgpt.com/#settings/Personalization"

BACKENDS = [
    ("codex_cli", "ChatGPT (Codex CLI)"), ("gemini", "Gemini"),
    ("deepseek", "DeepSeek"), ("claude", "Claude"), ("openai", "OpenAI API"),
]

STYLE = """
QWidget { font: 13px "Microsoft YaHei UI"; color: #514568; }
QFrame#card {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
        stop:0 rgba(255,255,255,248), stop:1 rgba(246,242,255,242));
    border: 1px solid rgba(176,152,226,190); border-radius: 22px;
}
QLabel#title { font-size: 17px; font-weight: bold; color: #493967; }
QLabel#section { font-weight: bold; padding-top: 5px; }
QPushButton {
    background: rgba(255,255,255,202); border: 1px solid #E5DDF4;
    border-radius: 14px; min-height: 26px; padding: 0 4px;
}
QPushButton:hover { background: #F1ECFF; color: #7756CD; border-color: #BCABEF; }
QPushButton:checked { background: #EAE2FF; color: #6340BF; border-color: #AD97EE; }
QPushButton:pressed { background: #DED2FF; }
QPushButton#close {
    border: none; padding: 0; border-radius: 12px; background: #F1ECFF; color: #7354B9;
}
QLabel#plan { background: #EEE7FF; color: #7051C2; border-radius: 9px; padding: 2px 9px; }
QLabel#reset { font-size: 11px; color: #807393; }
QLabel#memory { font-size: 12px; color: #7659A5; }
QLabel#bond { font-size: 11px; color: #7955BA; background: #F1EBFF;
              border-radius: 10px; padding: 3px 7px; }
QPushButton#option { min-height: 26px; border-radius: 13px; font-size: 12px; }
QProgressBar { background: #EAE4F8; border: none; border-radius: 3px; }
QProgressBar::chunk { background: #A28AEC; border-radius: 3px; }
QPushButton#refresh { min-height: 22px; border-radius: 11px; padding: 0; font-size: 16px; }
QPushButton#close:hover { background: #E4D9FF; }
"""


class MemoryWorker(QThread):
    job: Callable[[], tuple[bool, str]] | None = None
    result = (False, "")

    def run(self) -> None:
        try:
            if self.job:
                self.result = self.job()
        except UnicodeError:
            self.result = False, "请选择 UTF-8 文件"
        except ValueError as exc:
            self.result = False, str(exc)
        except OSError:
            self.result = False, "请检查文件路径和权限"
        except Exception:
            self.result = False, "记忆来源暂时不可用"
        finally:
            self.job = None


class SettingsPopover(QWidget):
    requested = Signal(str, object)
    refresh_requested = Signal()
    memory_changed = Signal()
    center_requested = Signal()

    def __init__(self, parent: QWidget, settings: Settings,
                 memory_source: MemorySource | None = None,
                 memory_dir: Path | None = None) -> None:
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.setFixedWidth(390)
        self.character_id = settings.active_character
        self.display_name = (PRESETS.get(self.character_id) or DEFAULT).display_name
        self.memory_source = memory_source or source_for_id(self.character_id, settings)
        self.memory_dir = memory_dir or settings.directory("memory_dir")
        self.memory_worker = MemoryWorker(self)
        self.memory_worker.finished.connect(self._memory_done)
        self.chips: dict[str, dict[str | int, QPushButton]] = {}
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        card = QFrame(objectName="card")
        shell.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 11, 20, 12)
        layout.setSpacing(4)
        header = QHBoxLayout()
        self.title_label = QLabel("快捷设置", objectName="title")
        header.addWidget(self.title_label)
        self.bond = QLabel(objectName="bond")
        header.addWidget(self.bond)
        header.addStretch()
        close = QPushButton("✕", objectName="close")
        close.setFixedSize(32, 32)
        close.setToolTip("关闭设置")
        close.clicked.connect(self.hide)
        header.addWidget(close)
        layout.addLayout(header)

        self.quota_box = QWidget()
        grid = QGridLayout(self.quota_box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.quota_title = QLabel("本地订阅额度", objectName="section")
        grid.addWidget(self.quota_title, 0, 0)
        self.plan = QLabel("暂无数据", objectName="plan")
        grid.addWidget(self.plan, 0, 1, Qt.AlignLeft)
        self.refresh_button = QPushButton("↻", objectName="refresh")
        self.refresh_button.setFixedSize(24, 24)
        self.refresh_button.setToolTip("刷新本地订阅额度")
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        grid.addWidget(self.refresh_button, 0, 2, Qt.AlignRight)
        self.quota_rows = []
        for i, label in enumerate(("5h", "7天"), 1):
            title = QLabel(f"{label} 剩余 —")
            bar = QProgressBar()
            bar.setFixedHeight(6)
            bar.setTextVisible(False)
            bar.setValue(0)
            reset = QLabel("—", objectName="reset")
            grid.addWidget(title, i, 0)
            grid.addWidget(bar, i, 1)
            grid.addWidget(reset, i, 2, Qt.AlignRight)
            self.quota_rows.append((title, bar, reset))
        grid.setColumnStretch(1, 1)
        layout.addWidget(self.quota_box)

        # The configuration center lays out these actions. Both views share
        # one worker, one memory source and one request channel.
        self.memory_status = QLabel(self.memory_source.label, objectName="memory")
        self.memory_status.setWordWrap(True)
        self.memory_status.setTextFormat(Qt.PlainText)
        self.sync_button = QPushButton("↻ 同步本地记忆")
        self.export_button = QPushButton("📤 导出给网页版")
        self.import_button = QPushButton("📋 导入云端记忆")
        self._exporting = False
        self.sync_button.setToolTip("只读同步本地来源，更新桌宠快照")
        self.import_button.setToolTip("备份旧版并导入剪贴板中的合并记忆。剪贴板为空时选择文件。")
        self.export_button.clicked.connect(self._export_memory)
        self.sync_button.clicked.connect(self._sync_memory)
        self.import_button.clicked.connect(self._import_memory)
        self.folder_button = QPushButton("📂 打开记忆目录")
        self.folder_button.clicked.connect(self._open_memory)
        self.web_memory_button = QPushButton("🌐 打开 ChatGPT 网页记忆页")
        self.web_memory_button.setToolTip("在默认浏览器中直达 ChatGPT 个性化记忆设置页")
        self.web_memory_button.clicked.connect(self._open_web_memory)
        options = QGridLayout()
        self.interact_label = QLabel("陪伴互动", objectName="section")
        options.addWidget(self.interact_label, 0, 0)
        options.setSpacing(5)
        self.toggles: dict[str, QPushButton] = {}
        for i, (key, label, hint) in enumerate([
            ("prefetch_pat_replies", "极速摸头缓存", "后台预生成 3 条回复，会使用模型额度"),
            ("idle_breathing", "呼吸微动", "让角色轻轻浮动"),
            ("gaze_tracking", "鼠标追随", "轻轻朝鼠标倾斜，在头顶停留一会儿试试"),
            ("care_reminder_minutes", "久坐喝水提醒", "每 45 分钟提醒一次"),
            ("auto_start", "开机自启", "登录 Windows 时启动桌宠"),
        ]):
            button = QPushButton(label, objectName="option")
            button.setToolTip(hint)
            button.setCursor(Qt.PointingHandCursor)
            button.setCheckable(True)
            button.clicked.connect(lambda checked, k=key: self.requested.emit(
                k, 45 * int(checked) if k == "care_reminder_minutes" else checked))
            options.addWidget(button, (i + 1) // 3, (i + 1) % 3)
            options.setColumnStretch((i + 1) % 3, 1)
            self.toggles[key] = button
        layout.addLayout(options)

        sizes = [(height, f"{label} {height}") for height, label in SIZES.items()]
        engines = [(key, name.removesuffix(" (预留)")) for key, name in RENDERERS]
        self.section_labels: dict[str, QLabel] = {}
        for key, title, choices in [("renderer_mode", "渲染引擎", engines), ("scale_height", "桌宠尺寸", sizes)]:
            grid = QGridLayout()
            grid.setSpacing(4)
            sec = QLabel(title, objectName="section")
            self.section_labels[key] = sec
            grid.addWidget(sec, 0, 0)
            for i, chip in enumerate(self.make_chips(key, choices), 1):
                if key == "renderer_mode":
                    chip.setToolTip(dict(RENDERERS)[choices[i-1][0]])
                grid.addWidget(chip, 0, i)
                grid.setColumnStretch(i, 1)
            layout.addLayout(grid)
        layout.addSpacing(5)
        self.center_button = QPushButton("🛠️ 打开完整配置中心")
        self.center_button.setStyleSheet("""
            QPushButton { background:#7959CA; color:white; font-weight:600; min-height:34px; }
            QPushButton:hover { background:#6443B7; }
        """)
        self.center_button.clicked.connect(self.center_requested.emit)
        layout.addWidget(self.center_button)
        self.sync(settings)

    def make_chips(self, key: str, choices: list) -> list[QPushButton]:
        self.chips[key] = {}
        for value, label in choices:
            chip = QPushButton(label, objectName="option")
            chip.setCursor(Qt.PointingHandCursor)
            chip.setCheckable(True)
            chip.clicked.connect(lambda _, k=key, v=value: self.requested.emit(k, v))
            self.chips[key][value] = chip
        return list(self.chips[key].values())

    def _open_memory(self) -> None:
        try:
            self.memory_dir.mkdir(parents=True, exist_ok=True)
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.memory_dir))):
                return
        except OSError:
            pass
        self.memory_status.setText("无法打开记忆目录")

    def _open_web_memory(self) -> None:
        if QDesktopServices.openUrl(QUrl(CHATGPT_MEMORY_URL)):
            self.memory_status.setText("已在浏览器打开 ChatGPT 记忆页")
            return
        self.memory_status.setText("无法打开浏览器")

    def _run_memory(self, job: Callable[[], tuple[bool, str]], *, exporting: bool = False) -> None:
        self._exporting = exporting
        self.export_button.setEnabled(False)
        self.sync_button.setEnabled(False)
        self.import_button.setEnabled(False)
        self.memory_status.setText(f"{self.memory_source.label}  ·  处理中…")
        self.memory_worker.job = job
        self.memory_worker.start()

    @Slot()
    def _sync_memory(self) -> None:
        self._run_memory(self.memory_source.sync)

    @Slot()
    def _export_memory(self) -> None:
        character_id, folder = self.character_id, self.memory_dir
        name = self.display_name
        self._run_memory(lambda: (True, export_sync_bundle(character_id, folder, name)), exporting=True)

    @Slot()
    def _import_memory(self) -> None:
        text = QApplication.clipboard().text().strip()
        filename = ""
        if not text:
            filename, _ = QFileDialog.getOpenFileName(
                self.import_button.window(), "导入云端记忆", "", "记忆文件 (*.md *.txt)")
            if not filename:
                return
        character_id, folder = self.character_id, self.memory_dir

        def save() -> tuple[bool, str]:
            raw = text or read_cloud_file(Path(filename))
            _, backup = import_merged_memory(character_id, raw, folder)
            return True, "已备份旧版并导入合并记忆" if backup else "已导入合并记忆"

        self._run_memory(save)

    @Slot()
    def _memory_done(self) -> None:
        self.export_button.setEnabled(True)
        self.sync_button.setEnabled(True)
        self.import_button.setEnabled(True)
        ok, details = self.memory_worker.result
        self.memory_worker.result = (False, "")
        if ok and self._exporting:
            QApplication.clipboard().setText(details)
            details = f"已复制同步包到剪贴板，可直接发给网页版{self.display_name}"
        elif ok:
            self.memory_changed.emit()
        summary = details.partition("\n")[0]
        if not ok:
            summary = f"失败 · {summary}"
        self.memory_status.setText(summary)
        self.memory_status.setToolTip(details)

    def _fit_height(self) -> None:
        if self.layout() is not None:
            self.layout().invalidate()
            self.layout().activate()
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        self.adjustSize()
        self.setFixedHeight(self.sizeHint().height())

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._fit_height()
        self.refresh_requested.emit()

    def set_quota(self, snapshot: QuotaSnapshot | None) -> None:
        self.plan.setText(snapshot.plan_type.title() if snapshot else "暂无数据")
        windows = (snapshot.primary, snapshot.secondary) if snapshot else (None, None)
        for i, (title, bar, reset) in enumerate(self.quota_rows):
            window = windows[i]
            label = window_label(window.window_minutes) if window else ("5h", "7天")[i]
            pct = round(window.remaining_pct) if window else 0
            title.setText(f"{label} 剩余 {pct}%" if window else f"{label} 剩余 —")
            bar.setValue(pct)
            reset.setText(format_reset(window.resets_at) if window else "—")

    def sync(self, settings: Settings) -> None:
        name = settings.display_name.strip() or (PRESETS.get(self.character_id) or DEFAULT).display_name
        self.display_name = name
        if "active_provider" in self.chips and personal(self.character_id):
            self.chips["active_provider"]["codex_cli"].setText(f"{name} Codex CLI")
        self.export_button.setToolTip(f"复制{name}的云端记忆、笔记、Codex 快照和近期变更，发送前请检查内容")
        self.toggles["idle_breathing"].setToolTip(f"让{name}轻轻浮动")
        self.toggles["auto_start"].setToolTip(f"登录 Windows 时启动{name}")
        for key, toggle in self.toggles.items():
            toggle.setChecked(bool(getattr(settings, key)))
        self.quota_box.setVisible(not settings.offline_mode and settings.active_provider == "codex_cli")
        self.retranslate(settings.language)
        for key, buttons in self.chips.items():
            for value, chip in buttons.items():
                chip.setChecked(getattr(settings, key) == value)

    def retranslate(self, lang: str) -> None:
        code = normalize_lang(lang)
        self.title_label.setText(tr("popover.title", code))
        self.quota_title.setText(tr("popover.quota_title", code))
        self.refresh_button.setToolTip(tr("popover.quota_refresh", code))
        self.interact_label.setText(tr("popover.section_interact", code))
        toggle_keys = {
            "prefetch_pat_replies": "popover.toggle.prefetch",
            "idle_breathing": "popover.toggle.breath",
            "gaze_tracking": "popover.toggle.gaze",
            "care_reminder_minutes": "popover.toggle.care",
            "auto_start": "popover.toggle.autostart",
        }
        for key, tr_key in toggle_keys.items():
            if key in self.toggles:
                self.toggles[key].setText(tr(tr_key, code))
        self.section_labels["renderer_mode"].setText(tr("popover.section_renderer", code))
        self.section_labels["scale_height"].setText(tr("popover.section_size", code))
        for mode in ("portrait_25d", "iki", "live2d"):
            if mode in self.chips.get("renderer_mode", {}):
                self.chips["renderer_mode"][mode].setText(tr(f"popover.renderer.{mode}", code))
        for size in (200, 280, 360):
            if size in self.chips.get("scale_height", {}):
                self.chips["scale_height"][size].setText(tr(f"popover.size.{size}", code))
        self.center_button.setText(tr("popover.open_center", code))
        self.sync_button.setText(tr("memory.sync_btn", code))
        self.import_button.setText(tr("memory.import_btn", code))
        self.export_button.setText(tr("memory.export_btn", code))
        self.web_memory_button.setText(tr("memory.web_btn", code))
        self.folder_button.setText(tr("memory.folder_btn", code))
        self._fit_height()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)
