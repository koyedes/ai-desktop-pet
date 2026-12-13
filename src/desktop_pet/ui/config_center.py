"""Windowed visual configuration for the portable desktop pet."""
from collections.abc import Callable
from pathlib import Path
import sys

from PySide6.QtCore import QSignalBlocker, Qt, QThread, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from ..ai.http_providers import API_DEFAULTS, create_http_provider
from ..ai.quota import QuotaSnapshot, format_reset, window_label
from ..characters.presets import available_characters, personal, workspace
from ..characters.models import CharacterProfile
from ..health import check_environment, codex_status
from ..i18n import LANGUAGES, normalize_lang, tr
from ..settings import CODEX_MODELS, REASONING_EFFORTS, ROOT, Settings
from .settings_popover import BACKENDS, SettingsPopover

TABS = {"ai": "🧠  AI 与模型", "paths": "🎭  角色与路径",
        "memory": "📚  记忆与同步", "health": "🩺  环境体检与重置"}
PROVIDER_HINTS = {
    "codex_cli": "使用本机已登录的 Codex 回复和提炼记忆，消耗本机订阅额度。",
    "offline": "纯本地桌宠模式，无需任何 AI 终端或 API；保留触摸互动、好感度养成与本地聊天记录。",
    "gemini": "使用 Google 的 Gemini 模型，适合日常问答。",
    "deepseek": "使用 DeepSeek 模型，适合一起梳理复杂问题。",
    "claude": "使用 Anthropic 的 Claude 模型，适合阅读和写作。",
    "openai": "使用 OpenAI API 模型，API 费用与 ChatGPT 订阅分开计算。",
}
PATHS = {
    "art_dir": ("立绘与素材目录", "存放立绘原图和各角色的动作文件夹。"),
    "live2d_dist_dir": ("Live2D 渲染包目录", "请选择包含 index.html 和 characters 的 dist 文件夹。"),
    "history_dir": ("聊天记录目录", "保存对话。换目录后，原记录仍在旧位置。"),
    "memory_dir": ("长期记忆目录", "保存笔记、导入的记忆和本地快照。"),
    "state_dir": ("陪伴状态目录", "保存摸头次数、亲密度和初次见面日期。"),
    "antigravity_memory_path": ("外部共享记忆文件", "可选。文件内容会作为 AI 回复的背景，留空可停用。"),
}
STYLE = """
QWidget { color:#443A5C; font:13px "Microsoft YaHei UI"; }
QWidget#center { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFFEFF,stop:1 #F3EFFF); }
QFrame#rail { background:#F1ECFC; border-right:1px solid #E5DFF5; }
QFrame#panel { background:rgba(255,255,255,225); border:1px solid #E7E1F3; border-radius:14px; }
QLabel#title { font-size:19px; font-weight:700; color:#382B56; }
QLabel#section { font-weight:600; color:#483962; }
QLabel#hint, QLabel#memory { font-size:12px; color:#726888; }
QLabel#memory { color:#6848A8; }
QPushButton { background:#FFFFFF; border:1px solid #DED6EF; border-radius:9px;
              padding:5px 9px; min-height:18px; color:#584779; }
QPushButton#nav { text-align:left; font-size:14px; padding:10px 9px; border:none; background:transparent; }
QPushButton:hover { background:#F1EDFF; border-color:#B7A2EC; }
QPushButton:checked { background:#EEE7FF; border-color:#AC95E8; color:#6546B9; }
QPushButton#nav:checked { background:white; color:#6A46BF; font-weight:600; }
QPushButton#primary { background:#7452C4; color:white; border:none; padding:7px 16px; }
QPushButton#primary:hover { background:#603EB6; }
QPushButton#reset { color:#A33D61; background:#FFF5F8; border-color:#F2CEDC; }
QPushButton:disabled { color:#A29AB1; }
QLineEdit, QPlainTextEdit { border:1px solid #DDD7EC; background:#FCFBFF; border-radius:8px;
                          padding:6px; selection-background-color:#9876D7; }
QLineEdit:focus, QPlainTextEdit:focus { border-color:#9270DC; background:white; }
QScrollArea, QWidget#page, QScrollArea > QWidget > QWidget { border:none; background:transparent; }
QScrollBar:vertical { width:6px; background:transparent; }
QScrollBar::handle:vertical { background:#D6CBEF; border-radius:3px; min-height:20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QProgressBar { background:#ECE6F9; border:none; border-radius:4px; }
QProgressBar::chunk { background:#9073D9; border-radius:4px; }
"""


