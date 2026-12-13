"""Pack and loopback transport tests that do not launch Chromium."""
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from desktop_pet.emotion import Emotion
from desktop_pet.renderers.web_stage import Live2DRenderer


class Live2DTests(unittest.TestCase):
    def test_chatgpt_dragon_pack(self):
        studio = ROOT / "vendor/langcore-live2d-studio"
        pack = json.loads((studio / "src/characters/chatgpt/pack.json").read_text("utf8"))
        self.assertEqual(pack["id"], "chatgpt")
        self.assertEqual(pack["assetBase"], "./characters/chatgpt")
        self.assertTrue(all(copy["name"] == "ChatGPT" for copy in pack["i18n"].values()))
        public = studio / "public"
        rig = json.loads((public / pack["assetBase"] / "rig.json").read_text("utf8"))
        original = json.loads((public / "characters/youyou/rig.json").read_text("utf8"))
        self.assertEqual(rig["modelName"], "ChatGPT")
        self.assertEqual(len(rig["parts"]), 42)
        self.assertNotRegex(json.dumps([pack, rig], ensure_ascii=False).lower(), "柚柚|youyou")
        for part in original["parts"]:
            path = f"./characters/chatgpt/parts/{part['id']}.png"
            self.assertEqual((public / path).read_bytes(), (public / part["src"]).read_bytes())
            part["src"] = path
        original["modelName"] = "ChatGPT"
        self.assertEqual(rig, original)

    def test_youyou_pack(self):
        studio = ROOT / "vendor/langcore-live2d-studio"
        pack = json.loads((studio / "src/characters/youyou/pack.json").read_text("utf8"))
        base = studio / "public" / pack["assetBase"]
        rig = json.loads((base / pack["rig"]).read_text("utf8"))
        self.assertEqual(pack["id"], "youyou")
        self.assertTrue((base / "LICENSE.md").is_file())
        self.assertTrue((base / "avatar.png").is_file())
        self.assertEqual((rig["schema"], rig["canvasWidth"], rig["canvasHeight"]), (2, 864, 1152))
        self.assertIs(rig["bust"], False)
        parts = {p["id"]: p for p in rig["parts"]}
        required = {"dragon_tail", "dragon_wings", "back_hair", "body_inner", "face_base",
                    "hair_bangs", "nose", "mouth_closed", "mouth_pout", "mouth_lip_open",
                    "mouth_cavity", "mouth_teeth", "mouth_tongue"}
        for side in ("R", "L"):
            required.update(f"{item}_{side}" for item in ("arm", "ear", "head_fin", "hair_side", "brow"))
            prefix = f"eye_{side}_"
            required.update(prefix + item for item in ("sclera", "iris", "highlight_main",
                            "highlight_sub", "lashes_upper", "lashes_lower", "crease", "closed", "starry"))
            for item in ("iris", "highlight_main", "highlight_sub", "starry"):
                self.assertEqual(parts[prefix + item]["clipBy"], prefix + "sclera")
        self.assertFalse(required.difference(parts))
        self.assertEqual(len(parts), len(rig["parts"]))
        for i, part in enumerate(rig["parts"]):
            with self.subTest(part=part["id"]):
                self.assertEqual(part["zIndex"], i)
                b = part["bounds"]
                with Image.open(studio / "public" / part["src"]) as image:
                    self.assertEqual(image.size, (b["w"], b["h"]))
                    self.assertIsNotNone(image.getchannel("A").getbbox())
                    if part["id"].endswith("_iris"):
                        # The jelly highlights must float above an opaque iris.
                        for suffix in ("main", "sub"):
                            spot = parts[part["id"].replace("iris", "highlight_" + suffix)]["bounds"]
                            x = spot["x"] + spot["w"] // 2 - b["x"]
                            y = spot["y"] + spot["h"] // 2 - b["y"]
                            self.assertEqual(image.getpixel((x, y))[3], 255)

    def test_studio_server_and_bridge(self):
        commands = []
        stage = Live2DRenderer(ROOT / "Character_art/youyou", commands.append)
        if stage.studio_rig() is None:
            self.skipTest("Build Studio to exercise its dist bundle")
        self.addCleanup(stage.close)
        url = urlsplit(stage.start_server())
        self.assertEqual(url.hostname, "127.0.0.1")
        self.assertEqual(url.query, "char=youyou&embedPet=1")
        for path in ("/?" + url.query, "/characters/youyou/rig.json", "/characters/youyou/parts/nose.png"):
            with self.subTest(path=path):
                connection = HTTPConnection(url.hostname, url.port, timeout=4)
                try:
                    connection.request("GET", path)
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertTrue(response.read())
                finally:
                    connection.close()
        stage.set_emotion(Emotion.SHY)
        stage.set_gaze(-2, 3)
        stage.trigger_motion("dodge")
        stage.set_speaking(True)
        stage.set_speaking(False)
        self.assertEqual(commands, [
            'window.petBridge.setEmotion(...["shy"]);',
            'window.petBridge.setGaze(...[-1.0, 1.0]);',
            'window.petBridge.triggerMotion(...["dodge"]);',
            'window.petBridge.setSpeaking(...[true]);',
            'window.petBridge.setSpeaking(...[false]);',
        ])
        stage.close()
        self.assertIsNone(stage.server)

    def test_unavailable_studio(self):
        with tempfile.TemporaryDirectory() as folder:
            stage = Live2DRenderer(Path(folder) / "Character_art/youyou")
            self.assertFalse(stage.supported())
        with patch("desktop_pet.renderers.web_stage.QWebEngineView", None):
            self.assertFalse(Live2DRenderer(ROOT / "Character_art/youyou").supported())
