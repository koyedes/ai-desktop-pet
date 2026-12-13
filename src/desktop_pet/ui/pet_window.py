from collections import deque
import logging
import math
import random
from typing import Literal
import time
from dataclasses import replace
from pathlib import Path

from PIL import Image
from PySide6.QtCore import (
    QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, QThread, Qt,
    QTimer, QVariantAnimation, Signal, Slot,
)
from PySide6.QtGui import (
    QColor, QCloseEvent, QCursor, QGuiApplication, QHideEvent, QShowEvent, QIcon, QImage, QMouseEvent,
    QPainter, QPainterPath, QPaintEvent, QMoveEvent, QPixmap, QTransform,
)
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon, QWidget

from ..ai.base import AIProvider, CharacterProfile, InteractionEvent
from ..ai.codex_cli_provider import CodexCLIProvider
from ..ai.http_providers import BaseHTTPProvider
from ..ai.prefetch import PrefetchPool
from ..ai.quota import QuotaSnapshot, read_codex_quota
from ..ai.registry import RESERVED, create_provider
from ..emotion import Emotion, parse_emotion
from ..characters.presets import available_characters, personal, resolve_character, workspace
from ..health import artwork_path
from ..i18n import POKES_BY_LANG, REMINDERS_BY_LANG, normalize_lang, tr
from ..image_utils import ensure_cutout
from ..offline import (
    OfflineProvider, PatReplyCache, is_offline_mode, offline_chat_reply,
    offline_reason, pick_pat_reply, pick_zone_reply,
)
from ..zones import TouchZone, reactions_for, detect_zone
from ..renderers.actions import ActionLibrary, ActionPlayer
from ..renderers.base import AvatarRenderer, RendererKind
from ..renderers.portrait import PortraitRenderer
from ..renderers.registry import model_notice, web_stage
from ..renderers.web_stage import Live2DRenderer, WebStageAdapter
from ..history import ChatHistory, ChatRecord
from ..memory.base import MemorySource
from ..memory.registry import build_memory_source
from ..memory.sync_bridge import append_note, save_distilled_memory
from ..settings import ROOT, Settings
from ..startup import set_auto_start
from ..state import CompanionState
from .chat_panel import ChatPanel
from .config_center import ConfigCenterDialog
from .hover_dock import HoverDock
from .offline_badge import OfflineBadge
from .settings_popover import SettingsPopover
from .speech_bubble import SpeechBubble

BOUNCE = 12
TOP, SIDE, FOOT = 58, 32, 18
POKES = ("嘿，今天过得怎么样？", "找{name}有事吗？", "我在，咱们聊聊吧！")
REMINDERS = ("坐了一会儿啦，起来喝口水吧～", "{name}提醒你，伸个懒腰，看看远处吧。")


class QuotaThread(QThread):
    snapshot: QuotaSnapshot | None = None

    def run(self) -> None:
        self.snapshot = read_codex_quota()


class ReplyThread(QThread):
    def __init__(self, provider: AIProvider, character: CharacterProfile,
                 event: InteractionEvent, memory_source: MemorySource) -> None:
        super().__init__()
        self.provider = provider
        self.character = character
        self.interaction = event
        self.memory_source = memory_source
        self.reply = ""
        self.failed = False

    def run(self) -> None:
        if self.interaction.type != "distill_memory":
            try:
                context = self.memory_source.load_context()
                self.interaction = replace(self.interaction, memory_context=context)
            except Exception:
                logging.warning("Memory unavailable, continuing without context")
        try:
            self.reply = self.provider.generate_reply(self.interaction, self.character)
        except Exception:
            logging.exception("Reply provider failed")
            self.failed = True
            self.reply = f"{self.character.display_name}刚刚走神啦，再试一次好吗？"


