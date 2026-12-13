import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop_pet.ai.base import AIProvider, InteractionEvent
from desktop_pet.emotion import Emotion, parse_emotion
from desktop_pet.renderers.actions import ActionLibrary
from desktop_pet.renderers.portrait import PortraitRenderer
from desktop_pet.renderers.web_stage import IkiRenderer, Live2DRenderer
from desktop_pet.ai.codex_cli_provider import build_prompt
from desktop_pet.ai.prefetch import PrefetchPool
from desktop_pet.state import CompanionState
from desktop_pet.startup import set_auto_start
from desktop_pet.ai.codex_cli_provider import CodexCLIProvider, FALLBACK, locate_codex
from desktop_pet.ai.quota import format_quota, read_codex_quota
from desktop_pet.history import ChatHistory, ChatRecord
from desktop_pet.ai.registry import RESERVED, create_provider
from desktop_pet.characters.presets import CHATGPT, COMPANION, PRESETS, YOUYOU
from desktop_pet.zones import reactions_for
from desktop_pet.image_utils import ensure_cutout, remove_exterior
from desktop_pet.memory.importer import append_note, import_cloud_memory_file, import_cloud_memory_text
from desktop_pet.memory.sync_bridge import (
    append_changelog, export_sync_bundle, import_merged_memory, save_distilled_memory,
)
from desktop_pet.memory.registry import build_memory_source, source_for_id
from desktop_pet.memory.sources import (
    CodexLocalMemorySource, CompositeMemorySource, MarkdownFileMemorySource,
)
from desktop_pet.settings import ROOT, Settings
from desktop_pet.health import check_environment
from desktop_pet.main import prepare_portrait


class StandaloneTests(unittest.TestCase):
    def test_chatgpt_release_identity(self):
        self.assertIs(PRESETS["chatgpt"], CHATGPT)
        self.assertIs(PRESETS["youyou"], YOUYOU)
        self.assertEqual(Settings.factory_defaults().active_character, YOUYOU.id)
        self.assertEqual(CHATGPT.art_path, Path("Character_art/chatgpt.png"))
        self.assertEqual(CHATGPT.live2d_id, "chatgpt")
        settings = Settings.release_defaults()
        self.assertEqual((settings.active_character, settings.display_name, settings.renderer_mode,
                          settings.active_provider), ("chatgpt", "ChatGPT", "live2d", "codex_cli"))
        self.assertFalse(any((settings.setup_completed, settings.custom_persona_prompt,
                              settings.codex_path, settings.api_key, settings.antigravity_memory_path)))
        self.assertTrue(CHATGPT.persona_prompt.startswith("你是 ChatGPT，"))
        self.assertEqual(reactions_for(CHATGPT.id), reactions_for(COMPANION.id))
        with patch("desktop_pet.ai.codex_cli_provider.locate_codex", side_effect=FileNotFoundError):
            for event in (InteractionEvent("chat", text="你好"), InteractionEvent("head_pat")):
                with self.assertLogs(level="WARNING"):
                    reply = CodexCLIProvider().generate_reply(event, CHATGPT)
                self.assertIn("ChatGPT", reply)
                self.assertNotRegex(reply + build_prompt(event, CHATGPT), "柚柚|大宗师|小氖猫|大小姐|youyou")

    def test_companion_preset_and_isolated_memory(self):
        self.assertIs(PRESETS["companion"], COMPANION)
        self.assertEqual(COMPANION.display_name, "桌宠伙伴")
        self.assertEqual(COMPANION.art_path, Path("Character_art/companion.png"))
        self.assertEqual(COMPANION.live2d_id, "langcore")
        settings = Settings.companion_defaults()
        self.assertEqual(settings.renderer_mode, "live2d")
        self.assertFalse(settings.prefetch_pat_replies or settings.setup_completed)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            memory = settings.directory("memory_dir", root)
            memory.mkdir(parents=True)
            (memory / "youyou_notes.md").write_text("仅个人使用", encoding="utf8")
            append_note("companion", "喜欢看书", memory)
            context = build_memory_source(COMPANION, settings, root).load_context()
            bundle = export_sync_bundle("companion", memory)
            for text in (context, bundle):
                self.assertIn("喜欢看书", text)
                self.assertNotIn("仅个人使用", text)
            self.assertIn("桌宠伙伴", bundle)
            with self.assertRaises(ValueError):
                import_merged_memory("companion", bundle, memory)

    def test_companion_replies(self):
        replies = [build_prompt(InteractionEvent("chat", text="你好"), COMPANION)]
        for reaction in reactions_for("companion").values():
            replies.extend([reaction.label, *reaction.replies])
        with patch("desktop_pet.ai.codex_cli_provider.locate_codex", side_effect=FileNotFoundError):
            for kind in ("head_pat", "chat"):
                with self.assertLogs(level="WARNING"):
                    reply = CodexCLIProvider().generate_reply(InteractionEvent(kind), COMPANION)
                self.assertIn(COMPANION.display_name, reply)
                replies.append(reply)
        self.assertNotRegex(" ".join(replies), "柚柚|大宗师|龙角|小氖猫|大小姐|翅膀|主人")

    def test_frozen_root_and_startup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "测试 desktop"
            root.mkdir()
            exe = root / "DesktopPet.exe"
            exe.touch()
            startup = root / "Startup"
            with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", str(exe)):
                path = set_auto_start(True, root, startup)
                content = path.read_text("utf8")
                self.assertIn(f'start "" "{exe}"', content)
                self.assertNotIn("start_pet.bat", content)
                set_auto_start(False, root, startup)
                self.assertFalse(path.exists())
            # Use a fresh interpreter so module-level defaults and imported ROOT are both tested.
            code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
