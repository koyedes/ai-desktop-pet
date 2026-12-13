import logging
from hashlib import sha256
from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication

from .ai.registry import create_provider
from .characters.presets import resolve_character
from .characters.models import CharacterProfile
from .health import artwork_path, check_environment
from .image_utils import ensure_cutout
from .settings import ROOT, Settings
from .ui.pet_window import PetWindow


def prepare_portrait(settings: Settings, character: CharacterProfile, root: Path = ROOT) -> Path | None:
    source = artwork_path(settings, character, root)
    suffix = ""
    if source != root / character.art_path:
        # Switching to an older image with the same name must invalidate the cache.
        suffix = "_" + sha256(str(source).encode()).hexdigest()[:12]
    cache = settings.resolve_path("", "assets/processed", root) / f"{source.stem}{suffix}_cutout.png"
    try:
        return ensure_cutout(source, cache)
    except (OSError, ValueError, SyntaxError):
        logging.warning("Portrait unavailable, using cached image or repair icon")
        return cache if cache.is_file() else None


def launch_pet(settings: Settings, root: Path = ROOT) -> PetWindow:
    character = resolve_character(settings.active_character, settings.custom_characters)
    if character is None:
        raise ValueError(f"Unavailable character: {settings.active_character}")
    settings.active_provider = settings.active_provider or character.default_provider
    needs_setup = not settings.setup_completed and any(
        check.critical for check in check_environment(settings, character, root))
    cutout = prepare_portrait(settings, character, root)
    pet = PetWindow(settings, character, create_provider(settings, character, root), cutout, root=root)
    pet.show()
    if needs_setup:
        pet.config_center.open_tab("health")
    return pet


def main() -> int:
    try:
        logging.basicConfig(filename=ROOT / "desktop_pet.log", encoding="utf-8",
                            level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    settings = Settings.load()
    profile = resolve_character(settings.active_character, settings.custom_characters)
    app.setApplicationName(settings.display_name or (profile.display_name if profile else "DesktopPet"))
    smoke = "--smoke-test" in sys.argv
    if smoke:
        settings.prefetch_pat_replies = False
    pet = launch_pet(settings)
    if smoke:
        from PySide6.QtCore import QTimer
        from .renderers.web_stage import Live2DRenderer

        def finish():
            stage = pet.renderer
            live = isinstance(stage, Live2DRenderer) and stage.ready
            ok = pet.isVisible() and not pet.art.isNull() and (live or "--require-live2d" not in sys.argv)
            logging.info("Smoke check visible=%s live2d=%s ok=%s", pet.isVisible(), live, ok)
            pet.close()
            app.exit(0 if ok else 2)

        QTimer.singleShot(6000 if isinstance(pet.renderer, Live2DRenderer) else 800, finish)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
