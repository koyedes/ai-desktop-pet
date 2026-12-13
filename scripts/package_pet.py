"""Build a clean Youyou Windows folder without reading the user's settings or data."""
from dataclasses import asdict
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from desktop_pet.settings import Settings

STUDIO = ROOT / "vendor/langcore-live2d-studio"
PREFIX = "Youyou-V5"


def build() -> Path:
    dist = STUDIO / "dist"
    pack = dist / "characters/youyou"
    rig = json.loads((pack / "rig.json").read_text("utf8"))
    if not list((dist / "assets").glob("embedPet-*.js")):
        raise FileNotFoundError("Build Studio with the pet bridge first.")
    files = {ROOT / name for name in (
        "README.md", "run.py", "start_pet.bat", "requirements.txt", "config/start_help.txt",
        "config/install_prompt.txt", "Character_art/youyou_chatGPT.png",
        "scripts/package_pet.py", "scripts/sync_memory.py", "scripts/video_to_action.py",
    )}
    files.update((ROOT / "src/desktop_pet").rglob("*.py"))
    files.update((ROOT / "tests").glob("test_*.py"))
    actions = ROOT / "Character_art/youyou/actions"
    for name in ("README.md", "idle.webp", "happy.webp", "shy.webp", "hug.webp", "clingy.webp", "sleepy.webp"):
        if (actions / name).is_file():
            files.add(actions / name)
    # Ship the current embed bundle with its build sources and notices.
    files.update(STUDIO / name for name in (
        "LICENSE", "docs/ASSETS_LICENSE.md", "public/characters/CREDITS.md",
        "index.html", "package.json", "package-lock.json", "tsconfig.json",
        "config/vite.config.ts", "dist/index.html", "dist/manifest.webmanifest",
        "dist/icon-192.png", "dist/icon-512.png", "dist/apple-touch-icon.png",
    ))
    for folder in ("src", "server", "scripts"):
        for path in (STUDIO / folder).rglob("*"):
            if path.suffix in {".ts", ".tsx", ".mts", ".mjs", ".json", ".css", ".md", ".txt", ".py", ".glsl"}:
                files.add(path)
    for extension in ("js", "css"):
        files.update((dist / "assets").glob(f"*.{extension}"))
    for relative in ["rig.json", "avatar.png", "LICENSE.md", *[f"parts/{part['id']}.png" for part in rig["parts"]]]:
        source = STUDIO / "public/characters/youyou" / relative
        if source.read_bytes() != (pack / relative).read_bytes():
            raise ValueError(f"Stale Studio build for {relative}. Rebuild before packaging.")
        files.update([source, pack / relative])

    release = ROOT / "release"
    release.mkdir(exist_ok=True)
    target = release / f"{PREFIX}.zip"
    defaults = asdict(Settings.factory_defaults())
    defaults.pop("_path")
    with NamedTemporaryFile(dir=release, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        with ZipFile(staging, "w", ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(files):
                relative = path.relative_to(ROOT)
                if not path.resolve().is_relative_to(ROOT) or ".." in relative.parts:
                    raise ValueError(f"Unexpected file outside installation: {relative}")
                archive.write(path, f"{PREFIX}/{relative.as_posix()}")
            archive.writestr(f"{PREFIX}/config/settings.json",
                             json.dumps(defaults, ensure_ascii=False, indent=2) + "\n")
            archive.writestr(f"{PREFIX}/vendor/langcore-live2d-studio/CHANGES.txt",
                             "2026-12-13  Added the Youyou pack, recipe and transparent embedPet bridge.\n"
                             "Studio runtime source and build scripts are included under AGPL-3.0-only.\n"
                             "Only the Youyou character assets are included with this desktop edition.\n")
        with ZipFile(staging) as check:
            if bad := check.testzip():
                raise ValueError(f"Invalid archive member: {bad}")
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    print(build())
