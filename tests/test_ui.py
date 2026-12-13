"""Exercise Qt controls without touching the user's configuration or Codex."""
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QLineEdit, QMessageBox

from PIL import Image
from desktop_pet.emotion import Emotion
from desktop_pet.ai.quota import QuotaSnapshot, QuotaWindow
from desktop_pet.history import ChatHistory, ChatRecord
from desktop_pet.renderers.web_stage import Live2DRenderer
from desktop_pet.ai.base import AIProvider
from desktop_pet.characters.presets import CHATGPT, COMPANION, YOUYOU
from desktop_pet.zones import TouchZone
from desktop_pet.settings import ROOT, Settings
from desktop_pet.state import CompanionState
from desktop_pet.ui.pet_window import PetWindow
from desktop_pet.ui.config_center import ConfigCenterDialog
from desktop_pet.main import launch_pet


class OfflineProvider(AIProvider):
    def generate_reply(self, event, character):
        self.last_event = event
        return f"{character.display_name} {event.type}"


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "settings.json"
        quota = QuotaSnapshot("plus", QuotaWindow(89, 11, 300, 2100000000),
                              QuotaWindow(98, 2, 10080, 2100100000), 1000)
        reader = patch("desktop_pet.ui.pet_window.read_codex_quota", return_value=quota)
        self.reader = reader.start()
        self.addCleanup(reader.stop)
        self.history = ChatHistory("youyou", self.path.parent / "history")
        Settings(prefetch_pat_replies=False).save(self.path)
        with patch.object(Path, "home", return_value=self.path.parent):
            self.pet = PetWindow(Settings.load(self.path), YOUYOU, OfflineProvider(),
                                 ROOT / "assets/processed/youyou_chatGPT_cutout.png",
                                 history=self.history, root=self.path.parent)
        self.addCleanup(self.pet.close)
        self.pet.show()
        self.app.processEvents()
        self.dock = self.pet.dock
        self.card = self.pet.popover

    def test_neutral_character_and_renderer(self):
        root = self.path.parent / "fresh"
        settings = Settings.companion_defaults()
        settings.save(root / "config/settings.json")
        art = root / COMPANION.art_path
        art.parent.mkdir()
        Image.new("RGBA", (75, 100), "blue").save(art)
        dist = settings.directory("live2d_dist_dir", root)
        rig = dist / "characters/langcore/rig.json"
        rig.parent.mkdir(parents=True)
        rig.write_text("{}")
        (dist / "index.html").touch()
        pet = PetWindow(settings, COMPANION, OfflineProvider(), art, root=root)
        self.addCleanup(pet.close)
        stage = pet._stage("live2d")
        self.assertEqual(stage.studio_rig(), rig)
        self.assertTrue(stage.start_server().endswith("?char=langcore&embedPet=1"))
        stage.close()
        center = pet.config_center
        center.refresh_health()
        self.assertIn("✅", center.health_rows["live2d"].text())
        self.assertTrue(pet._apply_config({"display_name": "星星"}))
        self.assertIn("星星", pet.chat.input.placeholderText())
        self.assertEqual(pet.dock.buttons["chat"].accessibleName(), "和星星聊天")
        self.assertEqual(pet.popover.chips["active_provider"]["codex_cli"].text(), "ChatGPT (Codex CLI)")
        for key in ("gemini", "claude", "deepseek", "codex_cli"):
            center.preview_backend(key)
            self.assertNotRegex(center.backend_hint.text(), "柚柚|小氖猫|大小姐|大肥鱼")
        pet.touch_zone(TouchZone.HORN)
        self.assertNotRegex(pet.bubble.text(), "柚柚|龙角|大宗师")
        center.reset_button.click()
        center.reset_button.click()
        self.assertEqual(Settings.load(root / "config/settings.json"), Settings.companion_defaults())

    def test_chatgpt_backend_and_reset(self):
        root = self.path.parent / "desktop"
        settings = Settings.release_defaults()
        path = root / "config/settings.json"
        settings.save(path)
        art = root / CHATGPT.art_path
        art.parent.mkdir()
        Image.new("RGBA", (75, 100), "blue").save(art)
        with self.assertLogs(level="WARNING"):
            pet = PetWindow(settings, CHATGPT, OfflineProvider(), art, root=root)
        self.addCleanup(pet.close)
        self.assertEqual(pet.windowTitle(), "ChatGPT")
        self.assertEqual(pet._stage("live2d").character_id, "chatgpt")
        self.assertEqual(pet.chat.input.placeholderText(), "和ChatGPT说点什么…")
        labels = ["ChatGPT (Codex CLI)", "Gemini", "DeepSeek", "Claude", "OpenAI API"]
        chips = pet.popover.chips["active_provider"]
        self.assertEqual([button.text() for button in chips.values()], labels)
        center = pet.config_center
        self.assertEqual([title for _, title in center.backends], labels)
        self.assertTrue(pet._apply_config({"display_name": "新名字", "custom_persona_prompt": "测试"}))
        self.assertEqual(chips["codex_cli"].text(), labels[0])
        center.reset_button.click()
        with self.assertLogs(level="WARNING"):
            center.reset_button.click()
        self.assertEqual(Settings.load(path), Settings.release_defaults())
        self.assertEqual(pet.character, CHATGPT)

    def test_first_run_repair_without_art_or_codex(self):
        root = self.path.parent / "搬家后的桌宠"
        settings = Settings(codex_path="missing.exe", prefetch_pat_replies=False)
        path = root / "config/settings.json"
        settings.save(path)
        with self.assertLogs(level="WARNING"):
            first = launch_pet(settings, root)
        self.addCleanup(first.close)
        self.assertTrue(first.config_center.isVisible())
        self.assertTrue(first.config_center.tabs["health"].isChecked())
        self.assertIn("⚠️", first.config_center.health_rows["ai"].text())
        first.config_center.close()
        self.assertTrue(Settings.load(path).setup_completed)
        with self.assertLogs(level="WARNING"):
            second = launch_pet(Settings.load(path), root)
        self.addCleanup(second.close)
        self.assertFalse(second.config_center.isVisible())

    def test_config_center_tabs_and_health(self):
        self.dock.open_settings()
        self.card.center_button.click()
        center = self.pet.config_center
        self.assertIsInstance(center, ConfigCenterDialog)
        self.assertTrue(center.isWindow())
        self.assertTrue(center.isVisible())
        self.assertFalse(self.card.isVisible())
        self.assertEqual(list(center.tabs), ["ai", "paths", "memory", "health"])
        for index, key in enumerate(center.tabs):
            center.tabs[key].click()
            self.app.processEvents()
            self.assertEqual(center.stack.currentIndex(), index)
            self.assertTrue(center.tabs[key].isChecked())
        self.assertIn("❌", center.health_rows["art"].text())
        self.assertIn("✅", center.health_rows["memory_dir"].text())
        center.check_button.click()
        self.assertIn("live2d", center.health_rows)
        center.done_button.click()
        self.assertTrue(Settings.load(self.path).setup_completed)
        self.assertFalse(center.isVisible())
        next(a for a in self.pet.menu.actions() if a.text() == "配置中心").trigger()
        self.assertTrue(center.isVisible())
        self._finish_quota()
        self.assertEqual(center.quota_rows[0][1].value(), 89)

    def test_center_profile_storage_and_cli(self):
        center = self.pet.config_center
        center.open_tab()
        root = self.path.parent
        executable = root / "tools/codex.exe"
        executable.parent.mkdir()
        executable.touch()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(executable), "")):
            center._browse("codex_path")
        self.assertIn("已检测", center.codex_badge.text())
        self.assertEqual(Path(self.pet.provider.path), executable)
        self.card.chips["codex_model"]["gpt-6.2-sol"].click()
        self.card.chips["codex_reasoning_effort"]["medium"].click()
        center.tabs["paths"].click()
        center.persona.setPlainText("说话简洁，喜欢橘子。")
        QTest.qWait(530)
        for key, value in (("display_name", "小柚"), ("history_dir", "records"),
                           ("memory_dir", "notes"), ("state_dir", "stats"),
                           ("antigravity_memory_path", "shared.txt"),
                           ("live2d_dist_dir", "engine"), ("art_dir", "images")):
            center.fields[key].setText(value)
            center.fields[key].editingFinished.emit()
        saved = Settings.load(self.path)
        self.assertEqual(saved.codex_path, "tools/codex.exe")
        self.assertEqual(saved.codex_model, "gpt-6.2-sol")
        self.assertEqual(saved.codex_reasoning_effort, "medium")
        self.assertEqual(saved.custom_persona_prompt, "说话简洁，喜欢橘子。")
        self.assertEqual(self.pet.character.persona_prompt, saved.custom_persona_prompt)
        self.assertEqual(self.pet.chat.name.text(), "小柚")
        self.assertEqual(self.pet.history.path, root / "records/youyou.jsonl")
        self.assertEqual(self.pet._stage("live2d").dist, root / "engine")
        self.assertTrue((root / "stats/youyou.json").is_file())
        self.assertIn("重新启动", center.status.text())
        (root / "shared.txt").write_text("喜欢蓝色", "utf8")
        self.pet._remember("/remember 本地笔记", "本地笔记")
        self.assertTrue((root / "notes/youyou_notes.md").is_file())
        self.assertIn("喜欢蓝色", self.pet.memory_source.load_context())
        center._restore_persona()
        self.assertEqual(Settings.load(self.path).custom_persona_prompt, "")
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(root / "archives")):
            center.path_buttons["history_dir"][0].click()
        self.assertEqual(Settings.load(self.path).history_dir, "archives")
        center.path_buttons["history_dir"][2].click()
        self.assertEqual(Settings.load(self.path).history_dir, "data/history")
        self._finish_quota()

    def test_api_panel_and_factory_reset(self):
        center = self.pet.config_center
        center.open_tab()
        self.card.chips["active_provider"]["deepseek"].click()
        self.assertTrue(center.api_panel.isVisible())
        self.assertTrue(center.codex_panel.isHidden())
        self.assertEqual(center.fields["api_key"].echoMode(), QLineEdit.Password)
        for key in ("api_key", "api_model", "api_base_url"):
            center.fields[key].setText("sample")
            center.fields[key].editingFinished.emit()
        center.prefer_button.click()
        self.assertEqual(Settings.load(self.path).active_provider, "deepseek")
        self.assertEqual(Settings.load(self.path).api_key, "sample")
        center.tabs["health"].click()
        self.pet._remember("/remember 保留笔记", "保留笔记")
        with patch.object(QMessageBox, "question", side_effect=AssertionError), \
                patch("desktop_pet.ui.pet_window.create_provider", return_value=OfflineProvider()):
            center.reset_button.click()
            self.assertIn("确认", center.reset_button.text())
            self.assertEqual(Settings.load(self.path).api_key, "sample")
            with self.assertLogs(level="WARNING"):
                center.reset_button.click()
        self.assertEqual(Settings.load(self.path), Settings.factory_defaults())
        self.assertEqual(center.fields["api_key"].text(), "")
        self.assertTrue((self.card.memory_dir / "youyou_notes.md").is_file())
        self._finish_quota()
        center.close()
        self.assertTrue(Settings.load(self.path).setup_completed)

    def test_pat(self):
        QTest.mouseClick(self.pet, Qt.LeftButton, pos=QPoint(self.pet.width() // 2, 95))
        self.assertIsNotNone(self.pet.worker)
        self.assertTrue(self.pet.worker.wait(2000))
        self.app.processEvents()
        self.assertEqual(self.pet.bubble.text(), "柚柚 head_pat")
        self._finish_quota()
        self.assertEqual(self.reader.call_count, 1)
        QTest.mouseClick(self.pet.bubble, Qt.LeftButton)
        self.assertFalse(self.pet.bubble.isVisible())

    def test_hover(self):
        def enter(widget):
            self.app.sendEvent(widget, QEnterEvent(QPointF(), QPointF(), QPointF()))

        def leave(widget):
            self.app.sendEvent(widget, QEvent(QEvent.Leave))

        enter(self.pet)
        QTest.qWait(220)
        self.assertTrue(self.dock.isVisible())
        self.assertGreater(self.dock.windowOpacity(), 0.95)
        self.assertLess(self.dock.x(), self.pet.x())
        leave(self.pet)
        QTest.qWait(150)
        self.assertTrue(self.dock.isVisible())
        enter(self.dock)
        QTest.qWait(650)
        self.assertTrue(self.dock.isVisible())
        self.dock.buttons["settings"].click()
        leave(self.dock)
        QTest.qWait(650)
        self.assertTrue(self.dock.isVisible())
        self.assertTrue(self.card.isVisible())
        self.pet.move(20, 20)
        self.app.processEvents()
        self.assertGreater(self.dock.x(), self.pet.x())
        self.assertTrue(self.pet.screen().availableGeometry().contains(self.card.geometry()))
        self.card.hide()
        QTest.qWait(750)
        self.assertFalse(self.dock.isVisible())

    def test_dock_tooltip_rendering(self):
        self.dock.reveal()
        self.app.processEvents()
        tip = self.dock._tip
        for name, label in [("chat", "和柚柚聊天"), ("pat", "摸摸头"), ("settings", "设置与模型"),
                            ("lock", "锁定位置"), ("quit", "退出桌宠")]:
            with self.subTest(button=name):
                button = self.dock.buttons[name]
                self.app.sendEvent(button, QEnterEvent(QPointF(), QPointF(), QPointF()))
                self.assertTrue(tip.isVisible())
                self.assertEqual(tip.text(), label)
                self.assertTrue(self.dock.screen().availableGeometry().contains(tip.geometry()))
                self.assertLess(tip.geometry().right(), self.dock.x())
                image = tip.grab().toImage()
                self.assertGreater(image.width(), 0)
                self.assertGreater(image.height(), 0)
                pixels = [image.pixelColor(x, y) for y in range(image.height())
                          for x in range(image.width())]
                self.assertTrue(any(p.alpha() > 200 and p.red() < 100 for p in pixels),
                                "Missing opaque plum background")
                self.assertTrue(any(p.alpha() > 200 and min(p.getRgb()[:3]) > 200
                                    for p in pixels), "Missing white lettering")
                if name == "lock":
                    button.click()
                    self.assertEqual(tip.text(), "解锁位置")
                self.app.sendEvent(button, QEvent(QEvent.Leave))
                self.assertFalse(tip.isVisible())

        self.pet.move(20, 20)
        self.app.processEvents()
        button = self.dock.buttons["pat"]
        self.app.sendEvent(button, QEnterEvent(QPointF(), QPointF(), QPointF()))
        self.assertGreater(tip.x(), self.dock.geometry().right())
        self.dock.hide()
        self.assertFalse(tip.isVisible())

    def test_controls_and_persistence(self):
        self.pet.menu.actions()[0].trigger()
        self.assertTrue(self.card.isVisible())
        chips = self.card.chips
        chips["codex_model"]["gpt-6.3-astra"].click()
        self.assertEqual(self.pet.provider.model, "gpt-6.3-astra")
        chips["codex_reasoning_effort"]["low"].click()
        self.assertEqual(self.pet.provider.reasoning_effort, "low")
        chips["scale_height"][360].click()
        self.assertEqual(self.pet._anchor().height(), 360)
        self.dock.buttons["lock"].click()
        self.assertTrue(self.dock.buttons["lock"].isChecked())
        chips["active_provider"]["gemini"].click()
        self.assertTrue(chips["active_provider"]["gemini"].isChecked())
        self.assertFalse(chips["active_provider"]["codex_cli"].isChecked())
        self.assertFalse(self.pet.config_center.api_panel.isHidden())
        saved = Settings.load(self.path)
        self.assertTrue(saved.locked)
        self.assertEqual(saved.scale_height, 360)
        self.assertEqual(saved.codex_model, "gpt-6.3-astra")
        self.assertEqual(saved.codex_reasoning_effort, "low")
        self.assertEqual(saved.active_provider, "gemini")


    def _finish_quota(self):
        for _ in range(3):
            self.assertTrue(self.pet.quota_worker.wait(2000))
            self.app.processEvents()
            if not self.pet._reading:
                return
        self.fail("Quota reader did not finish")

    def test_chat_and_quota(self):
        self.dock.reveal()
        self.dock.buttons["chat"].click()
        panel = self.pet.chat
        self.assertTrue(panel.isVisible())
        self.assertFalse(self.pet.geometry().intersects(panel.geometry()))
        self._finish_quota()
        self.assertEqual(panel.quota.text(), "5h 89% · 周 98%")
        self.assertIn("重置", panel.quota.toolTip())
        self.assertEqual(self.card.plan.text(), "Plus")
        self.assertEqual(self.card.quota_rows[0][1].value(), 89)
        self.assertEqual(self.card.quota_rows[1][1].value(), 98)
        panel.input.setPlainText("你好柚柚")
        panel.input.moveCursor(panel.input.textCursor().MoveOperation.End)
        QTest.keyClick(panel.input, Qt.Key_Return, Qt.ShiftModifier)
        panel.input.insertPlainText("还在吗？")
        QTest.keyClick(panel.input, Qt.Key_Return)
        self.assertFalse(panel.send_button.isEnabled())
        self.assertTrue(panel.status.isVisible())
        self.assertTrue(self.pet.worker.wait(2000))
        self.app.processEvents()
        self._finish_quota()
        self.assertEqual(self.reader.call_count, 2)
        self.assertTrue(panel.send_button.isEnabled())
        self.assertEqual(panel.findChild(QLabel, "user").text(), "你好柚柚\n还在吗？")
        self.assertEqual(panel.findChild(QLabel, "assistant").text(), "柚柚 chat")
        context = ChatHistory("youyou", self.history.path.parent).recent_context()
        self.assertEqual(context, [("user", "你好柚柚\n还在吗？"), ("assistant", "柚柚 chat")])
        panel.input.setPlainText("谢谢")
        panel.send_button.click()
        self.assertTrue(self.pet.worker.wait(2000))
        self.app.processEvents()
        self.assertEqual(self.pet.provider.last_event.history, tuple(context))
        panel.new_button.click()
        self.assertEqual(self.history.recent_context(), [])
        panel.clear_button.click()
        self.assertEqual(panel.clear_button.text(), "确认清空?")
        self.assertEqual(len(self.history), 5)
        panel.clear_button.click()
        self.assertEqual(panel.clear_button.text(), "清空")
        self.assertEqual(len(self.history), 0)

    def test_chat_wrapping_and_scroll(self):
        self.dock.buttons["chat"].click()
        panel = self.pet.chat
        for i in range(8):
            record = ChatRecord(i, "assistant", "长消息需要完整显示。\n" * 4)
            self.history.append(record)
            panel.add_record(record)
        QTest.qWait(340)
        bubble = panel.findChild(QLabel, "assistant")
        self.assertGreaterEqual(bubble.height(), 4 * bubble.fontMetrics().height())
        bar = panel.scroll.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        self.assertEqual(bar.value(), bar.maximum())

    def test_chat_paging(self):
        for i in range(35):
            self.history.append(ChatRecord(i, "user", str(i)))
        self.dock.buttons["chat"].click()
        panel = self.pet.chat
        self.assertTrue(panel.earlier.isVisible())
        self.assertEqual(panel.rows.count(), 32)
        panel.earlier.click()
        self.assertFalse(panel.earlier.isVisible())
        self.assertEqual(panel.rows.count(), 37)

    def test_refresh_controls(self):
        self.dock.open_settings()
        self._finish_quota()
        self.card.refresh_button.click()
        self._finish_quota()
        self.assertEqual(self.reader.call_count, 2)
        self.pet.settings.active_provider = "gemini"
        self.card.sync(self.pet.settings)
        self.pet.refresh_quota()
        self.assertTrue(self.card.quota_box.isHidden())
        self.assertTrue(self.pet.chat.quota.isHidden())
        self.assertEqual(self.reader.call_count, 2)


    def test_memory_controls(self):
        def finish():
            self.assertTrue(self.card.memory_worker.wait(3000))
            self.app.processEvents()
            self.assertTrue(self.card.sync_button.isEnabled())
            self.assertTrue(self.card.import_button.isEnabled())

        self.dock.open_settings()
        home = self.path.parent / ".codex"
        home.mkdir()
        (home / "AGENTS.md").write_text("喜欢看星星", encoding="utf8")
        self.card.sync_button.click()
        finish()
        self.assertIn("同步", self.card.memory_status.text())
        self.assertIn("喜欢看星星", self.pet.memory_source.load_context())
        with patch.object(QApplication, "clipboard") as clipboard, \
                patch.object(QFileDialog, "getOpenFileName") as dialog:
            clipboard.return_value.text.return_value = "  喜欢热茶  "
            self.card.import_button.click()
            finish()
            dialog.assert_not_called()
            self.assertIn("已导入", self.card.memory_status.text())
            self.pet.pat()
            self.assertTrue(self.pet.worker.wait(2000))
            self.app.processEvents()
            self.assertIn("喜欢热茶", self.pet.provider.last_event.memory_context)
            clipboard.return_value.text.return_value = "   "
            export = self.path.parent / "export.md"
            export.write_text("最爱蓝莓", encoding="utf8")
            dialog.return_value = (str(export), "")
            self.card.import_button.click()
            finish()
            dialog.assert_called_once()
        self.dock.buttons["chat"].click()
        self.pet.chat.input.setPlainText("今天吃什么？")
        self.pet.chat.send_button.click()
        self.assertTrue(self.pet.worker.wait(2000))
        self.app.processEvents()
        context = self.pet.provider.last_event.memory_context
        self.assertIn("最爱蓝莓", context)
        self.assertIn("喜欢看星星", context)
        self.assertNotIn("喜欢热茶", context)

    def test_remember_commands_are_local(self):
        self.dock.buttons["chat"].click()
        panel = self.pet.chat
        notes = self.path.parent / "data/memory/youyou_notes.md"
        notes.parent.mkdir(parents=True)
        notes.write_text("原来的笔记", encoding="utf8")
        for text in ("/remember 喜欢星星", "/记住 多喝水"):
            panel.input.setPlainText(text)
            panel.send_button.click()
            self.assertIsNone(self.pet.worker)
            self.assertEqual(panel.input.toPlainText(), "")
        self.assertFalse(hasattr(self.pet.provider, "last_event"))
        self.assertEqual(notes.read_text(encoding="utf8"), "原来的笔记\n- 喜欢星星\n- 多喝水\n")
        self.assertIn("多喝水", self.pet.memory_source.load_context())
        self.assertEqual(self.history.recent_context(), [])
        self.assertIn("小本本", panel.findChild(QLabel, "assistant").text())
        self.assertEqual(self.pet.state.chat_count, 2)

    def test_poke_wiggle_and_snap(self):
        art = self.pet._anchor()
        QTest.mouseClick(self.pet, Qt.LeftButton, pos=self.pet.mapFromGlobal(art.center()))
        self.assertTrue(self.pet.bubble.isVisible())
        self.assertEqual(self.pet.wiggle.state(), QAbstractAnimation.State.Running)
        self.assertIsNone(self.pet.worker)
        self.assertFalse(hasattr(self.pet.provider, "last_event"))
        self.assertEqual(self.pet.state.poke_count, 1)
        area = self.pet.screen().availableGeometry()
        delta = area.topLeft() + QPoint(13, 12) - art.topLeft()
        start = self.pet.mapFromGlobal(art.center())
        QTest.mousePress(self.pet, Qt.LeftButton, pos=start)
        self.app.sendEvent(self.pet, QMouseEvent(
            QEvent.MouseMove, QPointF(start + delta), QPointF(art.center() + delta),
            Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        QTest.mouseRelease(self.pet, Qt.LeftButton, pos=start)
        QTest.qWait(230)
        self.assertEqual(self.pet._anchor().topLeft(), area.topLeft())
        self.assertEqual(self.pet.state.poke_count, 1)
        self.pet.move(self.pet.pos() + area.bottomRight() - self.pet._anchor().bottomRight()
                      - QPoint(10, 10))
        self.pet._snap_to_edge()
        QTest.qWait(230)
        self.assertEqual(self.pet._anchor().bottomRight(), area.bottomRight())

    def test_background_does_not_block_chat_or_live_pat(self):
        started = threading.Event()
        stopped = threading.Event()

        class SlowBackground(AIProvider):
            def generate_reply(self, event, character):
                started.set()
                stopped.wait(5)
                return "后台回复"

            def close(self):
                stopped.set()

        with patch.object(self.pet.provider, "background_provider", return_value=SlowBackground()):
            self.card.toggles["prefetch_pat_replies"].click()
            self.assertTrue(started.wait(2))
            self.pet.pat()
            self.assertTrue(self.pet.worker.wait(1000))
            self.app.processEvents()
            self.assertEqual(self.pet.bubble.text(), "柚柚 head_pat")
            self.dock.buttons["chat"].click()
            self.pet.chat.input.setPlainText("你好")
            self.pet.chat.send_button.click()
            self.assertTrue(self.pet.worker.wait(1000))
            self.app.processEvents()
            self.assertEqual(self.history.recent_context()[-1], ("assistant", "柚柚 chat"))
            self.assertFalse(stopped.is_set())
            self.card.toggles["prefetch_pat_replies"].click()
            self.assertTrue(stopped.is_set())

    def test_cached_pat_particles_and_combo(self):
        self.card.toggles["prefetch_pat_replies"].click()
        self.assertTrue(Settings.load(self.path).prefetch_pat_replies)
        for _ in range(100):
            if len(self.pet.pool) == 3:
                break
            QTest.qWait(10)
        self.assertEqual(len(self.pet.pool), 3)
        self.pet.pat()
        self.assertIsNone(self.pet.worker)
        self.assertEqual(self.pet.bubble.text(), "柚柚 head_pat")
        self.pet.sparkles.setCurrentTime(230)
        img = self.pet.grab().toImage()
        top = round(43 * img.devicePixelRatio())
        self.assertTrue(any(img.pixelColor(x, y).alpha() > 100
                            for x in range(img.width()) for y in range(top)))
        self.pet.pat()
        self.pet.pat()
        self.assertIn("连摸三下", self.pet.bubble.text())
        self.assertIn("摸头 3", self.card.bond.text())
        self.assertEqual(CompanionState.load("youyou", self.path.parent).affinity_points, 6)
        self.card.toggles["prefetch_pat_replies"].click()
        self.assertIsNone(self.pet.pool)

    def test_companion_settings(self):
        self.dock.open_settings()
        self.assertTrue(self.pet.breath.isActive())
        self.assertEqual(self.pet.care.interval(), 45 * 60000)
        self.pet.care.timeout.emit()
        self.assertTrue(self.pet.bubble.isVisible())
        self.assertTrue(self.pet.bubble.testAttribute(Qt.WA_ShowWithoutActivating))
        self.card.toggles["idle_breathing"].click()
        self.card.toggles["care_reminder_minutes"].click()
        self.assertFalse(self.pet.breath.isActive())
        self.assertFalse(self.pet.care.isActive())
        (self.path.parent / "start_pet.bat").write_bytes(b"@echo off")
        with patch.dict(os.environ, APPDATA=str(self.path.parent)):
            self.card.toggles["auto_start"].click()
            saved = Settings.load(self.path)
            self.assertTrue(saved.auto_start)
            self.assertFalse(saved.idle_breathing)
            self.assertEqual(saved.care_reminder_minutes, 0)
            self.card.toggles["auto_start"].click()
            self.assertFalse(Settings.load(self.path).auto_start)
        with patch("desktop_pet.ui.settings_popover.QDesktopServices.openUrl",
                   return_value=True) as launch:
            self.card.folder_button.click()
            launch.assert_called_once()
            self.assertEqual(Path(launch.call_args.args[0].toLocalFile()), self.card.memory_dir)
            self.assertTrue(self.card.memory_dir.is_dir())

    def test_sync_bundle_and_merged_import(self):
        self.dock.open_settings()
        folder = self.card.memory_dir
        folder.mkdir(parents=True)
        (folder / "youyou_cloud.md").write_text("旧版记忆", encoding="utf8")
        (folder / "neon_cat_notes.md").write_text("请勿导出", encoding="utf8")
        with patch.object(QApplication, "clipboard") as clipboard:
            self.card.export_button.click()
            self.assertTrue(self.card.memory_worker.wait(2000))
            self.app.processEvents()
            bundle = clipboard.return_value.setText.call_args.args[0]
            self.assertIn("旧版记忆", bundle)
            self.assertNotIn("请勿导出", bundle)
            self.assertIn("已复制同步包到剪贴板", self.card.memory_status.text())
            clipboard.return_value.text.return_value = "# 更新版记忆"
            self.card.import_button.click()
            self.assertTrue(self.card.memory_worker.wait(2000))
            self.app.processEvents()
        self.assertEqual(self.card.memory_status.text(), "已备份旧版并导入合并记忆")
        backup, = (folder / "backups").glob("youyou_cloud_*.md")
        self.assertEqual(backup.read_text(encoding="utf8"), "旧版记忆")
        self.assertIn("更新版记忆", self.pet.memory_source.load_context())

    def test_distill_current_session(self):
        self.history.append(ChatRecord(1, "user", "上轮消息"))
        self.history.insert_divider()
        self.dock.buttons["chat"].click()
        chat = self.pet.chat
        chat.distill_button.click()
        self.assertIsNone(self.pet.worker)
        self.history.append(ChatRecord(2, "user", "我喜欢喝咖啡"))
        with patch.object(self.pet.provider, "generate_reply", return_value="- 喜欢喝咖啡") as generate:
            chat.distill_button.click()
            self.assertFalse(chat.distill_button.isEnabled())
            self.assertTrue(self.pet.worker.wait(2000))
            self.app.processEvents()
            event = generate.call_args.args[0]
            self.assertEqual(event.type, "distill_memory")
            self.assertEqual(event.history, (("user", "我喜欢喝咖啡"),))
            self.assertEqual(event.memory_context, "")
        self.assertTrue(chat.distill_button.isEnabled())
        self.assertEqual(chat.status.text(), "已提炼本轮精华写入长期记忆～")
        self.assertEqual(len(self.history), 3)
        self.assertIn("喜欢喝咖啡", self.pet.memory_source.load_context())
        notes = self.card.memory_dir / "youyou_notes.md"
        original = notes.read_bytes()
        with patch.object(self.pet.provider, "generate_reply", return_value="无"):
            chat.distill_button.click()
            self.assertTrue(self.pet.worker.wait(2000))
            self.app.processEvents()
        self.assertIn("没有需要新增", chat.status.text())
        self.assertEqual(notes.read_bytes(), original)
        with patch.object(self.pet.provider, "generate_reply", side_effect=RuntimeError), \
                self.assertLogs(level="ERROR"):
            chat.distill_button.click()
            self.assertTrue(self.pet.worker.wait(2000))
            self.app.processEvents()
        self.assertIn("失败", chat.status.text())
        self.assertEqual(notes.read_bytes(), original)

    def test_gaze_and_nuzzle(self):
        art = self.pet._anchor()
        head = QPoint(art.center().x() + 20, art.top() + 45)
        with patch("desktop_pet.ui.pet_window.QCursor.pos", return_value=head + QPoint(600, 0)):
            self.pet._last_tick -= .033
            self.pet._tick()
        self.assertGreater(self.pet.gaze_tilt, 0)
        self.assertLess(self.pet.gaze_tilt, 4.5)
        self.pet._track_cursor(head, 10)
        self.pet._track_cursor(head, 11.4)
        self.assertEqual(self.pet.emotion, Emotion.IDLE)
        self.pet._track_cursor(head, 11.55)
        self.assertEqual(self.pet.emotion, Emotion.CLINGY)
        self.assertEqual(self.pet.portrait.motion, "nuzzle")
        self.card.toggles["gaze_tracking"].click()
        self.assertFalse(Settings.load(self.path).gaze_tracking)
        self.assertEqual(self.pet.portrait.target, (0, 0))

    def test_dialogue_drives_avatar(self):
        self.dock.buttons["chat"].click()
        with patch.object(self.pet.provider, "generate_reply", return_value="[Happy] 早安呀！"):
            self.pet.chat.input.setPlainText("早")
            self.pet.chat.send_button.click()
            self.assertTrue(self.pet.worker.wait(2000))
            self.app.processEvents()
        self.assertEqual(self.pet.emotion, Emotion.HAPPY)
        self.assertEqual(self.pet.sparkles.state(), QAbstractAnimation.State.Running)
        self.assertEqual(self.pet.chat.findChild(QLabel, "assistant").text(), "早安呀！")
        self.assertEqual(self.history.recent_context()[-1], ("assistant", "早安呀！"))
        with patch.object(self.pet.provider, "generate_reply", return_value="[shy] 角尖好烫～"):
            self.pet.pat()
            self.assertTrue(self.pet.worker.wait(2000))
            self.app.processEvents()
        self.assertEqual(self.pet.emotion, Emotion.SHY)
        self.assertEqual(self.pet.bubble.text(), "角尖好烫～")
        self.assertEqual(self.pet.portrait.motion, "dodge")
        self.pet.portrait.elapsed = .30
        rect, transform = self.pet._pose()
        self.assertGreater(abs(transform.map(rect.center()).x() - rect.center().x()), 6)
        self.pet.set_emotion(Emotion.HUG)
        self.assertEqual(self.pet.portrait.motion, "hug")
        self.assertEqual(self.pet.sparkles.state(), QAbstractAnimation.State.Running)
        self.pet.emotion_reset.timeout.emit()
        self.assertEqual(self.pet.emotion, Emotion.IDLE)

    def test_live2d_window_events_and_fallback(self):
        commands = []
        stage = Live2DRenderer(self.pet.character_dir, commands.append)
        with patch.object(stage, "supported", return_value=True), patch.object(stage, "attach"):
            self.pet._use_renderer(stage)
        self.pet.set_emotion(Emotion.CLINGY)
        self.pet.bubble.say("thinking", self.pet._anchor(), thinking=True)
        self.assertIn("[false]", commands[-1])
        self.pet.bubble.say("hello", self.pet._anchor())
        self.assertIn("setSpeaking(...[true])", commands[-1])
        self.pet.bubble.hide()
        self.assertIn("setSpeaking(...[false])", commands[-1])
        self.assertTrue(any('setEmotion(...["clingy"])' in c for c in commands))
        self.assertTrue(any('triggerMotion(...["nuzzle"])' in c for c in commands))
        self.pet._chat("hello")
        self.assertTrue(self.pet.worker.wait(2000))
        self.app.processEvents()
        self.assertTrue(self.pet.chat_speech.isActive())
        self.assertTrue(any('setSpeaking(...[true])' in c for c in commands[-3:]))
        self._finish_quota()
        with self.assertLogs(level="WARNING"):
            self.pet._fallback()
        self.assertIs(self.pet.renderer, self.pet.portrait)
        self.assertEqual(self.pet.settings.renderer_mode, "portrait_25d")

    def test_reserved_renderer_notices(self):
        self.dock.open_settings()
        chips = self.card.chips["renderer_mode"]
        for mode in ("iki", "live2d"):
            chips[mode].click()
            self.assertIn(f"Character_art/youyou/{mode}/", self.pet.bubble.text())
            self.assertTrue(chips["portrait_25d"].isChecked())
            self.assertEqual(self.pet.settings.renderer_mode, "portrait_25d")
            self.assertIs(self.pet.renderer, self.pet.portrait)
        path = self.pet.character_dir / "iki/test.iki"
        path.parent.mkdir()
        path.touch()
        chips["iki"].click()
        self.assertEqual(self.pet.renderer.available_model_path(), path)
        self.assertEqual(Settings.load(self.path).renderer_mode, "iki")
        chips["portrait_25d"].click()
        self.assertIs(self.pet.renderer, self.pet.portrait)

    def test_action_playback_and_fallback(self):
        folder = self.pet.actions.directory
        a = Image.new("RGBA", (16, 16), "red")
        b = Image.new("RGBA", (16, 16), "blue")
        for ext, fmt in (("gif", "GIF"), ("webp", "WEBP"), ("apng", "PNG")):
            with self.subTest(format=fmt):
                path = folder / f"happy.{ext}"
                a.save(path, format=fmt, save_all=True, append_images=[b], duration=80, loop=0)
                self.pet.set_emotion(Emotion.HAPPY)
                self.assertFalse(self.pet.player.frame.isNull())
                self.assertTrue(self.pet.player.timer.isActive())
                for _ in range(30):
                    if self.pet.player.frame.pixelColor(0, 0).blue() > 180:
                        break
                    QTest.qWait(10)
                self.assertGreater(self.pet.player.frame.pixelColor(0, 0).blue(), 180)
                self.pet.set_emotion(Emotion.IDLE)
                self.assertTrue(self.pet.player.frame.isNull())
                path.unlink()
        path = folder / "idle.png"
        path.write_bytes(b"not a png")
        self.pet.player.reload()
        self.assertTrue(self.pet.player.frame.isNull())
        a.save(path)
        QTest.qWait(350)
        self.assertFalse(self.pet.player.frame.isNull())
        path.unlink()
        QTest.qWait(350)
        self.assertTrue(self.pet.player.frame.isNull())

    def test_offline_companion_badge_cache_and_chat(self):
        from desktop_pet.offline import OfflineProvider as RealOfflineProvider

        root = self.path.parent / "offline_pet"
        settings = Settings(active_provider="offline", renderer_mode="portrait_25d",
                            prefetch_pat_replies=False)
        path = root / "config/settings.json"
        settings.save(path)
        art = root / "Character_art" / CHATGPT.art_path.name
        art.parent.mkdir(parents=True)
        Image.new("RGBA", (80, 110), "lavender").save(art)
        pet = PetWindow(settings, CHATGPT, RealOfflineProvider(), art, root=root)
        self.addCleanup(pet.close)
        pet.show()
        self.app.processEvents()

        # Cute top-right offline badge is visible and opens AI tab on click
        self.assertFalse(self.app.quitOnLastWindowClosed())
        self.assertTrue(pet.offline)
        self.assertTrue(pet.offline_badge.isVisible())
        pet.chat.toggle(pet.dock)
        self.app.processEvents()
        self.assertTrue(pet.chat.offline_banner.isVisible())
        self.assertEqual(pet.chat.quota.text(), "离线中")
        pet.chat.hide()
        pet.offline_badge.clicked.emit()
        self.app.processEvents()
        self.assertTrue(pet.config_center.isVisible())
        self.assertTrue(pet.config_center.tabs["ai"].isChecked())
        pet.config_center.close()

        # Offline pat consumes persisted local cache first, then falls back to tiered presets
        pet.pat_cache.push("[happy] 这是离线前存好的本地缓存台词～")
        pet.pat()
        self.assertEqual(pet.bubble.text(), "这是离线前存好的本地缓存台词～")
        self.assertEqual(pet.state.pat_count, 1)
        pet.pat()
        self.assertTrue(pet.bubble.text())
        self.assertEqual(pet.state.pat_count, 2)

        # Offline chat responds locally without spawning AI worker and saves history
        pet._chat("早安呀")
        self.assertIsNone(pet.worker)
        records, _ = pet.history.load_page()
        self.assertEqual([r.role for r in records[-2:]], ["user", "assistant"])
        self.assertEqual(records[-1].source, "offline")
        self.assertEqual(pet.state.chat_count, 1)

        # Switching offline -> codex_cli expands popover cleanly without squishing quota_box
        offline_height = pet.popover.height()
        self.assertTrue(pet._apply_config({"offline_mode": False, "active_provider": "codex_cli"}))
        pet.popover.show()
        self.app.processEvents()
        self.assertGreater(pet.popover.height(), offline_height + 40)
        self.assertGreaterEqual(pet.popover.quota_box.height(), 50)
        pet.popover.hide()

    def test_trilingual_live_switch(self):
        from desktop_pet.offline import OfflineProvider as RealOfflineProvider

        root = self.path.parent / "i18n_pet"
        settings = Settings(active_provider="offline", renderer_mode="portrait_25d",
                            prefetch_pat_replies=False, language="zh")
        path = root / "config/settings.json"
        settings.save(path)
        art = root / "Character_art" / CHATGPT.art_path.name
        art.parent.mkdir(parents=True)
        Image.new("RGBA", (80, 110), "lavender").save(art)
        pet = PetWindow(settings, CHATGPT, RealOfflineProvider(), art, root=root)
        self.addCleanup(pet.close)
        pet.show()
        self.app.processEvents()

        # Switch to Japanese seamlessly without restarting
        pet.popover.chips["language"]["ja"].click()
        self.app.processEvents()
        self.assertEqual(pet.settings.language, "ja")
        self.assertEqual(pet.offline_badge._label, "オフライン")
        self.assertEqual(pet.popover.title_label.text(), "クイック設定")
        self.assertEqual(pet.chat.send_button.text(), "送信")
        self.assertEqual(pet.config_center.done_button.text(), "完了")
        self.assertEqual(pet.config_center.detect_button.text(), "🔍 自動検出")
        self.assertEqual(pet.popover.chips["codex_model"][""].text(), "ローカル既定に従う")
        self.assertIn("はじめまして", pet.popover.bond.text())

        # Switch to English seamlessly and verify offline chat responds in English
        pet.popover.chips["language"]["en"].click()
        self.app.processEvents()
        self.assertEqual(pet.settings.language, "en")
        self.assertEqual(pet.offline_badge._label, "Offline")
        self.assertEqual(pet.popover.title_label.text(), "Quick Settings")
        self.assertEqual(pet.chat.send_button.text(), "Send")
        self.assertEqual(pet.config_center.done_button.text(), "Done")
        self.assertEqual(pet.config_center.detect_button.text(), "🔍 Auto-Detect")
        self.assertEqual(pet.popover.chips["codex_model"][""].text(), "Follow Local Default")
        pet._chat("good morning")
        records, _ = pet.history.load_page()
        self.assertIn("morning", records[-1].text.lower())
        self.assertEqual(Settings.load(path).language, "en")

    def test_multi_character_isolation_and_live_switch(self):
        from desktop_pet.offline import OfflineProvider as RealOfflineProvider

        root = self.path.parent / "multi_char_pet"
        settings = Settings(active_character="chatgpt", active_provider="offline",
                            renderer_mode="portrait_25d", prefetch_pat_replies=False)
        path = root / "config/settings.json"
        settings.save(path)
        art = root / "Character_art" / CHATGPT.art_path.name
        art.parent.mkdir(parents=True)
        Image.new("RGBA", (80, 110), "lavender").save(art)
        pet = PetWindow(settings, CHATGPT, RealOfflineProvider(), art, root=root)
        self.addCleanup(pet.close)
        pet.show()
        self.app.processEvents()

        # Configure ChatGPT character with its own chat & pat history
        pet.pat()
        pet._chat("我是第一个角色的消息")
        self.assertEqual(pet.state.pat_count, 1)
        self.assertEqual(pet.history.path.stem, "chatgpt")

        # Switch live to DeepSeek character and give it its own encrypted API key & name
        self.assertTrue(pet.switch_character("deepseek"))
        self.assertEqual(pet.character.id, "deepseek")
        self.assertEqual(pet.config_center.backend, "deepseek")
        self.assertFalse(pet.config_center.api_panel.isHidden())
        self.assertTrue(pet.config_center.offline_panel.isHidden())
        self.assertEqual(pet.state.pat_count, 0)
        self.assertEqual(pet.history.path.stem, "deepseek")
        self.assertEqual(pet.history.load_page()[0], [])
        self.assertTrue(pet._apply_config({
            "active_provider": "deepseek",
            "api_key": "sk-deepseek-only-key",
            "display_name": "小鲸鱼",
        }))
        self.assertFalse(pet.offline)
        self.assertFalse(pet.offline_badge.isVisible())

        # Create a brand new custom character and verify full isolation
        cid = pet.create_custom_character("自定义新伙伴", "offline")
        self.assertIsNotNone(cid)
        self.assertEqual(pet.character.display_name, "自定义新伙伴")
        self.assertEqual(pet.settings.api_key, "")
        self.assertTrue(pet.offline)

        # Switch back to DeepSeek -> its encrypted key and custom name are preserved intact
        self.assertTrue(pet.switch_character("deepseek"))
        self.assertEqual(pet.character.display_name, "小鲸鱼")
        self.assertEqual(pet.settings.api_key, "sk-deepseek-only-key")
        self.assertFalse(pet.offline)

        # Switch back to ChatGPT -> its original pat count and history are untouched
        self.assertTrue(pet.switch_character("chatgpt"))
        self.assertEqual(pet.state.pat_count, 1)
        records, _ = pet.history.load_page()
        self.assertEqual(records[0].text, "我是第一个角色的消息")

        # Global offline_mode stays ON even when switching to a configured online character,
        # while the character's bound AI backend still updates cleanly.
        self.assertTrue(pet._apply_config({"offline_mode": True}))
        self.assertTrue(pet.offline)
        self.assertTrue(pet.switch_character("deepseek"))
        self.assertEqual(pet.character.id, "deepseek")
        self.assertEqual(pet.settings.active_provider, "deepseek")
        self.assertTrue(pet.settings.offline_mode)
        self.assertTrue(pet.offline)
        self.assertTrue(pet.offline_badge.isVisible())

        # Switching AI backend keeps the current character unchanged
        self.assertTrue(pet._apply_config({"active_provider": "gemini"}))
        self.assertEqual(pet.character.id, "deepseek")
        self.assertTrue(pet.offline)

        # Turning global offline_mode OFF restores online mode cleanly
        self.assertTrue(pet._apply_config({"active_provider": "deepseek", "offline_mode": False}))
        self.assertFalse(pet.offline)
        self.assertFalse(pet.offline_badge.isVisible())

        # Disk file must never contain plaintext API key
        self.assertNotIn("sk-deepseek-only-key", path.read_text(encoding="utf-8"))
