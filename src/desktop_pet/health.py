"""Local installation checks. Never launch a provider or transmit credentials."""
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image

from .ai.codex_cli_provider import locate_codex
from .characters.models import CharacterProfile
from .characters.presets import PRESETS, DEFAULT
from .i18n import normalize_lang, tr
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
    lang = normalize_lang(settings.language)
    results = []
    try:
        with Image.open(artwork_path(settings, character, root)) as image:
            image.verify()
    except (OSError, ValueError, SyntaxError, RuntimeError, Image.DecompressionBombError):
        results.append(Check("art", tr("health.art.label", lang), "error",
                             tr("health.art.err", lang, name=character.art_path.name), "paths"))
    else:
        results.append(Check("art", tr("health.art.label", lang), "ok",
                             tr("health.art.ok", lang, name=character.art_path.name), "paths"))

    try:
        dist = settings.directory("live2d_dist_dir", root)
        installed = ((dist / "index.html").is_file()
                     and (dist / "characters" / (character.live2d_id or character.id) / "rig.json").is_file())
    except (OSError, ValueError, RuntimeError):
        installed = False
    if installed:
        results.append(Check("live2d", tr("health.live2d.label", lang), "ok",
                             tr("health.live2d.ok", lang), "paths"))
    else:
        level = "error" if settings.renderer_mode == "live2d" else "warning"
        results.append(Check("live2d", tr("health.live2d.label", lang), level,
                             tr("health.live2d.err", lang), "paths"))

    if settings.active_provider == "offline":
        results.append(Check("ai", tr("health.ai.label", lang), "ok",
                             tr("health.ai.offline", lang), "ai"))
    elif settings.active_provider == "codex_cli":
        if codex_status(settings, root):
            results.append(Check("ai", tr("health.ai.label", lang), "ok",
                                 tr("health.ai.codex_ok", lang), "ai"))
        else:
            results.append(Check("ai", tr("health.ai.label", lang), "warning",
                                 tr("health.ai.codex_warn", lang), "ai"))
    else:
        complete = all(v.strip() for v in (settings.api_base_url, settings.api_key, settings.api_model))
        filled = tr("health.ai.api_filled" if complete else "health.ai.api_empty", lang)
        results.append(Check("ai", tr("health.ai.label", lang), "warning",
                             tr("health.ai.api_warn", lang, filled=filled), "ai"))

    for key in ("history_dir", "memory_dir", "state_dir"):
        label = tr(f"health.{key}.label", lang)
        try:
            folder = settings.directory(key, root)
            folder.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=folder) as probe:
                probe.write(b"ok")
                probe.seek(0)
                if probe.read() != b"ok":
                    raise OSError
        except (OSError, ValueError, RuntimeError):
            results.append(Check(key, label, "error", tr("health.dir.err", lang), "paths"))
        else:
            results.append(Check(key, label, "ok", tr("health.dir.ok", lang), "paths"))
    if settings.antigravity_memory_path.strip():
        try:
            path = settings.resolve_path(settings.antigravity_memory_path, "", root)
            with path.open("rb") as file:
                file.read(1)
        except (OSError, ValueError, RuntimeError):
            results.append(Check("external", tr("health.external.label", lang), "warning",
                                 tr("health.external.err", lang), "paths"))
        else:
            results.append(Check("external", tr("health.external.label", lang), "ok",
                                 tr("health.external.ok", lang), "paths"))
    return results
