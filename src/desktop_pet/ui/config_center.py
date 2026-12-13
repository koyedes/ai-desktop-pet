"""Windowed visual configuration for the portable desktop pet."""
from collections.abc import Callable
from pathlib import Path
import sys

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from ..ai.quota import QuotaSnapshot, format_reset, window_label
from ..characters.presets import personal, workspace
from ..characters.models import CharacterProfile
from ..health import check_environment, codex_status
from ..settings import CODEX_MODELS, REASONING_EFFORTS, ROOT, Settings
from .settings_popover import BACKENDS, SettingsPopover

TABS = {"ai": "🧠  AI 与模型", "paths": "🎭  角色与路径",
        "memory": "📚  记忆与同步", "health": "🩺  环境体检与重置"}
PROVIDER_HINTS = {
    "codex_cli": "使用本机已登录的 Codex 回复和提炼记忆，消耗本机订阅额度。",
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
        self.stack = QStackedWidget()
        self.status = label("修改后自动保存到本机。")
        self.heading = label("", "title")
        self.done_button = QPushButton("完成", objectName="primary")
        self.done_button.clicked.connect(self.close)
        self.reset_timer = QTimer(self, singleShot=True, interval=5000)
        self.reset_timer.timeout.connect(self._disarm)
        self.persona_timer = QTimer(self, singleShot=True, interval=450)
        self.persona_timer.timeout.connect(self._save_persona)

        shell = QHBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        rail = QFrame(objectName="rail")
        rail.setFixedWidth(174)
        nav = QVBoxLayout(rail)
        nav.setContentsMargins(12, 22, 12, 18)
        nav.setSpacing(7)
        nav.addWidget(label("  配置中心", "title"))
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
        nav.addWidget(label("  桌面陪伴  ·  V5"))
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.PointingHandCursor)
        self.sync()
        self.select_tab("ai")

    def select_tab(self, tab: str) -> None:
        self._disarm()
        self.status.setText("修改后自动保存到本机。")
        self.heading.setText(TABS[tab].split("  ", 1)[1])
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
        top = card(layout)
        top.addWidget(label("选择回复助手", "section"))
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
        program.addWidget(label("Codex 程序路径", "section"))
        program.addWidget(label("留空会在每台电脑上自动查找，也可以指定 codex.exe。"))
        self.codex_path = self._field("codex_path", "自动查找 codex.exe")
        self.detect_button = QPushButton("🔍 自动检测")
        self.detect_button.clicked.connect(self._detect)
        browse = QPushButton("📂 浏览…")
        browse.clicked.connect(lambda: self._browse("codex_path"))
        program.addLayout(row(self.codex_path, self.detect_button, browse))
        self.codex_badge = label("")
        program.addWidget(self.codex_badge)
        self.codex_path.textChanged.connect(self._badge)
        model = card(codex)
        model.addWidget(label("Codex 模型", "section"))
        model.addWidget(label("轻快适合闲聊，高配适合复杂任务。跟随默认会使用本机设置。"))
        self._chips(model, "codex_model", [("", "跟随本机默认"), *CODEX_MODELS[1:]], 2)
        model.addWidget(label("思考深度", "section"))
        model.addWidget(label("快速更快给出回复，标准会多花一点时间思考。"))
        self._chips(model, "codex_reasoning_effort", REASONING_EFFORTS, 3)
        quota = card(codex)
        self.plan = label("本机订阅额度", "section")
        refresh = QPushButton("↻ 刷新额度")
        refresh.clicked.connect(self.popover.refresh_requested.emit)
        quota.addLayout(row(self.plan, refresh))
        quota.addWidget(label("从本机最近的 Codex 会话读取剩余额度，登录并使用后才有数据。"))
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

        self.api_panel = QWidget()
        api = QVBoxLayout(self.api_panel)
        api.setContentsMargins(0, 0, 0, 0)
        form = card(api)
        form.addWidget(label("API 配置 · 预留", "section"))
        form.addWidget(label("四个预留助手共用一组设置。保存时不会连接服务商。"))
        fields = QGridLayout()
        fields.setColumnStretch(1, 1)
        for i, (key, title, hint) in enumerate([
            ("api_base_url", "API 地址（Base URL）", "服务商提供的接口地址"),
            ("api_key", "API Key（密钥）", "服务商提供的个人密钥"),
            ("api_model", "模型名称", "填写服务商列出的模型编号"),
        ]):
            fields.addWidget(QLabel(title, objectName="section"), i, 0)
            edit = self._field(key, hint)
            fields.addWidget(edit, i, 1)
        form.addLayout(fields)
        self.fields["api_key"].setEchoMode(QLineEdit.Password)
        form.addWidget(label("密钥仅在本机配置文件中明文保存。请勿分享该文件，迁移前先清空密钥。"))
        self.prefer_button = QPushButton()
        self.prefer_button.clicked.connect(self._prefer)
        form.addWidget(self.prefer_button)
        layout.addWidget(self.api_panel)

    def preview_backend(self, key: str) -> None:
        self.backend = key
        codex = key == "codex_cli"
        self.codex_panel.setVisible(codex)
        self.api_panel.setVisible(not codex)
        current = self.popover.chips["active_provider"][self.settings.active_provider].text()
        self.backend_hint.setText(PROVIDER_HINTS[key] if codex else
                                  f"{self.aliases.get(key, '')}{PROVIDER_HINTS[key]} 此功能预留中。当前首选为{current}。")
        for provider, chip in self.popover.chips["active_provider"].items():
            chip.setStyleSheet("border:2px solid #9770D9" if provider == key and not codex else "")
        self.prefer_button.setVisible(key != self.settings.active_provider)
        self.prefer_button.setText(f"首选{dict(self.backends)[key]}（暂时仅本地回复）")
        if not codex and self.isVisible():
            self.status.setText(f"正在配置{dict(self.backends)[key]}，接口暂未启用。")

    def _prefer(self) -> None:
        if self.save_changes({"active_provider": self.backend}):
            self.preview_backend(self.settings.active_provider)
            self.status.setText("已设为首选。接口预留期间只使用本地回复。")

    def _badge(self) -> None:
        path = codex_status(Settings(codex_path=self.codex_path.text()), self.root)
        self.codex_badge.setText(f"✅ 已检测到 {path.name}" if path else "⚠️ 未检测到，可点浏览指定")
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
        self.plan.setText(f"{snapshot.plan_type.title()} 订阅额度" if snapshot else "本机订阅额度")
        windows = (snapshot.primary, snapshot.secondary) if snapshot else (None, None)
        for i, (text, bar) in enumerate(self.quota_rows):
            window = windows[i]
            pct = round(window.remaining_pct) if window else 0
            bar.setValue(pct)
            period = window_label(window.window_minutes) if window else ("5h", "7天")[i]
            text.setText(f"{period} 剩余 {pct}%   ·   {format_reset(window.resets_at)}" if window
                         else f"{period} 暂无数据")

    def _paths(self, layout: QVBoxLayout) -> None:
        profile = card(layout)
        name = self._field("display_name", "显示在桌宠和聊天窗口的名字")
        name.setMaxLength(24)
        profile.addLayout(row(label("角色显示名称", "section"), name))
        restore = QPushButton("↺ 恢复默认人格")
        restore.clicked.connect(self._restore_persona)
        profile.addLayout(row(label("人格设定（Prompt）", "section"), restore))
        profile.addWidget(label("告诉助手怎么称呼你、用什么语气说话。清空后使用角色默认设定。"))
        self.persona = QPlainTextEdit(objectName="custom_persona_prompt")
        self.persona.setFixedHeight(100)
        self.persona.textChanged.connect(lambda: self.persona_timer.start())
        profile.addWidget(self.persona)
        layout.addWidget(label("路径从桌宠文件夹开始计算。选择内置文件夹后，整包搬家仍能找到它。"))
        self.path_buttons = {}
        for key, (title, hint) in PATHS.items():
            group = card(layout)
            default = QPushButton("↺ 默认")
            default.clicked.connect(lambda _, k=key: self._default_path(k))
            group.addLayout(row(label(title, "section"), default))
            group.addWidget(label(hint))
            edit = self._field(key, getattr(Settings, key) or "可选择 .md 或 .txt 文件")
            browse = QPushButton("📂 浏览")
            browse.clicked.connect(lambda _, k=key: self._browse(k))
            launch = QPushButton("📁 打开")
            launch.clicked.connect(lambda _, k=key: self._open_path(k))
            group.addLayout(row(edit, browse, launch))
            self.path_buttons[key] = (browse, launch, default)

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
        for button, hint in [
            (panel.sync_button, "读取本机 Codex 记忆并更新快照，不会修改原文件。"),
            (panel.import_button, "先备份旧记忆，再导入剪贴板中的文字，剪贴板为空时可选文件。"),
            (panel.export_button, "将记忆和笔记复制到剪贴板，请先检查隐私再自行粘贴到网页。"),
            (panel.web_memory_button, "在默认浏览器里查看或管理 ChatGPT 保存的记忆。"),
            (panel.folder_button, "在文件管理器中查看笔记、快照和备份。"),
        ]:
            group = card(layout)
            group.addWidget(button)
            group.addWidget(label(hint))

    def _health(self, layout: QVBoxLayout) -> None:
        self.check_button = QPushButton("🔍 重新体检")
        self.check_button.clicked.connect(self.refresh_health)
        self.health_summary = label("", "section")
        layout.addLayout(row(self.health_summary, self.check_button))
        self.results = card(layout)
        self.health_rows = {}
        migration = card(layout)
        migration.addWidget(label("如何迁移到其他电脑", "section"))
        launcher = "DesktopPet.exe，登录 Codex" if getattr(sys, "frozen", False) else "start_pet.bat，按提示安装依赖并登录 Codex"
        migration.addWidget(label(f"退出桌宠，清空密钥，复制整个文件夹。在新电脑上双击 {launcher}。"
                                  "外部路径和开机自启需重新指定。"))
        migration.addWidget(label("分享给别人前，请移除私人聊天、记忆、陪伴数据和个人配置。"))
        self.reset_button = QPushButton(objectName="reset")
        self.reset_button.clicked.connect(self._reset)
        layout.addWidget(self.reset_button)
        layout.addWidget(label("恢复默认会清空密钥和自定义配置，保留聊天、记忆和陪伴数据。"))

    def refresh_health(self) -> None:
        while self.results.count():
            old = self.results.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.health_rows.clear()
        checks = check_environment(self.settings, self.character, self.root)
        issues = sum(c.level != "ok" for c in checks)
        self.health_summary.setText(f"有 {issues} 项需要查看" if issues else "环境检查通过")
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
                fix = QPushButton("去设置")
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
        self.reset_button.setText("↺ 一键恢复出厂默认配置")

    def _reset(self) -> None:
        if not self.reset_timer.isActive():
            self.reset_timer.start()
            self.reset_button.setText("再点一次确认恢复默认配置")
            self.status.setText("再次点击会重置设置并清空密钥，等待 5 秒可取消。")
            return
        self._disarm()
        defaults = (Settings.factory_defaults() if personal(self.character.id)
                    else Settings.release_defaults(self.character))
        if self.apply_changes({k: v for k, v in vars(defaults).items() if not k.startswith("_")}):
            self.sync()
            self.refresh_health()
            self.status.setText("已恢复默认配置，聊天和记忆仍保留。立绘重启后更新。")

    def sync(self) -> None:
        for key, field in self.fields.items():
            value = getattr(self.settings, key)
            field.setText(value or (self.character.display_name if key == "display_name" else ""))
        self._show_persona()
        self._badge()
        self.preview_backend(self.settings.active_provider)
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
