"""Local installation checks. Never launch a provider or transmit credentials."""
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image

from .ai.codex_cli_provider import locate_codex
from .characters.models import CharacterProfile
from .characters.presets import PRESETS, DEFAULT
from .settings import ROOT, Settings


@dataclass(frozen=True)
class Check:
    key: str
    label: str
    level: str
    message: str
    tab: str

    @property
    def critical(self) -> bool:
        return self.level == "error"


def artwork_path(settings: Settings, character: CharacterProfile, root: Path = ROOT) -> Path:
    return settings.directory("art_dir", root) / character.art_path.name


def codex_status(settings: Settings, root: Path = ROOT) -> Path | None:
    try:
        return locate_codex(settings.codex_executable(root))
    except (OSError, ValueError, RuntimeError):
        return None


def check_environment(settings: Settings, character: CharacterProfile | None = None,
                      root: Path = ROOT) -> list[Check]:
    character = character or PRESETS.get(settings.active_character) or DEFAULT
    results = []
    try:
        with Image.open(artwork_path(settings, character, root)) as image:
            image.verify()
    except (OSError, ValueError, SyntaxError, RuntimeError, Image.DecompressionBombError):
        results.append(Check("art", "立绘原图", "error",
                             f"请选择包含 {character.art_path.name} 的素材目录。", "paths"))
    else:
        results.append(Check("art", "立绘原图", "ok", f"可以读取 {character.art_path.name}。", "paths"))

    try:
        dist = settings.directory("live2d_dist_dir", root)
        installed = ((dist / "index.html").is_file()
                     and (dist / "characters" / (character.live2d_id or character.id) / "rig.json").is_file())
    except (OSError, ValueError, RuntimeError):
        installed = False
    if installed:
        results.append(Check("live2d", "Live2D 离线渲染引擎", "ok", "已找到网页入口和角色模型。", "paths"))
    else:
        level = "error" if settings.renderer_mode == "live2d" else "warning"
        results.append(Check("live2d", "Live2D 离线渲染引擎", level,
                             "请选择含 index.html 和角色 rig.json 的 dist 文件夹。", "paths"))

    if settings.active_provider == "codex_cli":
        if codex_status(settings, root):
            results.append(Check("ai", "AI 后端", "ok", "已找到 Codex 程序，请确保本机已登录。", "ai"))
        else:
            results.append(Check("ai", "AI 后端", "error",
                                 "未找到 codex.exe。请自动检测或浏览选择程序。", "ai"))
    else:
        complete = all(v.strip() for v in (settings.api_base_url, settings.api_key, settings.api_model))
        results.append(Check("ai", "AI 后端", "warning" if complete else "error",
                             ("API 配置已填写。" if complete else "API 配置未填全。")
                             + "接口尚未启用，可切回 Codex。", "ai"))

    for key, label in (("history_dir", "聊天记录"), ("memory_dir", "长期记忆"), ("state_dir", "陪伴状态")):
        try:
            folder = settings.directory(key, root)
            folder.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=folder) as probe:
                probe.write(b"ok")
                probe.seek(0)
                if probe.read() != b"ok":
                    raise OSError
        except (OSError, ValueError, RuntimeError):
            results.append(Check(key, label, "error", "读写失败，请选择有写入权限的文件夹。", "paths"))
        else:
            results.append(Check(key, label, "ok", "目录可以读写。", "paths"))
    if settings.antigravity_memory_path.strip():
        try:
            path = settings.resolve_path(settings.antigravity_memory_path, "", root)
            with path.open("rb") as file:
                file.read(1)
        except (OSError, ValueError, RuntimeError):
            results.append(Check("external", "外部共享记忆", "warning", "文件不可读，可重新选择或清空。", "paths"))
        else:
            results.append(Check("external", "外部共享记忆", "ok", "文件可以读取。", "paths"))
    return results