class PetWindow(QWidget):
    prefetched = Signal()

    def __init__(self, settings: Settings, character: CharacterProfile,
                 provider: AIProvider, cutout: Path | None, *, history: ChatHistory | None = None,
                 root: Path = ROOT) -> None:
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        if (app := QApplication.instance()) is not None:
            app.setQuitOnLastWindowClosed(False)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(character.display_name)
        self.root = root
        self.settings = settings
        self.base_character = character
        self.local_profile = personal(character.id)
        self.state_dir = settings.directory("state_dir", root)
        self.memory_dir = settings.directory("memory_dir", root)
        try:
            self.state = CompanionState.load(character.id, directory=self.state_dir)
        except (OSError, ValueError, TypeError):
            logging.warning("Cannot read local companion state, leaving the file untouched")
            self.state = CompanionState()
            self.state_dir = None
        self.pool: PrefetchPool | None = None
        self.pat_cache = PatReplyCache(character.id, self.state_dir)
        self._last_pat_reply = ""
        self._last_zone_reply = ""
        self.offline = False
        self.pats: deque[float] = deque(maxlen=3)
        self._show_live_pat = False
        self._closing = False
        self.character = self._profile()
        self.provider = provider
        self.worker: ReplyThread | None = None
        self.press: QPoint | None = None
        self.origin = QPoint()
        self.dragging = False
        self.bubble = SpeechBubble(self)
        self.offline_badge = OfflineBadge(self)
        self.lift = 0
        self.float_y = 0.0
        self.breath = QTimer(self, interval=33)
        self.breath.timeout.connect(self._breathe)
        self.care = QTimer(self)
        self.care.timeout.connect(self._remind)
        self._configure_timers()
        self.snap = QPropertyAnimation(self, b"pos", self)
        self.snap.setDuration(145)
        self.snap.setEasingCurve(QEasingCurve.OutCubic)
        self._reveal_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._reveal_anim.setDuration(180)
        self._reveal_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._reveal_guard = QTimer(self, singleShot=True, interval=1500)
        self._reveal_guard.timeout.connect(self._reveal_window)
        self.wiggle = QVariantAnimation(self)
        self.wiggle.setDuration(320)
        self.wiggle.setKeyValues([(0.0, 0.0), (0.2, -5.0), (0.45, 5.0), (0.72, -2.5), (1.0, 0.0)])
        self.wiggle.valueChanged.connect(lambda _: self.update())
        self.sparkles = QVariantAnimation(self)
        self.sparkles.setDuration(920)
        self.sparkles.setStartValue(0.0)
        self.sparkles.setEndValue(1.0)
        self.sparkles.valueChanged.connect(lambda _: self.update())
        self.bounce = QVariantAnimation(self)
        self.bounce.setDuration(440)
        self.bounce.setKeyValues([(0.0, 0), (0.30, BOUNCE), (0.58, 0), (0.78, 4), (1.0, 0)])
        self.bounce.valueChanged.connect(self._lift)

        # Keep the cached PNG full-size. Measure head hits from the visible horns.
        self.character_dir = settings.directory("art_dir", root) / character.id
        try:
            if cutout is None:
                raise FileNotFoundError
            with Image.open(cutout) as image:
                bounds = image.getchannel("A").getbbox()
                if not bounds:
                    raise ValueError("Empty cutout")
                portrait = image.crop(bounds)
                self.art = QImage(portrait.tobytes(), portrait.width, portrait.height,
                                  QImage.Format_RGBA8888).copy()
        except (OSError, ValueError):
            # Keep the dock and repair tools reachable even without the artwork.
            self.art = self.style().standardIcon(QStyle.SP_MessageBoxWarning).pixmap(144, 144).toImage()
        self.portrait = PortraitRenderer(cutout or self.character_dir / character.art_path.name)
        self.renderer: AvatarRenderer = self.portrait
        self.chat_speech = QTimer(self, singleShot=True)
        self.chat_speech.timeout.connect(self._sync_speaking)
        self.bubble.speaking.connect(self._sync_speaking)
        self.emotion = Emotion.IDLE
        self.actions = ActionLibrary(self.character_dir)
        self.player = ActionPlayer(self.actions, self)
        self.player.changed.connect(self.update)
        self.emotion_reset = QTimer(self, interval=2600, singleShot=True)
        self.emotion_reset.timeout.connect(lambda: self.set_emotion(Emotion.IDLE))
        self._hover_start: float | None = None
        self._hover_origin = QPoint()
        self._nuzzled = False
        self._last_nuzzle_at = -100.0
        self._drag_sample = (0, 0.0)
        self._last_tick = time.monotonic()
        self._gaze_ready_at = 0.0
        self.physics = QTimer(self, interval=33)
        self.physics.timeout.connect(self._tick)
        self.scaled = QImage()
        self.set_scale(settings.scale_height)
        area = self.screen().availableGeometry()
        self.setContentsMargins(SIDE, TOP, SIDE, FOOT)
        self.move(area.right() - self.width() + SIDE - 48, area.bottom() - self.height() + FOOT - 28)
        self.history = history if history is not None else ChatHistory(character.id, settings.directory("history_dir", root))
        self.memory_source = build_memory_source(character, settings, root)
        self.chat = ChatPanel(self, self.history)
        self.chat.set_quota(None, settings.active_provider == "codex_cli")
        self.chat.submitted.connect(self._chat)
        self.chat.distill_requested.connect(self._distill)
        self.chat.configure_ai_requested.connect(lambda: self.config_center.open_tab("ai"))
        self.chat.opened.connect(self.refresh_quota)
        self.quota_worker = QuotaThread(self)
        self.quota_worker.finished.connect(self._quota_ready)
        self._reading = False
        self._pending = False
        self.popover = SettingsPopover(self, settings, self.memory_source, self.memory_dir)
        self.config_center = ConfigCenterDialog(self, settings, character, self.popover, self._apply_config, root)
        self.offline_badge.clicked.connect(lambda: self.config_center.open_tab("ai"))
        self.popover.center_requested.connect(self.open_config_center)
        self.popover.memory_changed.connect(self._forget_cached_pats)
        self._update_bond()
        self.prefetched.connect(self.refresh_quota, Qt.QueuedConnection)
        self._sync_offline_state()
        self._reset_pool()
        self.popover.refresh_requested.connect(self.refresh_quota)
        self.popover.requested.connect(self._change_setting)
        self.dock = HoverDock(self, self.popover)
        self.dock.set_locked(settings.locked)
        self.dock.buttons["chat"].clicked.connect(lambda: self.chat.toggle(self.dock))
        self.dock.buttons["pat"].clicked.connect(self.pat)
        self.dock.buttons["lock"].clicked.connect(
            lambda locked: self._change_setting("locked", locked))
        self.dock.buttons["quit"].clicked.connect(self.close)
        self.menu = QMenu(self)
        self.action_show_settings = self.menu.addAction("显示/打开设置", self._open_settings)
        self.action_config_center = self.menu.addAction("配置中心", self.open_config_center)
        self.character_menu = self.menu.addMenu("切换角色")
        self.action_quit = self.menu.addAction("退出", self.close)
        self.tray = QSystemTrayIcon(QIcon(QPixmap.fromImage(self.art)), self)
        self.tray.setToolTip(character.display_name)
        self.tray.setContextMenu(self.menu)
        self.tray.show()
        self._rebuild_character_menu()
        self._update_profile()
        self._apply_language()
        self._use_renderer(self._stage(settings.renderer_mode))

    def _stage(self, mode: str) -> WebStageAdapter | None:
        if mode == "live2d" and self.settings.profile_art_override(self.character.id):
            # When a custom static PNG portrait is explicitly chosen for this character, display it in 2.5D.
            return None
        return web_stage(mode, self.character_dir, character_id=self.character.live2d_id,
                         dist=self.settings.directory("live2d_dist_dir", self.root))

    def _reload_artwork(self) -> None:
        self.character_dir = self.settings.directory("art_dir", self.root) / self.character.id
        source = artwork_path(self.settings, self.base_character, self.root)
        cache_dir = self.settings.resolve_path("", "assets/processed", self.root)
        from hashlib import sha256
        suffix = "_" + sha256(str(source).encode()).hexdigest()[:12]
        cache = cache_dir / f"{source.stem}{suffix}_cutout.png"
        cutout: Path | None = None
        try:
            cutout = ensure_cutout(source, cache)
        except (OSError, ValueError, SyntaxError):
            cutout = cache if cache.is_file() else None
        try:
            if cutout is None:
                raise FileNotFoundError
            with Image.open(cutout) as image:
                bounds = image.getchannel("A").getbbox()
                if not bounds:
                    raise ValueError("Empty cutout")
                portrait = image.crop(bounds)
                self.art = QImage(portrait.tobytes(), portrait.width, portrait.height,
                                  QImage.Format_RGBA8888).copy()
        except (OSError, ValueError):
            self.art = self.style().standardIcon(QStyle.SP_MessageBoxWarning).pixmap(144, 144).toImage()
        self.scaled = QImage()
        self.portrait = PortraitRenderer(cutout or self.character_dir / self.base_character.art_path.name)
        self.actions = ActionLibrary(self.character_dir)
        self.player.stop()
        self.player = ActionPlayer(self.actions, self)
        self.player.changed.connect(self.update)
        self.tray.setIcon(QIcon(QPixmap.fromImage(self.art)))
        self.set_scale(self.settings.scale_height)

    def _rebuild_character_menu(self) -> None:
        self.character_menu.clear()
        for profile in available_characters(self.settings.custom_characters):
            saved = self.settings.character_profiles.get(profile.id) or {}
            label = (saved.get("display_name") or "").strip() or profile.display_name
            action = self.character_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(profile.id == self.base_character.id)
            action.triggered.connect(lambda _, cid=profile.id: self.switch_character(cid))

    def switch_character(self, character_id: str) -> bool:
        if character_id == self.base_character.id:
            return True
        if self.worker or self.popover.memory_worker.isRunning():
            self.config_center.status.setText("正在回复或同步记忆，请完成后再切换角色。")
            return False
        new_base = resolve_character(character_id, self.settings.custom_characters)
        if new_base is None:
            return False
        self.settings.switch_character(character_id, new_base)
        try:
            self.settings.save()
        except (OSError, ValueError):
            return False

        self.base_character = new_base
        self.local_profile = personal(new_base.id)
        self.character = self._profile()
        self.pats.clear()
        self._last_pat_reply = ""
        self._last_zone_reply = ""
        try:
            self.state = CompanionState.load(new_base.id, directory=self.state_dir)
        except (OSError, ValueError, TypeError):
            self.state = CompanionState()
        self.pat_cache = PatReplyCache(new_base.id, self.state_dir)
        self.history = ChatHistory(new_base.id, self.settings.directory("history_dir", self.root))
        self.chat.set_history(self.history)
        self.memory_source = build_memory_source(self.character, self.settings, self.root)
        self.popover.character_id = new_base.id
        self.popover.memory_source = self.memory_source
        self.popover.memory_status.setText(self.memory_source.label)
        self.config_center.character = new_base

        self.provider.close()
        self.provider = create_provider(self.settings, self.character, self.root)
        prev_live2d_id = self.renderer.character_id if isinstance(self.renderer, Live2DRenderer) else None
        self._reload_artwork()
        next_stage = self._stage(self.settings.renderer_mode)
        if not (isinstance(self.renderer, Live2DRenderer) and isinstance(next_stage, Live2DRenderer)
                and prev_live2d_id == next_stage.character_id):
            self._use_renderer(next_stage)
        self._update_profile()
        self._update_bond()
        self._sync_offline_state()
        if not self._closing:
            self._reset_pool()
        self.refresh_quota()
        self._rebuild_character_menu()
        self.config_center.sync()
        self.popover.sync(self.settings)
        return True

    def create_custom_character(self, name: str, default_provider: str = "offline",
                                art_file: str = "") -> str | None:
        cleaned = name.strip()
        if not cleaned:
            return None
        existing = set(self.settings.custom_characters) | {p.id for p in available_characters()}
        idx = 1
        while f"custom_{idx}" in existing:
            idx += 1
        cid = f"custom_{idx}"
        self.settings.custom_characters[cid] = {
            "display_name": cleaned,
            "default_provider": default_provider or "offline",
            "art_path": art_file.strip(),
            "live2d_id": "",
        }
        if art_file.strip():
            self.settings.set_profile_art_override(cid, art_file.strip())
        self.settings.save()
        self.switch_character(cid)
        return cid

    def set_character_art(self, art_file: str) -> bool:
        self.settings.set_profile_art_override(self.base_character.id, art_file)
        try:
            self.settings.save()
        except (OSError, ValueError):
            return False
        self._reload_artwork()
        self._use_renderer(self._stage(self.settings.renderer_mode))
        self.config_center.sync()
        return True

    def _profile(self) -> CharacterProfile:
        base = self.base_character
        name = self.settings.display_name.strip() or base.display_name
        prompt = self.settings.custom_persona_prompt.strip() or base.persona_prompt.replace(base.display_name, name)
        return replace(base, display_name=name, persona_prompt=prompt)

    def _update_profile(self) -> None:
        self.character = self._profile()
        lang = normalize_lang(self.settings.language)
        self.setWindowTitle(self.character.display_name)
        self.chat.set_display_name(self.character.display_name)
        self.dock.buttons["chat"].setAccessibleName(
            tr("chat.window_title", lang, name=self.character.display_name)
        )
        self.tray.setToolTip(self.character.display_name)

    @Slot()
    def open_config_center(self) -> None:
        self.config_center.open_tab()

    def _sync_speaking(self, bubble_active: bool | None = None) -> None:
        if isinstance(self.renderer, Live2DRenderer):
            if bubble_active is None:
                bubble_active = self.bubble.isVisible() and self.bubble.timer.isActive()
            self.renderer.set_speaking(bubble_active or self.chat_speech.isActive())

    def _reveal_window(self) -> None:
        self._reveal_guard.stop()
        if self.windowOpacity() >= 0.99:
            return
        self._reveal_anim.stop()
        self._reveal_anim.setStartValue(self.windowOpacity())
        self._reveal_anim.setEndValue(1.0)
        self._reveal_anim.start()

    def _use_renderer(self, stage: WebStageAdapter | None) -> None:
        if isinstance(self.renderer, Live2DRenderer):
            self.renderer.close()
        self.renderer = stage or self.portrait
        if isinstance(stage, Live2DRenderer):
            if not stage.supported():
                self._fallback()
                return
            try:
                self.setWindowOpacity(0.0)
                self._reveal_guard.start()
                stage.attach(self, self._fallback, self._reveal_window)
            except (OSError, RuntimeError, ImportError):
                logging.exception("Unable to start the Live2D view")
                self._fallback()
                return
            if stage.view is None:
                # Mocked/headless Live2D renderer in tests has no WebEngineView.
                self._reveal_guard.stop()
                self.setWindowOpacity(1.0)
        elif stage and not stage.available_model_path():
            self._fallback()
            return
        if stage:
            if isinstance(stage, Live2DRenderer):
                self.player.stop()
            stage.set_emotion(self.emotion)
            stage.set_gaze(*self.portrait.gaze)
            self._sync_speaking()
        else:
            self.player.select(self.emotion)
        self.update()

    def _fallback(self) -> None:
        logging.warning("Renderer unavailable. Using portrait_25d")
        self._reveal_guard.stop()
        self.setWindowOpacity(1.0)
        self.settings.renderer_mode = RendererKind.PORTRAIT_25D.value
        self._use_renderer(None)
        self.popover.sync(self.settings)

    def _detect_offline(self) -> bool:
        if self.settings.offline_mode or isinstance(self.provider, OfflineProvider):
            return True
        if isinstance(self.provider, (CodexCLIProvider, BaseHTTPProvider)):
            return is_offline_mode(self.settings, self.root)
        return False

    def _apply_language(self) -> None:
        lang = normalize_lang(self.settings.language)
        self.dock.set_language(lang)
        self.dock.buttons["chat"].setAccessibleName(
            tr("chat.window_title", lang, name=self.character.display_name)
        )
        self.chat.retranslate(lang)
        self.popover.retranslate(lang)
        self.config_center.retranslate(lang)
        self.character_menu.setTitle(tr("tray.switch_character", lang))
        self.action_show_settings.setText(tr("tray.show_settings", lang))
        self.action_config_center.setText(tr("tray.config_center", lang))
        self.action_quit.setText(tr("tray.quit", lang))
        self.popover.bond.setText(
            tr("popover.bond", lang, level=self.state.affinity_label(lang), pats=self.state.pat_count)
        )
        self._sync_offline_state()

    def _sync_offline_state(self) -> None:
        lang = normalize_lang(self.settings.language)
        self.offline = self._detect_offline()
        reason = offline_reason(self.settings, self.root, lang=lang) if self.offline else ""
        self.offline_badge.set_reason(reason, lang=lang)
        self.chat.set_offline(self.offline, reason)
        if self.offline and self.isVisible():
            self.offline_badge.place(self._anchor())
            self.offline_badge.show()
            self.offline_badge.raise_()
        else:
            self.offline_badge.hide()

    def _reset_pool(self) -> None:
        if self.pool is not None:
            self.pool.close()
            self.pool = None
        if self.settings.prefetch_pat_replies and not self.offline:
            background = self.provider.background_provider()
            self.pool = PrefetchPool(background, self.character, self.memory_source.load_context,
                                     owns_provider=background is not self.provider,
                                     on_reply=self.prefetched.emit,
                                     on_store=self.pat_cache.push)

    def _forget_cached_pats(self) -> None:
        if self.pool is not None:
            self.pool.invalidate()
        self.pat_cache.clear()

    def _update_bond(self, kind: Literal["chat", "pat", "poke"] | None = None) -> None:
        if kind:
            self.state.record(kind)
        lang = normalize_lang(self.settings.language)
        self.popover.bond.setText(
            tr("popover.bond", lang, level=self.state.affinity_label(lang), pats=self.state.pat_count)
        )
        if self.state_dir is None:
            return
        try:
            self.state.save(self.character.id, directory=self.state_dir)
        except OSError:
            logging.warning("Could not save companion state")

    def _configure_timers(self) -> None:
        if self.settings.idle_breathing:
            self.breath.start()
        else:
            self.breath.stop()
            self.float_y = 0.0
            self.update()
        self.care.stop()
        if self.settings.care_reminder_minutes:
            self.care.start(self.settings.care_reminder_minutes * 60000)

    def _breathe(self) -> None:
        self.float_y = 2 * math.sin(math.tau * time.monotonic() / 3.6)
        self.update()

    def _remind(self) -> None:
        if not self.bubble.isVisible() and not self.worker and not self.dragging:
            lang = normalize_lang(self.settings.language)
            lines = workspace.REMINDERS if (self.local_profile and lang == "zh") else REMINDERS_BY_LANG[lang]
            self.bubble.say(random.choice(lines).format(name=self.character.display_name), self._anchor())

    @Slot()
    def _open_settings(self) -> None:
        self.show()
        self.dock.open_settings()

    def _apply_config(self, changes: dict) -> bool:
        """Save a complete change before replacing any running services."""
        changed = {k for k, v in changes.items() if getattr(self.settings, k) != v}
        if not changed:
            return True
        ai = changed & {
            "offline_mode", "active_provider", "codex_model", "codex_reasoning_effort", "codex_path",
            "api_base_url", "api_key", "api_model",
        }
        memory = changed & {"memory_dir", "antigravity_memory_path"}
        profile = changed & {"display_name", "custom_persona_prompt"}
        if (self.worker and (ai or memory or "history_dir" in changed)) or (
                memory and self.popover.memory_worker.isRunning()):
            self.config_center.status.setText("正在回复或同步记忆，请完成后再更改这项设置。")
            return False
        candidate = replace(self.settings, **changes)
        old = {key: getattr(self.settings, key) for key in changed}
        try:
            for key in changed:
                if key.endswith("_dir"):
                    path = candidate.directory(key, self.root)
                    if path.exists() and not path.is_dir():
                        raise ValueError("Expected directory")
            if "codex_path" in changed:
                candidate.codex_executable(self.root)
            if candidate.antigravity_memory_path and "antigravity_memory_path" in changed:
                file = candidate.resolve_path(candidate.antigravity_memory_path, "", self.root)
                if file.suffix.lower() not in {".txt", ".md"} or file.is_dir():
                    raise ValueError("Expected Markdown or text file")
            if "state_dir" in changed:
                directory = candidate.directory("state_dir", self.root)
                state = CompanionState.load(self.character.id, directory=directory)
            if "auto_start" in changed:
                set_auto_start(candidate.auto_start, self.root)
            try:
                for key in changed:
                    setattr(self.settings, key, changes[key])
                self.settings.save()
            except (OSError, ValueError):
                for key, value in old.items():
                    setattr(self.settings, key, value)
                if "auto_start" in changed:
                    set_auto_start(self.settings.auto_start, self.root)
                raise
        except (OSError, ValueError, TypeError, RuntimeError):
            self.config_center.status.setText("未保存。请检查文件类型、路径和写入权限。")
            return False

        if profile:
            self._update_profile()
        if "history_dir" in changed:
            self.history = ChatHistory(self.character.id, self.settings.directory("history_dir", self.root))
            self.chat.set_history(self.history)
        if "state_dir" in changed:
            self.state_dir, self.state = directory, state
            self.pat_cache = PatReplyCache(self.character.id, self.state_dir)
            self._update_bond()
        if memory:
            self.memory_dir = self.settings.directory("memory_dir", self.root)
            self.memory_source = build_memory_source(self.character, self.settings, self.root)
            self.popover.memory_dir = self.memory_dir
            self.popover.memory_source = self.memory_source
            self.popover.memory_status.setText(self.memory_source.label)
        if ai:
            self.provider.close()
            self.provider = create_provider(self.settings, self.character, self.root)
            self._sync_offline_state()
            self.config_center.preview_backend(self.settings.active_provider)
            self.refresh_quota()
        if not self._closing and (ai or profile or memory or "prefetch_pat_replies" in changed):
            self._reset_pool()
        if "gaze_tracking" in changed:
            self._hover_start = None
            self._nuzzled = False
            if not self.settings.gaze_tracking:
                self.portrait.set_gaze(0, 0)
        if "scale_height" in changed:
            self.set_scale(self.settings.scale_height)
        if changed & {"idle_breathing", "care_reminder_minutes"}:
            self._configure_timers()
        if "renderer_mode" in changed or ("live2d_dist_dir" in changed and
                                           self.settings.renderer_mode == "live2d"):
            self._use_renderer(self._stage(self.settings.renderer_mode))
        if "language" in changed:
            self._apply_language()
        self.dock.set_locked(self.settings.locked)
        self.popover.sync(self.settings)
        return True

    def _change_setting(self, key: str, value: str | int | bool) -> None:
        if key == "renderer_mode":
            stage = self._stage(str(value))
            if stage and (not isinstance(stage, Live2DRenderer) or not stage.supported()):
                self.bubble.say(model_notice(stage, self.character.id), self._anchor())
                if isinstance(stage, Live2DRenderer) or not stage.available_model_path():
                    value = RendererKind.PORTRAIT_25D.value
        if key == "active_provider" and value in RESERVED:
            self.config_center.preview_backend(str(value))
            if self.config_center.save_changes({key: value}):
                self.config_center.preview_backend(str(value))
        elif key in {"codex_model", "codex_reasoning_effort", "active_provider"}:
            if self.config_center.save_changes({key: value}) and key == "active_provider":
                self.config_center.preview_backend(str(value))
        elif not self._apply_config({key: value}):
            self.bubble.say("设置没有保存成功，请检查文件和权限。", self._anchor())
        self.dock.set_locked(self.settings.locked)
        self.popover.sync(self.settings)

    @property
    def gaze_tilt(self) -> float:
        return self.portrait.tilt

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._last_tick = time.monotonic()
        self._gaze_ready_at = (
            self._last_tick + 0.45 if isinstance(self.renderer, Live2DRenderer) else 0.0
        )
        self.portrait.set_gaze(0, 0)
        self.physics.start()
        if self.settings.idle_breathing:
            self.breath.start()
        self._sync_offline_state()

    def hideEvent(self, event: QHideEvent) -> None:
        self.physics.stop()
        self.breath.stop()
        self.offline_badge.hide()
        super().hideEvent(event)

    def _tick(self) -> None:
        now = time.monotonic()
        if self.settings.gaze_tracking and now >= self._gaze_ready_at:
            self._track_cursor(QCursor.pos(), now)
        if self.portrait.advance(now - self._last_tick):
            if self.renderer is not self.portrait:
                self.renderer.set_gaze(*self.portrait.gaze)
            self.update()
        self._last_tick = now

    def _track_cursor(self, pos: QPoint, now: float) -> None:
        art = self._anchor()
        x = pos.x() - art.center().x()
        y = pos.y() - art.top()
        if self.press is not None:
            self.portrait.set_gaze(0, 0)
            self._hover_start = None
            return
        self.portrait.set_gaze(x / 320, (y - art.height() * .3) / 280)
        near = abs(x) < art.width() * .34 and 0 <= y < art.height() * self.character.head_region_ratio
        if not near:
            self._hover_start = None
            self._nuzzled = False
        elif self._hover_start is None or (pos - self._hover_origin).manhattanLength() > 14:
            self._hover_start = now
            self._hover_origin = QPoint(pos)
        elif (not self._nuzzled and now - self._hover_start >= 1.5
              and now - self._last_nuzzle_at >= 15.0 and self.emotion == Emotion.IDLE):
            self._nuzzled = True
            self._last_nuzzle_at = now
            self.set_emotion(Emotion.CLINGY)

    def _motion(self, motion: str) -> None:
        self.portrait.trigger_motion(motion)
        if self.renderer is not self.portrait:
            self.renderer.trigger_motion(motion)
        if motion in ("pat", "hug"):
            self.sparkles.stop()
            self.sparkles.start()
        elif motion == "poke":
            self.wiggle.stop()
            self.wiggle.start()

    def set_emotion(self, emotion: Emotion) -> None:
        self.emotion = emotion
        self.portrait.set_emotion(emotion)
        if self.renderer is not self.portrait:
            self.renderer.set_emotion(emotion)
        if not isinstance(self.renderer, Live2DRenderer):
            self.player.select(emotion)
        self.emotion_reset.stop()
        if emotion != Emotion.IDLE:
            if isinstance(self.renderer, Live2DRenderer):
                duration = 1600
            else:
                duration = max(2600, self.player.total_duration_ms())
            self.emotion_reset.start(duration)
        if emotion == Emotion.SHY:
            art = self._anchor()
            area = (QGuiApplication.screenAt(art.center()) or self.screen()).availableGeometry()
            direction = -1 if self.portrait.gaze[0] >= 0 else 1
            if art.left() - area.left() < 18:
                direction = 1
            elif area.right() - art.right() < 18:
                direction = -1
            self.portrait.direction = direction
            self._motion("dodge")
        elif emotion == Emotion.CLINGY:
            self.portrait.direction = 1 if self.portrait.target[0] >= 0 else -1
            self._motion("nuzzle")
        elif emotion == Emotion.HUG:
            self._motion("hug")
        elif emotion == Emotion.HAPPY:
            self._motion("pat")
        self.update()

    def _react(self, raw: str) -> str:
        emotion, line = parse_emotion(raw)
        self.set_emotion(emotion)
        return line or "嗯～"

    def _lift(self, amount: int) -> None:
        self.lift = amount
        self.update()

    def _anchor(self) -> QRect:
        return self.contentsRect().translated(self.pos())

    def set_scale(self, height: int) -> None:
        area = self.screen().availableGeometry()
        bottom = self.geometry().bottom()
        center = self.geometry().center().x()
        self.settings.scale_height = height
        self.snap.stop()
        self.setFixedSize(round(height * self.art.width() / self.art.height()) + 2 * SIDE,
                          height + TOP + FOOT)
        if isinstance(self.renderer, Live2DRenderer):
            self.renderer.set_geometry(self.contentsRect())
        self.move(max(area.left(), min(center - self.width() // 2, area.right() - self.width())),
                  max(area.top(), min(bottom, area.bottom()) - self.height() + 1))
        if self.offline and self.isVisible():
            self.offline_badge.place(self._anchor())
        self.update()

    def _pose(self) -> tuple[QRectF, QTransform]:
        rect = QRectF(self.contentsRect())
        if isinstance(self.renderer, Live2DRenderer):
            return rect, QTransform()
        transform = self.portrait.transform(rect, self.wiggle.currentValue(), self.lift - self.float_y)
        return rect, transform

    def paintEvent(self, event: QPaintEvent) -> None:
        if isinstance(self.renderer, Live2DRenderer):
            if self.sparkles.state() == QVariantAnimation.Running:
                with QPainter(self) as painter:
                    self._particles(painter, self.sparkles.currentValue())
            return
        # Resample once per size/DPI change, including moves between monitors.
        ratio = self.devicePixelRatioF()
        pixels = round(self.settings.scale_height * ratio)
        if self.scaled.height() != pixels:
            self.scaled = self.art.scaledToHeight(pixels, Qt.SmoothTransformation)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            rect, transform = self._pose()
            painter.save()
            painter.setTransform(transform)
            self.portrait.paint(painter, rect, self.scaled, self.player.frame)
            painter.restore()
            if self.sparkles.state() == QVariantAnimation.Running:
                self._particles(painter, self.sparkles.currentValue())

    def _particles(self, painter: QPainter, t: float) -> None:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        heart = QPainterPath()
        heart.moveTo(0, 5)
        heart.cubicTo(-11, -2, -3, -8, 0, -3)
        heart.cubicTo(3, -8, 11, -2, 0, 5)
        star = QPainterPath()
        star.moveTo(0, -6)
        for x, y in ((4, 0), (0, 6), (-4, 0), (0, -6)):
            star.quadTo(0, 0, x, y)
        # Stagger the heights, sizes and launch times around the two horns.
        for i, (offset, delay, rise, size) in enumerate((
            (-1, .09, 31, .82), (-.69, 0, 44, 1.1), (-.27, .04, 37, .95),
            (.21, .12, 25, .85), (.61, 0, 43, 1.0), (.98, .05, 32, .9),
        )):
            p = max(0.0, (t - delay) / (1 - delay))
            painter.save()
            painter.setOpacity(min(1.0, p * 9) * (1 - p * p))
            x = self.width() * (0.5 + offset * (0.22 + 0.12 * p))
            y = TOP - 6 - rise * (1 - (1 - p) ** 2)
            painter.translate(x, y)
            painter.scale(size, size)
            painter.rotate(offset * (p - 0.5) * 48)
            is_star = i % 2 and self.emotion != Emotion.HUG
            painter.setBrush(QColor("#C3A1FF" if i % 2 else "#FF91BD"))
            painter.drawPath(star if is_star else heart)
            painter.restore()

    def moveEvent(self, event: QMoveEvent) -> None:
        if self.bubble.isVisible():
            self.bubble.place(self.geometry() if self.sparkles.state() == QVariantAnimation.Running else self._anchor())
        if self.offline_badge.isVisible():
            self.offline_badge.place(self._anchor())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.snap.stop()
            self.press = event.globalPosition().toPoint()
            self._drag_sample = self.press.x(), time.monotonic()
            self.origin = self.pos()
            self.dragging = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.press is not None and event.buttons() & Qt.LeftButton:
            delta = event.globalPosition().toPoint() - self.press
            if delta.manhattanLength() >= QApplication.startDragDistance():
                self.dragging = True
            if self.dragging and not self.settings.locked:
                now = time.monotonic()
                x = event.globalPosition().x()
                last_x, last_time = self._drag_sample
                self.portrait.drag_velocity((x - last_x) / max(.008, now - last_time))
                self._drag_sample = x, now
                self.move(self.origin + delta)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton or self.press is None:
            return
        distance = (event.globalPosition().toPoint() - self.press).manhattanLength()
        self.press = None
        dragged = self.dragging or distance >= QApplication.startDragDistance()
        self.portrait.release()
        self.dragging = False
        if dragged:
            if not self.settings.locked:
                self._snap_to_edge()
            return
        rect, transform = self._pose()
        local = transform.inverted()[0].map(event.position())
        nx = (local.x() - rect.left()) / max(1.0, rect.width())
        ny = (local.y() - rect.top()) / max(1.0, rect.height())
        zone = detect_zone(nx, ny)
        if zone == TouchZone.HEAD:
            self.pat()
        elif zone is not None:
            self.touch_zone(zone)

    def _snap_to_edge(self) -> None:
        art = self._anchor()
        area = (QGuiApplication.screenAt(art.center()) or self.screen()).availableGeometry()
        dx = min((area.left() - art.left(), area.right() - art.right()), key=abs)
        dy = min((area.top() - art.top(), area.bottom() - art.bottom()), key=abs)
        offset = QPoint(dx if abs(dx) <= 20 else 0, dy if abs(dy) <= 20 else 0)
        if not offset.isNull():
            self.snap.stop()
            self.snap.setStartValue(self.pos())
            self.snap.setEndValue(self.pos() + offset)
            self.snap.start()

    def touch_zone(self, zone: TouchZone) -> None:
        lang = normalize_lang(self.settings.language)
        reaction = reactions_for(self.character.id, lang=lang).get(zone)
        if reaction is None:
            self.poke()
            return
        self._show_live_pat = False
        self.set_emotion(reaction.emotion)
        self._motion(reaction.motion)
        reply = pick_zone_reply(
            zone, self.character.display_name, self.state, reaction.replies,
            last_reply=self._last_zone_reply, lang=lang,
        )
        self._last_zone_reply = reply
        self.bubble.say(reply, self._anchor())
        self._update_bond("poke")

    def poke(self) -> None:
        self._show_live_pat = False
        lang = normalize_lang(self.settings.language)
        lines = workspace.POKES if (self.local_profile and lang == "zh") else POKES_BY_LANG[lang]
        line = self._react(random.choice(lines).format(name=self.character.display_name))
        self._motion("poke")
        self.bubble.say(line, self._anchor())
        self._update_bond("poke")

    @Slot()
    def pat(self) -> None:
        self._motion("pat")
        self._show_live_pat = False
        lang = normalize_lang(self.settings.language)
        now = time.monotonic()
        self.pats.append(now)
        if len(self.pats) == 3 and now - self.pats[0] <= 12:
            reply = (
                workspace.TRIPLE_PAT if (self.local_profile and lang == "zh")
                else tr("pet.triple_pat", lang, name=self.character.display_name)
            )
        elif self.offline:
            cached = self.pat_cache.pop() if lang == "zh" else None
            reply = cached or pick_pat_reply(
                self.character.display_name, self.state, last_reply=self._last_pat_reply, lang=lang
            )
            self._last_pat_reply = reply
        else:
            reply = self.pool.pop() if self.pool is not None else None
        if reply:
            self.bubble.say(self._react(reply), self.geometry())
        elif self.worker:
            self.bubble.say(self._react(tr("pet.pat_busy", lang, name=self.character.display_name)), self.geometry())
        else:
            self.set_emotion(Emotion.HAPPY)
            self._show_live_pat = True
            self.bubble.say(tr("pet.thinking", lang), self.geometry(), thinking=True)
            self._start(InteractionEvent("head_pat"))
        self._update_bond("pat")

    @Slot()
    def refresh_quota(self) -> None:
        if self._closing:
            return
        if self.offline or self.settings.active_provider != "codex_cli":
            self.chat.set_quota(None, False)
            self.popover.set_quota(None)
            self.config_center.set_quota(None)
        elif self._reading:
            self._pending = True
        else:
            self._reading = True
            self.quota_worker.start()

    @Slot()
    def _quota_ready(self) -> None:
        self._reading = False
        if self.settings.active_provider == "codex_cli":
            self.chat.set_quota(self.quota_worker.snapshot, True)
            self.popover.set_quota(self.quota_worker.snapshot)
            self.config_center.set_quota(self.quota_worker.snapshot)
        if self._pending:
            self._pending = False
            self.refresh_quota()

    @Slot(str)
    def _chat(self, text: str) -> None:
        if self.worker:
            return
        command, *args = text.split(maxsplit=1)
        if command in ("/remember", "/记住"):
            self._remember(text, args[0] if args else "")
            return
        record = ChatRecord(time.time(), "user", text, model=self.settings.codex_model)
        try:
            context = tuple(self.history.recent_context())
            self.history.append(record)
        except OSError:
            self.chat.storage_error()
            return
        self.chat.add_record(record)
        self.chat.input.clear()
        self._update_bond("chat")
        if self.offline:
            lang = normalize_lang(self.settings.language)
            raw_reply = offline_chat_reply(text, self.character.display_name, self.state, lang=lang)
            reply_record = ChatRecord(time.time(), "assistant", self._react(raw_reply),
                                      model="offline", source="offline")
            try:
                self.history.append(reply_record)
            except OSError:
                self.chat.storage_error()
            self.chat.add_record(reply_record)
            self.chat_speech.start(min(6000, max(1200, len(reply_record.text) * 120)))
            self._sync_speaking()
            return
        self._start(InteractionEvent("chat", text, context))

    def _remember(self, command: str, note: str) -> None:
        lang = normalize_lang(self.settings.language)
        if not note:
            self.chat.status.setText(tr("chat.remember_empty", lang))
            self.chat.status.show()
            return
        try:
            append_note(self.character.id, note, self.memory_dir)
        except (OSError, ValueError):
            self.chat.storage_error()
            return
        self._forget_cached_pats()
        self.chat.input.clear()
        self.chat.status.hide()
        self._update_bond("chat")
        for role, text in (("user", command), ("assistant", tr("chat.remember_saved", lang, name=self.character.display_name))):
            record = ChatRecord(time.time(), role, text, source="remember")
            self.chat.add_record(record)
            try:
                self.history.append(record)
            except OSError:
                self.chat.storage_error()

    @Slot()
    def _distill(self) -> None:
        if self.worker:
            return
        lang = normalize_lang(self.settings.language)
        if self.offline:
            self.chat.show_status(tr("chat.distill_offline", lang))
            return
        try:
            turns = tuple(self.history.recent_context())
        except OSError:
            self.chat.storage_error()
            return
        if not any(role == "user" for role, _ in turns):
            self.chat.show_status("本轮还没有可提炼的对话，先聊聊吧～")
            return
        self._start(InteractionEvent("distill_memory", history=turns))
        self.chat.show_status(f"{self.character.display_name}正在提炼本轮精华…")

    def _finish_distill(self, worker: ReplyThread) -> None:
        if worker.failed:
            self.chat.show_status("提炼失败，稍后再试试吧～")
            return
        try:
            count = save_distilled_memory(self.character.id, worker.reply, self.memory_dir)
        except (OSError, ValueError):
            self.chat.show_status("无法保存精华，请检查记忆目录。")
            return
        if count:
            self._forget_cached_pats()
            self.chat.show_status("已提炼本轮精华写入长期记忆～")
        else:
            self.chat.show_status("本轮没有需要新增的长期记忆～")

    def _start(self, event: InteractionEvent) -> None:
        self.chat.set_busy(True, typing=event.type == "chat")
        self.worker = ReplyThread(self.provider, self.character, event, self.memory_source)
        self.worker.finished.connect(self._reply_ready)
        self.worker.start()

    @Slot()
    def _reply_ready(self) -> None:
        if self.worker:
            self.chat.set_busy(False)
            if self.worker.interaction.type == "distill_memory":
                self._finish_distill(self.worker)
            elif self.worker.interaction.type == "chat":
                record = ChatRecord(time.time(), "assistant", self._react(self.worker.reply),
                                    model=self.settings.codex_model)
                try:
                    self.history.append(record)
                except OSError:
                    self.chat.storage_error()
                self.chat.add_record(record)
                self.chat_speech.start(min(8000, max(1400, len(record.text) * 135)))
                self._sync_speaking()
            elif self._show_live_pat:
                line = self._react(self.worker.reply)
                active = self.sparkles.state() == QVariantAnimation.Running
                self.bubble.say(line, self.geometry() if active else self._anchor())
            self.refresh_quota()
            self.worker.deleteLater()
            self.worker = None

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        self._reveal_guard.stop()
        self._reveal_anim.stop()
        if self.config_center.isVisible():
            self.config_center.close()
        self.chat_speech.stop()
        if isinstance(self.renderer, Live2DRenderer):
            self.renderer.close()
            self.renderer = self.portrait
        self.physics.stop()
        self.emotion_reset.stop()
        self.player.stop()
        self.care.stop()
        self.breath.stop()
        if self.pool is not None:
            self.pool.close()
        self.chat.hide()
        self._pending = False
        self.quota_worker.wait()
        self.popover.memory_worker.wait()
        self.popover.hide()
        self.dock.hide()
        self.tray.hide()
        self.bubble.hide()
        self.offline_badge.hide()
        self.provider.close()
        if self.worker:
            self.worker.wait()
            self.worker = None
        event.accept()
        QApplication.quit()