def label(text: str, style: str = "hint") -> QLabel:
    widget = QLabel(text, objectName=style)
    widget.setTextFormat(Qt.PlainText)
    widget.setWordWrap(True)
    return widget


def row(*widgets: QWidget) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(6)
    for widget in widgets:
        layout.addWidget(widget, int(isinstance(widget, (QLabel, QLineEdit))))
    return layout


def card(parent: QVBoxLayout) -> QVBoxLayout:
    frame = QFrame(objectName="panel")
    parent.addWidget(frame)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(13, 11, 13, 11)
    layout.setSpacing(6)
    return layout


class _ApiTestWorker(QThread):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.provider_id = "openai"
        self.base_url = ""
        self.api_key = ""
        self.model = ""
        self.ok = False
        self.message = ""

    def run(self) -> None:
        provider = create_http_provider(self.provider_id, self.base_url, self.api_key, self.model, timeout=15.0)
        self.ok, self.message = provider.test_connection()


class ConfigCenterDialog(QWidget):
    def __init__(self, parent: QWidget, settings: Settings, character: CharacterProfile,
                 popover: SettingsPopover, apply: Callable[[dict], bool], root: Path = ROOT):
        super().__init__(parent, Qt.Window | Qt.WindowStaysOnTopHint)
        self.setObjectName("center")
        self.setWindowTitle("桌宠配置中心")
        self.setStyleSheet(STYLE)
        self.resize(700, 548)
        self.settings, self.character, self.root = settings, character, root
        self.popover, self.apply_changes = popover, apply
        self.fields: dict[str, QLineEdit] = {}
        self.tabs: dict[str, QPushButton] = {}
        self._bound_text: list[tuple[QWidget, str]] = []
        self._bound_placeholder: list[tuple[QLineEdit, str]] = []
        self._last_snapshot: QuotaSnapshot | None = None
        self.stack = QStackedWidget()
        self.status = label("修改后自动保存到本机。")
        self.heading = label("", "title")
        self.done_button = QPushButton("完成", objectName="primary")
        self.done_button.clicked.connect(self.close)
        self.reset_timer = QTimer(self, singleShot=True, interval=5000)
        self.reset_timer.timeout.connect(self._disarm)
        self.persona_timer = QTimer(self, singleShot=True, interval=450)
        self.persona_timer.timeout.connect(self._save_persona)
        self.api_test_worker = _ApiTestWorker(self)
        self.api_test_worker.finished.connect(self._api_test_done)

        shell = QHBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        rail = QFrame(objectName="rail")
        rail.setFixedWidth(192)
        nav = QVBoxLayout(rail)
        nav.setContentsMargins(14, 22, 12, 18)
        nav.setSpacing(7)
        self.sidebar_title = label("配置中心", "title")
        nav.addWidget(self.sidebar_title)
        nav.addSpacing(15)
        shell.addWidget(rail)
        main = QVBoxLayout()
        main.setContentsMargins(18, 18, 14, 14)
        main.setSpacing(12)
        main.addWidget(self.heading)
        main.addWidget(self.stack, 1)
        main.addLayout(row(self.status, self.done_button))
        shell.addLayout(main, 1)
        for key, build in zip(TABS, (self._ai, self._paths, self._memory, self._health)):
            button = QPushButton(TABS[key], objectName="nav", checkable=True)
            button.clicked.connect(lambda _, tab=key: self.select_tab(tab))
            nav.addWidget(button)
            self.tabs[key] = button
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            page = QWidget(objectName="page")
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 0, 7, 3)
            layout.setSpacing(9)
            build(layout)
            layout.addStretch()
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
        nav.addStretch()
        nav.addWidget(self._tr_label("center.footer"))
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.PointingHandCursor)
        self.sync()
        self.select_tab("ai")

    def _tr_label(self, key: str, style: str = "hint") -> QLabel:
        widget = label(tr(key, self.settings.language), style)
        self._bound_text.append((widget, key))
        return widget

    def _tr_button(self, key: str, object_name: str = "") -> QPushButton:
        button = QPushButton(tr(key, self.settings.language), objectName=object_name)
        self._bound_text.append((button, key))
        return button

    def select_tab(self, tab: str) -> None:
        self._disarm()
        self._current_tab = tab
        code = normalize_lang(self.settings.language)
        self.status.setText(tr("center.autosave", code))
        self.heading.setText(tr(f"center.tab.{tab}", code).split("  ", 1)[-1])
        self.stack.setCurrentIndex(list(TABS).index(tab))
        for key, button in self.tabs.items():
            button.setChecked(key == tab)
        if tab == "health":
            self.refresh_health()

    def open_tab(self, tab: str = "ai") -> None:
        self.popover.hide()
        if not self.isVisible():
            self.sync()
            area = self.parentWidget().screen().availableGeometry()
            self.move(area.center() - self.rect().center())
        self.select_tab(tab)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.popover.refresh_requested.emit()

    def _field(self, key: str, hint: str) -> QLineEdit:
        edit = QLineEdit(objectName=key)
        edit.setPlaceholderText(hint)
        edit.setAccessibleName(hint)
        edit.editingFinished.connect(lambda: self._commit(key))
        self.fields[key] = edit
        return edit

    def _commit(self, key: str) -> None:
        edit = self.fields[key]
        value = edit.text().strip()
        if key == "display_name" and value == self.character.display_name:
            value = ""
        if key in PATHS and not value:
            value = getattr(Settings, key)
        if value != getattr(self.settings, key):
            self.save_changes({key: value})
        edit.setText(getattr(self.settings, key) or (self.character.display_name if key == "display_name" else ""))

    def save_changes(self, changes: dict) -> bool:
        if not self.apply_changes(changes):
            return False
        if "art_dir" in changes:
            self.status.setText("素材目录已保存，重新启动桌宠后加载新立绘和动作。")
        elif "live2d_dist_dir" in changes and self.settings.renderer_mode != "live2d":
            self.status.setText("渲染包路径已保存。请在快捷设置中选择 Live2D。")
        elif changes.keys() & PATHS.keys():
            self.status.setText("路径已生效。原文件留在旧位置，不会自动搬移。")
        else:
            self.status.setText("已保存在本机。")
        return True

    def _chips(self, layout: QVBoxLayout, key: str, choices: list, columns: int) -> None:
        grid = QGridLayout()
        for i, button in enumerate(self.popover.make_chips(key, choices)):
            grid.addWidget(button, i // columns, i % columns)
        layout.addLayout(grid)

    def _ai(self, layout: QVBoxLayout) -> None:
        offline_bar = card(layout)
        self.global_offline_button = QPushButton(checkable=True)
        self.global_offline_button.clicked.connect(self._toggle_global_offline)
        offline_bar.addLayout(row(self._tr_label("center.global_offline_title", "section"), self.global_offline_button))
        offline_bar.addWidget(self._tr_label("center.global_offline_desc"))

        top = card(layout)
        self.backend_section_label = label("当前角色绑定的 AI 后端（切换后端不换角色）", "section")
        top.addWidget(self.backend_section_label)
        self.aliases = workspace.ALIASES if personal(self.character.id) else {}
        self.backends = BACKENDS
        if personal(self.character.id):
            name = self.settings.display_name.strip() or self.character.display_name
            self.backends = [(key, f"{name} Codex CLI" if key == "codex_cli" else
                              f"{self.aliases.get(key, '')} {title}".strip()) for key, title in BACKENDS]
        self._chips(top, "active_provider", self.backends, 3)
        self.backend_hint = label("")
        top.addWidget(self.backend_hint)
        self.codex_panel = QWidget()
        codex = QVBoxLayout(self.codex_panel)
        codex.setContentsMargins(0, 0, 0, 0)
        program = card(codex)
        program.addWidget(self._tr_label("center.codex_path_title", "section"))
        program.addWidget(self._tr_label("center.codex_path_desc"))
        self.codex_path = self._field("codex_path", "自动查找 codex.exe")
        self._bound_placeholder.append((self.codex_path, "center.codex_path_ph"))
        self.detect_button = self._tr_button("center.detect")
        self.detect_button.clicked.connect(self._detect)
        browse = self._tr_button("center.browse_ellipsis")
        browse.clicked.connect(lambda: self._browse("codex_path"))
        program.addLayout(row(self.codex_path, self.detect_button, browse))
        self.codex_badge = label("")
        program.addWidget(self.codex_badge)
        self.codex_path.textChanged.connect(self._badge)
        model = card(codex)
        model.addWidget(self._tr_label("center.codex_model_title", "section"))
        model.addWidget(self._tr_label("center.codex_model_desc"))
        self._chips(model, "codex_model", [("", "跟随本机默认"), *CODEX_MODELS[1:]], 2)
        model.addWidget(self._tr_label("center.reasoning_title", "section"))
        model.addWidget(self._tr_label("center.reasoning_desc"))
        self._chips(model, "codex_reasoning_effort", REASONING_EFFORTS, 3)
        quota = card(codex)
        self.plan = label("本机订阅额度", "section")
        refresh = self._tr_button("center.quota_refresh")
        refresh.clicked.connect(self.popover.refresh_requested.emit)
        quota.addLayout(row(self.plan, refresh))
        quota.addWidget(self._tr_label("center.quota_desc"))
        self.quota_rows = []
        for _ in range(2):
            text = label("")
            bar = QProgressBar()
            bar.setFixedHeight(8)
            bar.setTextVisible(False)
            quota.addWidget(text)
            quota.addWidget(bar)
            self.quota_rows.append((text, bar))
        self.set_quota(None)
        layout.addWidget(self.codex_panel)

        self.offline_panel = QWidget()
        offline_box = QVBoxLayout(self.offline_panel)
        offline_box.setContentsMargins(0, 0, 0, 0)
        offline_card = card(offline_box)
        self.offline_title_label = label("离线陪伴模式 · 开箱即用", "section")
        self.offline_desc_label = label(
            "无需安装 Codex CLI，也无需填写任何 API Key。你可以正常使用 7 区域触摸互动、"
            "好感度升级解锁台词、本地预设陪聊、/记住 手动记事，以及此前缓存的本地数据。"
        )
        self.offline_tip_label = label("桌宠右上角会显示柔和的「离线中」小徽章，随时点它即可回来接入 AI。")
        offline_card.addWidget(self.offline_title_label)
        offline_card.addWidget(self.offline_desc_label)
        offline_card.addWidget(self.offline_tip_label)
        layout.addWidget(self.offline_panel)

        self.api_panel = QWidget()
        api = QVBoxLayout(self.api_panel)
        api.setContentsMargins(0, 0, 0, 0)
        form = card(api)
        form.addWidget(self._tr_label("center.api_title", "section"))
        form.addWidget(self._tr_label("center.api_desc"))
        fields = QGridLayout()
        fields.setColumnStretch(1, 1)
        for i, (key, title_key, ph_key) in enumerate([
            ("api_base_url", "center.api_base_url", "center.api_base_url_ph"),
            ("api_key", "center.api_key", "center.api_key_ph"),
            ("api_model", "center.api_model", "center.api_model_ph"),
        ]):
            fields.addWidget(self._tr_label(title_key, "section"), i, 0)
            edit = self._field(key, tr(ph_key, self.settings.language))
            self._bound_placeholder.append((edit, ph_key))
            fields.addWidget(edit, i, 1)
        form.addLayout(fields)
        self.fields["api_key"].setEchoMode(QLineEdit.Password)
        form.addWidget(self._tr_label("center.api_security"))
        self.test_api_button = self._tr_button("center.api_test")
        self.test_api_button.clicked.connect(self._test_api)
        self.prefer_button = QPushButton()
        self.prefer_button.clicked.connect(self._prefer)
        form.addLayout(row(self.test_api_button, self.prefer_button))
        self.api_test_status = label("")
        form.addWidget(self.api_test_status)
        layout.addWidget(self.api_panel)

    def _toggle_global_offline(self, checked: bool) -> None:
        if self.save_changes({"offline_mode": bool(checked)}):
            self._sync_global_offline_button()

    def _sync_global_offline_button(self) -> None:
        code = normalize_lang(self.settings.language)
        is_off = bool(self.settings.offline_mode)
        with QSignalBlocker(self.global_offline_button):
            self.global_offline_button.setChecked(is_off)
        self.global_offline_button.setText(
            tr("center.global_offline_on" if is_off else "center.global_offline_off", code)
        )

    def preview_backend(self, key: str) -> None:
        if key not in self.popover.chips.get("active_provider", {}):
            key = self.character.default_provider if self.character.default_provider in self.popover.chips.get("active_provider", {}) else "codex_cli"
        self.backend = key
        codex = key == "codex_cli"
        is_api = not codex
        self.codex_panel.setVisible(codex)
        self.offline_panel.setVisible(bool(self.settings.offline_mode))
        self.api_panel.setVisible(is_api)
        code = normalize_lang(self.settings.language)
        hint_text = tr(f"provider_hint.{key}", code)
        self.backend_hint.setText(hint_text)
        if is_api and key in API_DEFAULTS:
            defaults = API_DEFAULTS[key]
            self.fields["api_base_url"].setPlaceholderText(defaults.base_url)
            self.fields["api_model"].setPlaceholderText(defaults.model)
        for provider, chip in self.popover.chips["active_provider"].items():
            chip.setStyleSheet("border:2px solid #9770D9" if provider == key and is_api else "")
        self.prefer_button.setVisible(is_api and key != self.settings.active_provider)
        if is_api:
            label_name = self.popover.chips["active_provider"][key].text()
            self.prefer_button.setText(tr("center.api_activate", code, name=label_name))

    def _test_api(self) -> None:
        if self.api_test_worker.isRunning() or self.backend not in API_DEFAULTS:
            return
        for key in ("api_base_url", "api_key", "api_model"):
            self._commit(key)
        code = normalize_lang(self.settings.language)
        self.test_api_button.setEnabled(False)
        self.api_test_status.setText(tr("center.api_testing", code))
        self.api_test_status.setStyleSheet("color:#6848A8")
        self.api_test_worker.provider_id = self.backend
        self.api_test_worker.base_url = self.fields["api_base_url"].text().strip()
        self.api_test_worker.api_key = self.fields["api_key"].text().strip()
        self.api_test_worker.model = self.fields["api_model"].text().strip()
        self.api_test_worker.start()

    def _api_test_done(self) -> None:
        self.test_api_button.setEnabled(True)
        mark = "✅" if self.api_test_worker.ok else "❌"
        self.api_test_status.setText(f"{mark} {self.api_test_worker.message}")
        self.api_test_status.setStyleSheet("color:#23775E" if self.api_test_worker.ok else "color:#AA3650")

    def _prefer(self) -> None:
        if self.save_changes({"active_provider": self.backend}):
            self.preview_backend(self.settings.active_provider)
            self.status.setText(tr("center.saved", self.settings.language))

    def _badge(self) -> None:
        if getattr(self, "backend", self.settings.active_provider) != "codex_cli":
            return
        code = normalize_lang(self.settings.language)
        path = codex_status(Settings(codex_path=self.codex_path.text()), self.root)
        self.codex_badge.setText(
            tr("center.badge_found", code, name=path.name) if path else tr("center.badge_missing", code)
        )
        self.codex_badge.setToolTip(str(path or ""))
        self.codex_badge.setStyleSheet("color:#23775E" if path else "color:#A46113")

    def _detect(self) -> None:
        if codex_status(Settings(), self.root):
            self.codex_path.clear()
            self._commit("codex_path")
            self.status.setText("已切换为自动查找，换电脑后会重新检测。")
        else:
            self.status.setText("未自动找到 codex.exe。请安装并登录 Codex，或点浏览指定文件。")
        self._badge()

    def set_quota(self, snapshot: QuotaSnapshot | None) -> None:
        self._last_snapshot = snapshot
        code = normalize_lang(self.settings.language)
        self.plan.setText(
            f"{snapshot.plan_type.title()} · {tr('center.quota_title', code)}" if snapshot
            else tr("center.quota_title", code)
        )
        windows = (snapshot.primary, snapshot.secondary) if snapshot else (None, None)
        for i, (text, bar) in enumerate(self.quota_rows):
            window = windows[i]
            pct = round(window.remaining_pct) if window else 0
            bar.setValue(pct)
            period = window_label(window.window_minutes) if window else ("5h", "7d" if code == "en" else "7天")[i]
            text.setText(
                tr("center.quota_left", code, period=period, pct=pct, reset=format_reset(window.resets_at))
                if window else tr("center.quota_none", code, period=period)
            )

    def _paths(self, layout: QVBoxLayout) -> None:
        lang_card = card(layout)
        self.lang_section_label = label("🌐 界面语言 / Language / 言語", "section")
        self.lang_hint_label = label("实时切换界面与离线互动语言（不影响你与 AI 的自由对话语言）。")
        lang_card.addWidget(self.lang_section_label)
        lang_card.addWidget(self.lang_hint_label)
        self._chips(lang_card, "language", LANGUAGES, 3)

        char_card = card(layout)
        self.new_character_button = self._tr_button("center.new_character")
        self.new_character_button.clicked.connect(self._create_character)
        char_card.addLayout(row(self._tr_label("center.section_characters", "section"), self.new_character_button))
        char_card.addWidget(self._tr_label("center.characters_hint"))
        self.character_grid = QGridLayout()
        self.character_grid.setSpacing(6)
        char_card.addLayout(self.character_grid)
        self.character_chips: dict[str, QPushButton] = {}
        self.change_art_button = self._tr_button("center.change_art")
        self.change_art_button.clicked.connect(self._choose_character_art)
        self.reset_art_button = self._tr_button("center.reset_art")
        self.reset_art_button.clicked.connect(self._reset_character_art)
        char_card.addLayout(row(self.change_art_button, self.reset_art_button))
        self._rebuild_character_chips()

        profile = card(layout)
        name = self._field("display_name", "显示在桌宠和聊天窗口的名字")
        self._bound_placeholder.append((name, "center.display_name_ph"))
        name.setMaxLength(24)
        profile.addLayout(row(self._tr_label("center.display_name_title", "section"), name))
        restore = self._tr_button("center.persona_restore")
        restore.clicked.connect(self._restore_persona)
        profile.addLayout(row(self._tr_label("center.persona_title", "section"), restore))
        profile.addWidget(self._tr_label("center.persona_desc"))
        self.persona = QPlainTextEdit(objectName="custom_persona_prompt")
        self.persona.setFixedHeight(100)
        self.persona.textChanged.connect(lambda: self.persona_timer.start())
        profile.addWidget(self.persona)
        layout.addWidget(self._tr_label("center.paths_intro"))
        self.path_buttons = {}
        for key, (title, hint) in PATHS.items():
            group = card(layout)
            default = self._tr_button("center.btn_default")
            default.clicked.connect(lambda _, k=key: self._default_path(k))
            group.addLayout(row(self._tr_label(f"path.{key}.title", "section"), default))
            group.addWidget(self._tr_label(f"path.{key}.hint"))
            edit = self._field(key, getattr(Settings, key) or "可选择 .md 或 .txt 文件")
            browse = self._tr_button("center.btn_browse")
            browse.clicked.connect(lambda _, k=key: self._browse(k))
            launch = self._tr_button("center.btn_open")
            launch.clicked.connect(lambda _, k=key: self._open_path(k))
            group.addLayout(row(edit, browse, launch))
            self.path_buttons[key] = (browse, launch, default)

    def _rebuild_character_chips(self) -> None:
        while self.character_grid.count():
            old = self.character_grid.takeAt(0).widget()
            if old is not None:
                old.hide()
                old.deleteLater()
        self.character_chips.clear()
        profiles = available_characters(self.settings.custom_characters)
        for i, prof in enumerate(profiles):
            saved = self.settings.character_profiles.get(prof.id) or {}
            title = (saved.get("display_name") or "").strip() or prof.display_name
            btn = QPushButton(title, objectName="option", checkable=True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setChecked(prof.id == self.settings.active_character)
            btn.clicked.connect(lambda _, cid=prof.id: self._select_character(cid))
            self.character_grid.addWidget(btn, i // 3, i % 3)
            self.character_chips[prof.id] = btn

    def _select_character(self, character_id: str) -> None:
        parent = self.parentWidget()
        switcher = getattr(parent, "switch_character", None)
        if callable(switcher):
            switcher(character_id)

    def _create_character(self) -> None:
        code = normalize_lang(self.settings.language)
        name, ok = QInputDialog.getText(
            self,
            tr("center.new_character", code),
            tr("center.new_character_prompt", code),
        )
        if not ok or not name.strip():
            return
        parent = self.parentWidget()
        creator = getattr(parent, "create_custom_character", None)
        if callable(creator):
            creator(name.strip(), "offline")

    def _choose_character_art(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            tr("center.change_art", self.settings.language),
            str(self.root),
            "Images (*.png *.webp *.jpg *.jpeg)",
        )
        if not selected:
            return
        path = Path(selected)
        if path.is_relative_to(self.root):
            path = path.relative_to(self.root)
        parent = self.parentWidget()
        setter = getattr(parent, "set_character_art", None)
        if callable(setter):
            setter(path.as_posix())

    def _reset_character_art(self) -> None:
        parent = self.parentWidget()
        setter = getattr(parent, "set_character_art", None)
        if callable(setter):
            setter("")

    def _save_persona(self) -> None:
        self.persona_timer.stop()
        value = self.persona.toPlainText().strip()
        if value == self.character.persona_prompt:
            value = ""
        if value != self.settings.custom_persona_prompt:
            if not self.save_changes({"custom_persona_prompt": value}):
                self._show_persona()

    def _show_persona(self) -> None:
        self.persona_timer.stop()
        with QSignalBlocker(self.persona):
            self.persona.setPlainText(self.settings.custom_persona_prompt or self.character.persona_prompt)

    def _restore_persona(self) -> None:
        if self.save_changes({"custom_persona_prompt": ""}):
            self._show_persona()

    def _default_path(self, key: str) -> None:
        self.fields[key].setText(getattr(Settings, key))
        self._commit(key)

    def _browse(self, key: str) -> None:
        initial = str(self.root)
        if key in ("codex_path", "antigravity_memory_path"):
            pattern = "Codex 程序 (*.exe)" if key == "codex_path" else "记忆文件 (*.md *.txt)"
            selected, _ = QFileDialog.getOpenFileName(self, "选择文件", initial, pattern)
        else:
            selected = QFileDialog.getExistingDirectory(self, f"选择{PATHS[key][0]}", initial)
        if selected:
            path = Path(selected)
            if path.is_relative_to(self.root):
                path = path.relative_to(self.root)
            self.fields[key].setText(path.as_posix())
            self._commit(key)

    def _open_path(self, key: str) -> None:
        self._commit(key)
        try:
            if key == "antigravity_memory_path":
                if not self.settings.antigravity_memory_path:
                    self.status.setText("请先浏览选择外部记忆文件。")
                    return
                target = self.settings.resolve_path(self.settings.antigravity_memory_path, "", self.root).parent
            else:
                target = self.settings.directory(key, self.root)
                if key in ("memory_dir", "history_dir", "state_dir"):
                    target.mkdir(parents=True, exist_ok=True)
            if target.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
                return
        except (OSError, ValueError, RuntimeError):
            pass
        self.status.setText("无法打开，请检查路径和文件夹权限。")

    def _memory(self, layout: QVBoxLayout) -> None:
        panel = self.popover
        layout.addWidget(panel.memory_status)
        for button, hint_key in [
            (panel.sync_button, "memory.sync_hint"),
            (panel.import_button, "memory.import_hint"),
            (panel.export_button, "memory.export_hint"),
            (panel.web_memory_button, "memory.web_hint"),
            (panel.folder_button, "memory.folder_hint"),
        ]:
            group = card(layout)
            group.addWidget(button)
            group.addWidget(self._tr_label(hint_key))

    def _health(self, layout: QVBoxLayout) -> None:
        self.check_button = self._tr_button("center.recheck")
        self.check_button.clicked.connect(self.refresh_health)
        self.health_summary = label("", "section")
        layout.addLayout(row(self.health_summary, self.check_button))
        self.results = card(layout)
        self.health_rows = {}
        migration = card(layout)
        migration.addWidget(self._tr_label("center.migration_title", "section"))
        self._launcher_name = "DesktopPet.exe" if getattr(sys, "frozen", False) else "start_pet.bat"
        self.migration_desc_label = label("")
        migration.addWidget(self.migration_desc_label)
        migration.addWidget(self._tr_label("center.migration_privacy"))
        self.reset_button = QPushButton(objectName="reset")
        self.reset_button.clicked.connect(self._reset)
        layout.addWidget(self.reset_button)
        layout.addWidget(self._tr_label("center.reset_hint"))

    def refresh_health(self) -> None:
        while self.results.count():
            old = self.results.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.health_rows.clear()
        checks = check_environment(self.settings, self.character, self.root)
        issues = sum(c.level != "ok" for c in checks)
        code = normalize_lang(self.settings.language)
        self.health_summary.setText(
            tr("pet.health_issues", code, count=issues) if issues else tr("pet.health_ok", code)
        )
        colors = {"ok": ("✅", "#207356"), "warning": ("⚠️", "#986012"), "error": ("❌", "#AA3650")}
        for check in checks:
            mark, color = colors[check.level]
            item = QWidget()
            line = QHBoxLayout(item)
            line.setContentsMargins(0, 2, 0, 2)
            text = label(f"{mark} {check.label}　{check.message}")
            text.setStyleSheet(f"color:{color}")
            line.addWidget(text, 1)
            if check.level != "ok":
                fix = QPushButton(tr("pet.health_fix", code))
                fix.clicked.connect(lambda _, c=check: self._go_to_check(c.key, c.tab))
                line.addWidget(fix)
            self.results.addWidget(item)
            self.health_rows[check.key] = text

    def _go_to_check(self, key: str, tab: str) -> None:
        self.select_tab(tab)
        field = {"art": "art_dir", "live2d": "live2d_dist_dir",
                 "external": "antigravity_memory_path", "ai": "codex_path"}.get(key, key)
        if key == "ai":
            self.preview_backend(self.settings.active_provider)
            if self.backend != "codex_cli":
                field = "api_base_url"
        edit = self.fields[field]
        edit.setFocus()
        self.stack.currentWidget().ensureWidgetVisible(edit, 10, 60)

    def _disarm(self) -> None:
        self.reset_timer.stop()
        self.reset_button.setText(tr("pet.reset_button", self.settings.language))

    def _reset(self) -> None:
        if not self.reset_timer.isActive():
            self.reset_timer.start()
            self.reset_button.setText(tr("pet.reset_confirm", self.settings.language))
            self.status.setText("再次点击会重置设置并清空密钥，等待 5 秒可取消。")
            return
        self._disarm()
        defaults = (Settings.factory_defaults() if personal(self.character.id)
                    else Settings.release_defaults(self.character))
        if self.apply_changes({k: v for k, v in vars(defaults).items() if not k.startswith("_")}):
            self.sync()
            self.refresh_health()
            self.status.setText("已恢复默认配置，聊天和记忆仍保留。立绘重启后更新。")

    def retranslate(self, lang: str) -> None:
        code = normalize_lang(lang)
        self.setWindowTitle(tr("center.window_title", code))
        self.sidebar_title.setText(tr("center.sidebar_title", code).strip())
        self.done_button.setText(tr("center.done", code))
        for widget, key in self._bound_text:
            widget.setText(tr(key, code))
        for edit, key in self._bound_placeholder:
            edit.setPlaceholderText(tr(key, code))
        for key, button in self.tabs.items():
            button.setText(tr(f"center.tab.{key}", code))
        current_tab = getattr(self, "_current_tab", "ai")
        self.heading.setText(tr(f"center.tab.{current_tab}", code).split("  ", 1)[-1])
        self.backend_section_label.setText(tr("center.section_backend", code))
        self.offline_title_label.setText(tr("center.offline_title", code))
        self.offline_desc_label.setText(tr("center.offline_desc", code))
        self.offline_tip_label.setText(tr("center.offline_tip", code))
        self.lang_section_label.setText(tr("center.section_language", code))
        self.lang_hint_label.setText(tr("center.language_hint", code))
        self.migration_desc_label.setText(tr("center.migration_desc", code, launcher=self._launcher_name))
        for key, chip in self.popover.chips.get("active_provider", {}).items():
            if personal(self.character.id) and code == "zh" and key != "offline":
                name = self.settings.display_name.strip() or self.character.display_name
                title = dict(BACKENDS)[key]
                chip.setText(f"{name} Codex CLI" if key == "codex_cli"
                             else f"{self.aliases.get(key, '')} {title}".strip())
            else:
                chip.setText(tr(f"backend.{key}", code))
        for key, chip in self.popover.chips.get("codex_model", {}).items():
            chip.setText(tr(f"model.{key or 'default'}", code))
        for key, chip in self.popover.chips.get("codex_reasoning_effort", {}).items():
            chip.setText(tr(f"effort.{key or 'default'}", code))
        self._badge()
        self.set_quota(self._last_snapshot)
        self._sync_global_offline_button()
        self.preview_backend(getattr(self, "backend", self.settings.active_provider))
        if not self.reset_timer.isActive():
            self.reset_button.setText(tr("pet.reset_button", code))
        if current_tab == "health":
            self.refresh_health()

    def sync(self) -> None:
        self.backend = self.settings.active_provider
        for key, field in self.fields.items():
            value = getattr(self.settings, key)
            field.setText(value or (self.character.display_name if key == "display_name" else ""))
        self._show_persona()
        self._rebuild_character_chips()
        self.retranslate(self.settings.language)
        self.popover.sync(self.settings)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._disarm()
        for key, field in self.fields.items():
            if field.isModified():
                self._commit(key)
        if self.persona_timer.isActive():
            self._save_persona()
        if not self.settings.setup_completed:
            self.save_changes({"setup_completed": True})
        super().closeEvent(event)
        parent = self.parentWidget()
        if parent is not None and parent.isVisible():
            parent.raise_()
            badge = getattr(parent, "offline_badge", None)
            if badge is not None and badge.isVisible():
                badge.raise_()