sys.executable = sys.argv[2]
sys.frozen = True
from desktop_pet.settings import Settings, ROOT
from desktop_pet.characters.presets import PRESETS
assert ROOT == Path(sys.executable).parent
assert 'youyou' not in PRESETS
settings = Settings.load()
assert settings == Settings.release_defaults()
assert settings.active_character == 'chatgpt'
assert 'desktop_pet.characters.workspace' not in sys.modules
assert settings.directory('memory_dir') == ROOT / 'data/memory'
settings.save()
"""
            subprocess.run([sys.executable, "-c", code, str(ROOT / "src"), str(exe)],
                           cwd=folder, check=True, timeout=15)
            self.assertEqual(Settings.load(root / "config/settings.json").active_character, "chatgpt")


class CutoutTests(unittest.TestCase):
    def test_enclosed_white_and_feather(self):
        image = Image.new("RGB", (11, 11), (250, 250, 250))
        draw = ImageDraw.Draw(image)
        draw.rectangle((2, 2, 8, 8), fill="white", outline="black")
        draw.point((2, 5), (215, 215, 215))
        result = remove_exterior(image)
        self.assertEqual(result.getpixel((10, 6))[3], 0)
        self.assertEqual(result.getpixel((3, 5)), (255, 255, 255, 255))
        self.assertIn(result.getpixel((2, 5))[3], range(1, 255))
        self.assertEqual(result.getpixel((2, 6))[3], 255)

    def test_portrait(self):
        source = ROOT / YOUYOU.art_path
        path = ROOT / "assets/processed/youyou_chatGPT_cutout.png"
        with self.assertRaises(ValueError):
            ensure_cutout(source, source)
        with Image.open(source) as art, Image.open(ensure_cutout(source, path)) as result:
            self.assertEqual(result.mode, "RGBA")
            self.assertEqual(result.size, art.size)
            self.assertEqual(result.getpixel((0, 0))[3], 0)
            for point in ((760, 410), (760, 1460)):
                self.assertEqual(result.getpixel(point), (*art.getpixel(point), 255))


class SettingsTests(unittest.TestCase):
    def test_portable_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "桌宠 V5"
            absolute = root.parent / "other" / "notes.md"
            self.assertEqual(Settings.resolve_path("notes/a.txt", "", root), root / "notes/a.txt")
            self.assertEqual(Settings.resolve_path("  ", "data/history", root), root / "data/history")
            self.assertEqual(Settings.resolve_path(str(absolute), "ignored", root), absolute)
            self.assertEqual(Settings.resolve_path("data/../files", "", root), root / "files")
            for settings in (Settings(), Settings.factory_defaults()):
                for key in ("art_dir", "live2d_dist_dir", "memory_dir", "history_dir", "state_dir"):
                    self.assertFalse(Path(getattr(settings, key)).is_absolute())
                    self.assertTrue(settings.directory(key, root).is_relative_to(root))
            path = root / "config/settings.json"
            path.parent.mkdir(parents=True)
            path.write_text('{"active_character":"youyou","locked":true}', "utf8")
            legacy = Settings.load(path)
            self.assertTrue(legacy.locked)
            self.assertEqual(legacy.memory_dir, "data/memory")
            self.assertFalse(legacy.setup_completed)
            self.assertEqual(legacy.custom_persona_prompt, "")
            self.assertEqual(legacy.api_key, "")

    def test_portable_health_and_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            settings = Settings(codex_path="bin/codex.exe", art_dir="images",
                                history_dir="chats", memory_dir="notes", state_dir="stats",
                                live2d_dist_dir="web", renderer_mode="live2d")
            def checks():
                return {c.key: c for c in check_environment(settings, YOUYOU, root)}

            missing = checks()
            for key in ("live2d", "art"):
                self.assertTrue(missing[key].critical)
            self.assertEqual(missing["ai"].level, "warning")
            for directory in ("chats", "notes", "stats"):
                self.assertEqual(list((root / directory).iterdir()), [])
            (root / "images").mkdir()
            (root / "bin").mkdir()
            (root / "bin/codex.exe").touch()
            (root / "web/characters/youyou").mkdir(parents=True)
            (root / "web/index.html").touch()
            self.assertTrue(checks()["live2d"].critical)
            (root / "web/characters/youyou/rig.json").write_text("{}", "utf8")
            Image.new("RGB", (15, 24), "purple").save(root / "images" / YOUYOU.art_path.name)
            self.assertTrue(all(c.level == "ok" for c in checks().values()))
            self.assertTrue(prepare_portrait(settings, YOUYOU, root).is_file())
            self.assertEqual(Path(create_provider(settings, YOUYOU, root).path), root / "bin/codex.exe")
            settings.memory_dir = "web/index.html"
            self.assertTrue(checks()["memory_dir"].critical)
            settings.active_provider = "offline"
            self.assertEqual(checks()["ai"].level, "ok")
            settings.active_provider = "openai"
            self.assertEqual(checks()["ai"].level, "warning")
            settings.api_key, settings.api_model, settings.api_base_url = "private", "test", "https://example.test"
            self.assertEqual(checks()["ai"].level, "ok")
            self.assertNotIn("private", repr(settings))
            self.assertNotIn("private", checks()["ai"].message)

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"locked": true}', encoding="utf8")
            settings = Settings.load(path)
            self.assertTrue(settings.locked)
            self.assertEqual(settings.codex_reasoning_effort, "")
            settings.codex_path = "柚柚/codex.exe"
            settings.codex_model = "gpt-6-luna"
            settings.codex_reasoning_effort = "medium"
            settings.save()
            self.assertEqual(Settings.load(path), settings)
            self.assertIn("柚柚", path.read_text(encoding="utf8"))
            settings.codex_reasoning_effort = "high"
            with self.assertRaises(ValueError):
                settings.save()
            self.assertEqual(Settings.load(path).codex_reasoning_effort, "medium")


class ProviderTests(unittest.TestCase):
    def test_registry(self):
        from desktop_pet.ai.http_providers import ClaudeAPIProvider, GeminiAPIProvider, OpenAICompatibleProvider
        from desktop_pet.offline import OfflineProvider

        settings = Settings()
        self.assertIsInstance(create_provider(settings, YOUYOU), CodexCLIProvider)
        self.assertIsInstance(create_provider(Settings(active_provider="offline"), YOUYOU), OfflineProvider)
        self.assertIsInstance(create_provider(Settings(active_provider="openai"), YOUYOU), OpenAICompatibleProvider)
        self.assertIsInstance(create_provider(Settings(active_provider="deepseek"), YOUYOU), OpenAICompatibleProvider)
        self.assertIsInstance(create_provider(Settings(active_provider="gemini"), YOUYOU), GeminiAPIProvider)
        self.assertIsInstance(create_provider(Settings(active_provider="claude"), YOUYOU), ClaudeAPIProvider)

    def test_dpapi_secret_storage_and_http_providers(self):
        from desktop_pet.ai.http_providers import api_is_configured, create_http_provider
        from desktop_pet.secrets import DPAPI_PREFIX, protect_secret, unprotect_secret

        # Windows DPAPI encrypts api_key on disk while remaining transparent on load
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            s = Settings(active_provider="deepseek", api_key="sk-secret-test-999")
            s.save(path)
            raw_text = path.read_text(encoding="utf-8")
            self.assertNotIn("sk-secret-test-999", raw_text)
            if sys.platform == "win32":
                self.assertIn(DPAPI_PREFIX, raw_text)
            loaded = Settings.load(path)
            self.assertEqual(loaded.api_key, "sk-secret-test-999")
            self.assertEqual(unprotect_secret(protect_secret("hello-key")), "hello-key")

        # Local Ollama endpoint works without API key
        self.assertTrue(api_is_configured("openai", "http://127.0.0.1:11434/v1", "", "llama3"))
        self.assertFalse(api_is_configured("deepseek", "", "", "deepseek-chat"))

        # OpenAI / DeepSeek, Gemini, and Claude request/response parsing
        event = InteractionEvent("chat", "你好", (("user", "嗨"), ("assistant", "在呢")))
        with patch("desktop_pet.ai.http_providers._post_json",
                   return_value={"choices": [{"message": {"content": "[happy] 收到啦"}}]}) as post:
            p = create_http_provider("deepseek", "", "sk-ds", "")
            self.assertEqual(p.generate_reply(event, CHATGPT), "[happy] 收到啦")
            self.assertTrue(post.call_args.args[0].endswith("/chat/completions"))
            self.assertEqual(post.call_args.args[1]["Authorization"], "Bearer sk-ds")

        with patch("desktop_pet.ai.http_providers._post_json",
                   return_value={"candidates": [{"content": {"parts": [{"text": "[happy] Gemini OK"}]}}]}) as post:
            p = create_http_provider("gemini", "", "gm-key", "")
            self.assertEqual(p.generate_reply(event, CHATGPT), "[happy] Gemini OK")
            self.assertIn(":generateContent", post.call_args.args[0])
            self.assertEqual(post.call_args.args[1]["x-goog-api-key"], "gm-key")

        with patch("desktop_pet.ai.http_providers._post_json",
                   return_value={"content": [{"type": "text", "text": "[happy] Claude OK"}]}) as post:
            p = create_http_provider("claude", "", "cl-key", "")
            self.assertEqual(p.generate_reply(event, CHATGPT), "[happy] Claude OK")
            self.assertTrue(post.call_args.args[0].endswith("/messages"))
            self.assertEqual(post.call_args.args[1]["x-api-key"], "cl-key")

    def test_per_call_options(self):
        def respond(args, folder):
            Path(folder, "reply.txt").write_text("好的", encoding="utf8")

        for model, effort in [("", ""), ("gpt-6-luna", "low"), ("", "medium"),
                              ("gpt-6.2-sol", "")]:
            settings = Settings(codex_path=sys.executable, codex_model=model,
                                codex_reasoning_effort=effort)
            provider = create_provider(settings, YOUYOU)
            with patch.object(provider, "_run", side_effect=respond) as run:
                provider.generate_reply(InteractionEvent("head_pat"), YOUYOU)
                args = run.call_args.args[0]
                self.assertEqual("--model" in args, bool(model))
                self.assertEqual("-c" in args, bool(effort))
                if model:
                    self.assertEqual(args[args.index("--model") + 1], model)
                if effort:
                    self.assertEqual(args[args.index("-c") + 1],
                                     f'model_reasoning_effort="{effort}"')

    def test_missing(self):
        with patch("desktop_pet.ai.codex_cli_provider.locate_codex", side_effect=FileNotFoundError):
            with self.assertLogs(level="WARNING"):
                self.assertEqual(CodexCLIProvider().generate_reply(InteractionEvent("head_pat"), YOUYOU),
                                 FALLBACK)
                background = CodexCLIProvider().background_provider()
                self.assertEqual(background.generate_reply(InteractionEvent("head_pat"), YOUYOU), "")

    def test_cli(self):
        # Run a local stand-in via Python, without contacting a model.
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "fake.py"
            script.write_text(
                "import pathlib, sys, time\n"
                "if '--model' in sys.argv: time.sleep(10)\n"
                "assert '摸' in sys.argv[-1]\n"
                "pathlib.Path(sys.argv[sys.argv.index('-o')+1]).write_text('你好～', encoding='utf8')\n",
                encoding="utf8",
            )
            self.assertEqual(locate_codex(sys.executable), Path(sys.executable).resolve())

            class FakeCLI(CodexCLIProvider):
                def _run(self, args, folder):
                    super()._run([args[0], str(script), *args[1:]], folder)

            event = InteractionEvent("head_pat")
            self.assertEqual(FakeCLI(sys.executable).generate_reply(event, YOUYOU), "你好～")
            with self.assertLogs(level="WARNING") as logs:
                reply = FakeCLI(sys.executable, "slow", 0.2).generate_reply(event, YOUYOU)
                self.assertEqual(reply, FALLBACK)
                self.assertIn("timed out", logs.output[0])


class QuotaTests(unittest.TestCase):
    def test_recent_codex_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIsNone(read_codex_quota(root))
            day = root / "2026/12/12"
            day.mkdir(parents=True)

            def event(used, name="codex"):
                limits = dict(limit_id=name, plan_type="plus",
                              primary=dict(used_percent=used, window_minutes=300, resets_at=1500),
                              secondary=dict(used_percent=2, window_minutes=10080, resets_at=2000))
                return json.dumps(dict(timestamp=999, type="event_msg",
                                       payload=dict(type="token_count", rate_limits=limits)))

            older = root / "old.jsonl"
            older.write_text(event(75), encoding="utf8")
            os.utime(older, (100, 100))
            path = day / "new.jsonl"
            path.write_text("\n".join([event(50), event(11), event(8, "other"),
                                       '{"type":"token_count","rate_limits":null}',
                                       "x" * 65536, '{"unfinished"']), encoding="utf8")
            snap = read_codex_quota(root, now=1000)
            self.assertEqual(snap.plan_type, "plus")
            self.assertEqual(snap.updated_at, 999)
            self.assertEqual(format_quota(snap), "5h 剩余 89% · 7天 剩余 98%")
            self.assertEqual(format_quota(snap, compact=True), "5h 89% · 周 98%")
            reset = read_codex_quota(root, now=1500)
            self.assertEqual(reset.primary.remaining_pct, 100)
            self.assertEqual(reset.primary.used_percent, 11)
            self.assertEqual(reset.secondary.remaining_pct, 98)
            path.write_text(event(105), encoding="utf8")
            self.assertEqual(read_codex_quota(root, now=1000).primary.remaining_pct, 0)


class HistoryTests(unittest.TestCase):
    def test_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "history"
            store = ChatHistory("youyou", root)
            self.assertEqual(store.load_page(), ([], False))
            for i in range(35):
                store.append(ChatRecord(i, "user", f"第{i}条\n你好", model="test"))
            reopened = ChatHistory("youyou", root)
            page, more = reopened.load_page()
            self.assertTrue(more)
            self.assertEqual(page[0].ts, 5)
            old, more = reopened.load_page(before_index=5)
            self.assertFalse(more)
            self.assertEqual(len(old), 5)
            self.assertEqual(len(reopened.recent_context()), 12)
            self.assertEqual(reopened.recent_context(0), [])
            reopened.insert_divider()
            self.assertEqual(reopened.recent_context(), [])
            reopened.append(ChatRecord(50, "assistant", "你好呀"))
            self.assertEqual(store.recent_context(), [("assistant", "你好呀")])
            self.assertEqual(len(store), 37)
            self.assertEqual(len(ChatHistory("neon_cat", root)), 0)
            reopened.clear()
            self.assertEqual(store.load_page(), ([], False))

    def test_chat_prompt(self):
        provider = CodexCLIProvider(sys.executable)
        event = InteractionEvent("chat", "那你呢？", (("user", "你好"), ("assistant", "你好呀")))
        def respond(args, folder, prompt):
            self.assertEqual(args[-1], "-")
            self.assertIn("主人: 你好\n柚柚: 你好呀\n主人: 那你呢？", prompt)
            self.assertEqual(prompt.count("那你呢？"), 1)
            Path(folder, "reply.txt").write_text("柚柚很好～", encoding="utf8")
        with patch.object(provider, "_run", side_effect=respond):
            self.assertEqual(provider.generate_reply(event, YOUYOU), "柚柚很好～")


class MemoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.memory = self.root / "data/memory"

    def test_text_and_composite(self):
        first = MarkdownFileMemorySource(self.root / "first.txt", "来源一")
        second = MarkdownFileMemorySource(self.root / "second.md", "来源二")
        self.assertFalse(first.sync()[0])
        self.assertEqual(first.load_context(), "")
        first.path.write_text("花" * 2500, encoding="utf-8-sig")
        second.path.write_text("喜欢紫色", encoding="utf8")
        self.assertEqual(first.load_context(3), "花花花")
        self.assertIn("2500", first.sync()[1])
        combined = CompositeMemorySource([first, second], "组合")
        ok, details = combined.sync()
        self.assertTrue(ok)
        self.assertIn("来源二", details)
        self.assertIn("喜欢紫色", combined.load_context(50))
        for size in (0, 1, 2, 3, 30, 2400):
            self.assertLessEqual(len(combined.load_context(size)), size)
        second.path.write_bytes(bytes([255]))
        self.assertFalse(second.sync()[0])
        self.assertEqual(second.load_context(), "")

    def test_codex_read_only(self):
        home = self.root / "mock codex #1"
        home.mkdir()
        source = CodexLocalMemorySource(home, self.memory / "youyou_codex_local.md")
        self.assertFalse(source.sync()[0])
        self.assertEqual(list(home.iterdir()), [])
        (home / "AGENTS.md").write_text("请使用中文", encoding="utf8")
        db = home / "memories_1.sqlite"
        conn = sqlite3.connect(db)
        try:
            conn.execute("CREATE TABLE stage1_outputs(thread_id TEXT, raw_memory TEXT, "
                         "rollout_summary TEXT, source_updated_at INTEGER)")
            conn.executemany("INSERT INTO stage1_outputs VALUES (?, ?, ?, ?)", [
                ("id1", "记忆一", "摘要一", 1), ("id2", "  ", None, 2),
                ("id3", "记忆三", "", 3)])
            conn.commit()
        finally:
            conn.close()
        original = db.read_bytes()
        self.assertTrue(source.sync()[0])
        self.assertEqual(db.read_bytes(), original)
        snapshot = source.load_context()
        self.assertIn("请使用中文", snapshot)
        self.assertIn("摘要一", snapshot)
        self.assertNotIn("id2", snapshot)
        self.assertLess(snapshot.index("记忆三"), snapshot.index("记忆一"))
        self.assertEqual(source.load_context(8), snapshot[:8].rstrip())
        db.write_bytes(b"invalid sqlite")
        self.assertTrue(source.sync()[0])
        self.assertIn("请使用中文", source.load_context())

    def test_import_and_registry(self):
        path = import_cloud_memory_text("youyou", "  你好  \r\n柚柚  ", self.memory)
        self.assertEqual(path, self.memory / "youyou_cloud.md")
        text = path.read_text(encoding="utf8")
        self.assertRegex(text, r"^# 云端记忆 · \d{4}-\d{2}-\d{2}")
        self.assertTrue(text.endswith("你好\n柚柚\n"))
        for invalid in (" ", "\x00"):
            with self.assertRaises(ValueError):
                import_cloud_memory_text("youyou", invalid, self.memory)
        self.assertEqual(path.read_text(encoding="utf8"), text)
        with self.assertRaises(ValueError):
            import_cloud_memory_text("../outside", "x", self.memory)
        export = self.root / "export.txt"
        export.write_text("新的偏好", encoding="utf-8-sig")
        import_cloud_memory_file("youyou", export, self.memory)
        (self.memory / "youyou_notes.md").write_text("桌宠备注", encoding="utf8")
        settings = Settings(antigravity_memory_path="export.txt")
        source = build_memory_source(YOUYOU, settings, self.root)
        self.assertIn("新的偏好", source.load_context())
        self.assertIn("桌宠备注", source.load_context())
        self.assertIn("新的偏好", source_for_id("neon_cat", settings, self.root).load_context())
        claude_source = source_for_id("claude", settings, self.root)
        self.assertIsInstance(claude_source, CompositeMemorySource)
        self.assertTrue(any(getattr(s, "path", None) == self.memory / "claude_cloud.md" for s in claude_source.sources))

    def test_memory_prompts(self):
        provider = CodexCLIProvider(sys.executable)
        for kind, marker in (("chat", "主人: 你好"), ("head_pat", "事件：")):
            event = InteractionEvent(kind, "你好", memory_context="喜欢喝茶")
            def respond(args, folder, prompt):
                self.assertIn("背景记忆：\n喜欢喝茶", prompt)
                self.assertLess(prompt.index("背景记忆："), prompt.index(marker))
                self.assertNotIn("喜欢喝茶", " ".join(args))
                Path(folder, "reply.txt").write_text("好呀", encoding="utf8")
            with patch.object(provider, "_run", side_effect=respond):
                self.assertEqual(provider.generate_reply(event, YOUYOU), "好呀")


    def test_cli_sync_and_import(self):
        # Run the standalone commands with both the application and home isolated.
        script = self.root / "scripts/sync_memory.py"
        script.parent.mkdir()
        shutil.copyfile(ROOT / "scripts/sync_memory.py", script)
        shutil.copytree(ROOT / "src/desktop_pet", self.root / "src/desktop_pet",
                        ignore=shutil.ignore_patterns("__pycache__"))
        Settings().save(self.root / "config/settings.json")
        home = self.root / ".codex"
        home.mkdir()
        (home / "AGENTS.md").write_text("测试快照", encoding="utf8")
        export = self.root / "cloud memory.md"
        export.write_text("测试导入", encoding="utf8")
        env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root))
        for args in ([], ["--character", "youyou", "--import-file", str(export)]):
            result = subprocess.run([sys.executable, str(script), *args], cwd=self.root,
                                    env=env, capture_output=True, encoding="utf8", timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
        context = build_memory_source(YOUYOU, Settings(), self.root).load_context()
        self.assertIn("测试快照", context)
        self.assertIn("测试导入", context)


class CompanionTests(unittest.TestCase):
    def test_state_and_levels(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state = CompanionState.load("youyou", root)
            for kind in ("pat", "poke", "chat", "pat"):
                state.record(kind)
            state.save("youyou", root)
            saved = CompanionState.load("youyou", root)
            self.assertEqual(saved, state)
            self.assertEqual((saved.pat_count, saved.poke_count, saved.chat_count), (2, 1, 1))
            self.assertEqual(saved.affinity_points, 8)
            self.assertEqual(CompanionState.load("neon_cat", root).affinity_points, 0)
            for points, level in [(0, "Lv.1 初见"), (19, "Lv.1 初见"), (20, "Lv.2 熟络"),
                                  (59, "Lv.2 熟络"), (60, "Lv.3 贴贴"), (149, "Lv.3 贴贴"),
                                  (150, "Lv.4 专属羁绊")]:
                saved.affinity_points = points
                self.assertEqual(saved.affinity_level, level)

    def test_startup_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "a pet"
            root.mkdir()
            launcher = root / "start_pet.bat"
            launcher.write_bytes(b"@echo off")
            startup = root / "test startup"
            path = set_auto_start(True, root, startup)
            self.assertEqual(path, startup / "YouyouPet.bat")
            self.assertIn(f'"{launcher}"', path.read_text(encoding="utf8"))
            set_auto_start(False, root, startup)
            self.assertFalse(path.exists())
            path.write_bytes(b"other launcher")
            with self.assertRaises(FileExistsError):
                set_auto_start(False, root, startup)
            self.assertEqual(path.read_bytes(), b"other launcher")

    def test_prefetch_serial_refill_and_shutdown(self):
        ready = threading.Event()
        blocked = threading.Event()
        closed = threading.Event()
        calls = []

        class Dummy(AIProvider):
            def generate_reply(self, event, character):
                calls.append(event)
                n = len(calls)
                if n == 4:
                    blocked.set()
                    closed.wait(3)
                return f"reply {n}"

            def close(self):
                closed.set()

        def completed():
            if len(calls) == 3:
                ready.set()

        pool = PrefetchPool(Dummy(), YOUYOU, lambda: "紫色", on_reply=completed)
        self.addCleanup(pool.close)
        self.assertTrue(ready.wait(2))
        self.assertEqual(len(pool), 3)
        self.assertEqual(pool.pop(), "reply 1")
        self.assertTrue(blocked.wait(2))
        start = time.monotonic()
        self.assertEqual(pool.pop(), "reply 2")
        self.assertLess(time.monotonic() - start, 0.15)
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(e.type == "head_pat" and e.memory_context == "紫色" for e in calls))
        pool.close()
        self.assertTrue(closed.is_set())
        self.assertFalse(pool._thread.is_alive())
        self.assertIsNone(pool.pop())


class SyncBridgeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "memory"

    def test_changelog_and_sources(self):
        log = append_changelog("youyou", "测试", "偏好\n更新", self.folder)
        append_note("youyou", "喜欢热茶", self.folder)
        import_cloud_memory_text("youyou", "喜欢蓝莓", self.folder)
        text = log.read_text(encoding="utf8")
        self.assertRegex(text, r"^- 时间：\d{4}-\d\d-\d\d \d\d:\d\d\n  来源：测试\n  修改：偏好 更新")
        self.assertEqual(text.count("- 时间："), 3)
        self.assertIn("来源：桌宠柚柚", text)
        self.assertIn("来源：云端导入", text)
        self.assertIn("修改：喜欢热茶", text)

    def test_isolated_export(self):
        self.folder.mkdir()
        for name, text in [("youyou_cloud", "云端事实"), ("youyou_notes", "本地偏好"),
                           ("youyou_codex_local", "本地快照"), ("neon_cat_notes", "其他角色"),
                           ("antigravity", "外部资料"), ("youyou_extra", "不相关内容")]:
            (self.folder / f"{name}.md").write_text(text, encoding="utf8")
        for i in range(22):
            append_changelog("youyou", "测试", f"变更编号 {i:02d}", self.folder)
        bundle = export_sync_bundle("youyou", self.folder)
        for text in ("柚柚", "合并", "去重", "Markdown", "云端事实", "本地偏好",
                     "本地快照", "变更编号 21"):
            self.assertIn(text, bundle)
        for text in ("变更编号 00", "其他角色", "外部资料", "不相关内容"):
            self.assertNotIn(text, bundle)
        with self.assertRaises(ValueError):
            export_sync_bundle("../youyou", self.folder)
        with self.assertRaises(ValueError):
            import_merged_memory("youyou", bundle, self.folder)

    def test_merged_backups(self):
        path, first = import_merged_memory("youyou", "# 初版", self.folder)
        self.assertIsNone(first)
        original = path.read_bytes()
        _, backup = import_merged_memory("youyou", "# 第二版", self.folder)
        self.assertEqual(backup.parent, self.folder / "backups")
        self.assertRegex(backup.name, r"^youyou_cloud_\d{8}_\d{6}\.md$")
        _, another = import_merged_memory("youyou", "# 第三版", self.folder)
        self.assertNotEqual(backup, another)
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(another.read_text(encoding="utf8").strip(), "# 第二版")
        with self.assertRaises(ValueError):
            import_merged_memory("youyou", "  ", self.folder)
        self.assertEqual(path.read_text(encoding="utf8").strip(), "# 第三版")
        log = (self.folder / "youyou_changelog.md").read_text(encoding="utf8")
        self.assertEqual(log.count("来源：云端合并回填"), 3)
        with patch("desktop_pet.memory.sync_bridge._backup", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                import_merged_memory("youyou", "写入失败", self.folder)
        self.assertEqual(path.read_text(encoding="utf8").strip(), "# 第三版")
        with patch("desktop_pet.memory.sync_bridge.append_changelog", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                import_merged_memory("youyou", "日志写入失败", self.folder)
            with self.assertRaises(PermissionError):
                append_note("youyou", "不完整的写入", self.folder)
        self.assertEqual(path.read_text(encoding="utf8").strip(), "# 第三版")
        self.assertFalse((self.folder / "youyou_notes.md").exists())

    def test_distill_prompt_and_notes(self):
        provider = CodexCLIProvider(sys.executable)
        event = InteractionEvent("distill_memory", history=(("user", "我喜欢雨天"),
                                                            ("assistant", "知道啦")),
                                 memory_context="不要传入已有记忆")

        def respond(args, folder, prompt):
            self.assertEqual(args[-1], "-")
            self.assertIn("主人: 我喜欢雨天", prompt)
            self.assertIn("柚柚: 知道啦", prompt)
            self.assertIn("无", prompt)
            self.assertNotIn(event.memory_context, prompt)
            Path(folder, "reply.txt").write_text("- 喜欢雨天\n* 偏爱蓝色\n- 喜欢雨天", encoding="utf8")

        with patch.object(provider, "_run", side_effect=respond):
            reply = provider.generate_reply(event, YOUYOU)
        for empty in ("", "无", "- 无。"):
            self.assertEqual(save_distilled_memory("youyou", empty, self.folder), 0)
        self.assertFalse(self.folder.exists())
        self.assertEqual(save_distilled_memory("youyou", reply, self.folder), 2)
        self.assertEqual(save_distilled_memory("youyou", reply, self.folder), 0)
        notes = (self.folder / "youyou_notes.md").read_text(encoding="utf8")
        self.assertEqual(notes, "- 喜欢雨天\n- 偏爱蓝色\n")
        log = (self.folder / "youyou_changelog.md").read_text(encoding="utf8")
        self.assertEqual(log.count("来源：聊天提炼"), 1)


class AvatarTests(unittest.TestCase):
    def test_tags_and_inference(self):
        for emotion in Emotion:
            self.assertEqual(parse_emotion(f" [ {emotion.value.upper()} ]  嘿嘿～ "),
                             (emotion, "嘿嘿～"))
        for phrase, expected in [("躲起来啦", Emotion.SHY), ("开心", Emotion.HAPPY),
                                 ("贴贴", Emotion.CLINGY), ("蹭蹭", Emotion.CLINGY),
                                 ("抱抱", Emotion.HUG), ("好困呀", Emotion.SLEEPY),
                                 ("[其他]你好", Emotion.IDLE), ("", Emotion.IDLE)]:
            self.assertEqual(parse_emotion(phrase), (expected, phrase))
        self.assertEqual(parse_emotion("[shy][happy] 好呀"), (Emotion.SHY, "好呀"))
        for kind in ("chat", "head_pat"):
            prompt = build_prompt(InteractionEvent(kind, "你好"), YOUYOU)
            for tag in ("happy", "shy", "clingy", "hug", "idle"):
                self.assertIn(f"[{tag}]", prompt)
        self.assertNotIn("[happy]", build_prompt(InteractionEvent("distill_memory"), YOUYOU))

    def test_action_lookup(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = ActionLibrary(Path(folder) / "youyou")
            self.assertTrue(lib.directory.is_dir())
            self.assertIsNone(lib.path_for(Emotion.SHY))
            for ext in (".png", ".apng", ".gif", ".webp"):
                path = lib.directory / ("shy" + ext)
                path.touch()
                self.assertEqual(lib.path_for(Emotion.SHY), path)
            self.assertIsNone(lib.path_for(Emotion.IDLE))

    def test_web_descriptors_and_bridge(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for cls, filename in [(IkiRenderer, "pet.iki"), (Live2DRenderer, "pet.model3.json")]:
                commands = []
                stage = cls(root, commands.append)
                self.assertIsNone(stage.available_model_path())
                path = root / stage.kind.value / filename
                path.parent.mkdir()
                path.touch()
                self.assertEqual(stage.available_model_path(), path)
                stage.set_emotion(Emotion.HUG)
                stage.set_gaze(7, -4)
                stage.trigger_motion("nuzzle")
                self.assertIn("window.petBridge", stage.html_template)
                self.assertIn("hug", commands[0])
                self.assertIn("[1.0, -1.0]", commands[1])
                self.assertIn("nuzzle", commands[2])

    def test_renderer_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"locked": true}', encoding="utf8")
            settings = Settings.load(path)
            self.assertTrue(settings.gaze_tracking)
            self.assertEqual(settings.renderer_mode, "portrait_25d")
            settings.gaze_tracking = False
            settings.renderer_mode = "live2d"
            settings.save()
            self.assertEqual(Settings.load(path), settings)

    def test_pendulum_settles(self):
        rig = PortraitRenderer(Path("portrait.png"))
        for _ in range(18):
            rig.drag_velocity(2400)
            rig.advance(1 / 30)
            self.assertLessEqual(abs(rig.swing), 10)
        self.assertGreater(rig.swing, 5)
        rig.release()
        angles = []
        for _ in range(75):
            rig.advance(1 / 30)
            angles.append(rig.swing)
        self.assertLess(min(angles), 0)
        self.assertAlmostEqual(rig.swing, 0.0, places=2)


class OfflineModeTests(unittest.TestCase):
    def test_offline_detection_and_presets(self):
        from desktop_pet.offline import (
            PatReplyCache, is_offline_mode, offline_chat_reply,
            pick_pat_reply, pick_zone_reply,
        )
        from desktop_pet.zones import TouchZone

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            self.assertTrue(is_offline_mode(Settings(active_provider="offline"), root))
            self.assertTrue(is_offline_mode(Settings(active_provider="codex_cli", codex_path="missing.exe"), root))
            exe = root / "codex.exe"
            exe.touch()
            self.assertFalse(is_offline_mode(Settings(active_provider="codex_cli", codex_path="codex.exe"), root))

            # Disk-backed pat reply cache survives reloads
            cache = PatReplyCache("chatgpt", root)
            cache.push("[happy] 缓存台词一")
            cache.push("[clingy] 缓存台词二")
            reloaded = PatReplyCache("chatgpt", root)
            self.assertEqual(len(reloaded), 2)
            self.assertEqual(reloaded.pop(), "[happy] 缓存台词一")
            self.assertEqual(PatReplyCache("chatgpt", root).pop(), "[clingy] 缓存台词二")
            self.assertIsNone(PatReplyCache("chatgpt", root).pop())

            # Tiered pat & zone replies + keyword chat
            state = CompanionState(pat_count=12, affinity_points=80)
            pat1 = pick_pat_reply("ChatGPT", state)
            pat2 = pick_pat_reply("ChatGPT", state, last_reply=pat1)
            self.assertNotEqual(pat1, pat2)
            zone_reply = pick_zone_reply(TouchZone.CHEEK, "ChatGPT", state, ("基础回复",))
            self.assertTrue(zone_reply)
            chat_reply = offline_chat_reply("好感度现在多少呀？", "ChatGPT", state)
            self.assertIn("Lv.3 贴贴", chat_reply)
            self.assertIn("12", chat_reply)
