"""Build DesktopPet with the ChatGPT artwork and a fresh configuration."""
from hashlib import sha256
import json
import marshal
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"
WORK = ROOT / "build/pyinstaller"
STUDIO = ROOT / "vendor/langcore-live2d-studio"
NAME = "DesktopPet-Win64"
sys.path.insert(0, str(ROOT / "src"))
from desktop_pet.characters.presets import CHATGPT
from desktop_pet.settings import Settings

PACK = Path("characters") / CHATGPT.live2d_id
MODEL = Path(Settings.live2d_dist_dir) / PACK
SOURCE = STUDIO / "public/characters/youyou"
PORTRAIT = ROOT / "assets/processed/youyou_chatGPT_cutout.png"


def freeze() -> Path:
    WORK.mkdir(parents=True, exist_ok=True)
    RELEASE.mkdir(exist_ok=True)
    output = RELEASE / "DesktopPet"
    if output.exists():
        raise FileExistsError(f"Move previous PyInstaller output before building: {output}")
    args = [
        sys.executable, "-m", "PyInstaller", "--onedir", "--noconsole",
        "--clean", "--noconfirm", "--name", "DesktopPet", "--noupx",
        "--distpath", str(RELEASE), "--workpath", str(WORK), "--specpath", str(WORK),
        "--paths", str(ROOT / "src"), "--collect-submodules", "desktop_pet",
    ]
    for module in ("PySide6", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineCore", "PIL", "httpx"):
        args.extend(["--hidden-import", module])
    for module in ("desktop_pet.characters.workspace", "tests", "blender_build", "opencv", "cv2", "numpy"):
        args.extend(["--exclude-module", module])
    subprocess.run([*args, str(ROOT / "run.py")], cwd=ROOT, check=True)
    return output


def branded_rig() -> dict:
    rig = json.loads((SOURCE / "rig.json").read_text("utf8"))
    parts = rig["parts"]
    if rig["schema"] != 2 or len(parts) != 42 or len({p["id"] for p in parts}) != 42:
        raise ValueError("Expected the 42-part schema 2 dragon rig")
    rig["modelName"] = CHATGPT.display_name
    for part in parts:
        filename = part["id"] + ".png"
        if not re.fullmatch(r"[\w-]+\.png", filename) or part["src"] != f"./characters/youyou/parts/{filename}":
            raise ValueError("Unexpected source rig path")
        part["src"] = f"./{PACK.as_posix()}/parts/{filename}"
    return rig


def stage_model(model: Path) -> None:
    """Copy the approved artwork only. Never copy a personal pack directory wholesale."""
    rig = branded_rig()
    (model / "parts").mkdir(parents=True)
    for part in rig["parts"]:
        relative = Path("parts") / (part["id"] + ".png")
        shutil.copyfile(SOURCE / relative, model / relative)
    shutil.copyfile(SOURCE / "avatar.png", model / "avatar.png")
    (model / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=2) + "\n", "utf8")
    (model / "LICENSE.md").write_text(
        "# ChatGPT\n\nBased on supplied original artwork and Nano Banana 3 layers.\n"
        "The original rights holders retain their rights. This pack grants no additional "
        "redistribution or commercial rights.\n", "utf8")


def install_renderer(output: Path) -> None:
    dist = output / Settings.live2d_dist_dir
    stage_model(dist / PACK)
    portrait = output / CHATGPT.art_path
    portrait.parent.mkdir()
    shutil.copyfile(PORTRAIT, portrait)

    # The full Studio JS embeds the entire gallery, even if its PNGs are omitted.
    # Bundle only mountPet and its transitive imports against a one-entry registry.
    assets = dist / "assets"
    src = assets / "source"
    src.mkdir(parents=True)
    bridge = STUDIO / "src/bridge"
    entry = (bridge / "embedPet.ts").read_text("utf8")
    registry = "import { findCharacterPack } from '../characters/registry';"
    if registry not in entry:
        raise ValueError("Review the updated Studio embed entry before packaging.")
    render = json.loads((STUDIO / "src" / PACK / "pack.json").read_text("utf8"))["render"]
    entry = entry.replace(registry, """
function findCharacterPack(id: string | undefined) {
  return id === 'chatgpt' ? {
    id, rigUrl: './characters/chatgpt/rig.json', render: %s
  } : undefined;
}""" % json.dumps(render, indent=2))
    entry += """
if (new URLSearchParams(location.search).get('embedPet') === '1') {
  mountPet(document.body).catch(error => {
    console.error(error);
    document.documentElement.dataset.petStatus = 'failed';
  });
}
"""
    (dist / "index.html").write_text("""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><title>ChatGPT</title>
<link rel="icon" href="data:,">
<style>html,body,canvas{margin:0;width:100%;height:100%;overflow:hidden;background:transparent}</style>
<body><script type="module" src="./assets/pet.js"></script></body></html>
""", "utf8")
    meta = WORK / "embed.json"
    esbuild = STUDIO / "node_modules/@esbuild/win32-x64/esbuild.exe"
    subprocess.run([esbuild, "--bundle", "--format=esm", "--loader=ts", "--charset=utf8",
                    "--sourcefile=pet.ts", f"--metafile={meta}", f"--outfile={assets / 'pet.js'}"],
                   input=entry.encode(), cwd=bridge, check=True)
    # Keep the actual embed sources and notices, without gallery metadata or private recipes.
    for item in json.loads(meta.read_text("utf8"))["inputs"]:
        if item == "pet.ts":
            continue
        file = (bridge / item).resolve()
        dest = src / file.relative_to(STUDIO / "src")
        dest.parent.mkdir(parents=True, exist_ok=True)
        text = file.read_text("utf8")
        if file.name == "hairKeyforms.ts":
            text = text.replace('DeepSeek "大肥鱼" model', 'DeepSeek model')
        dest.write_text(text, "utf8")
    (src / "bridge").mkdir(exist_ok=True)
    (src / "bridge/pet.ts").write_text(entry, "utf8")
    shutil.copyfile(STUDIO / "LICENSE", src / "LICENSE")
    shutil.copyfile(STUDIO / "docs/ASSETS_LICENSE.md", src / "ASSETS_LICENSE.md")
    (src / "BUILD.txt").write_text(
        "LangCore Live2D Studio by Misakago and contributors, https://github.com/Misakago/langcore-live2d-studio\n"
        "DesktopPet changes (2026-12-13): standalone transparent bridge, ChatGPT-only registry and asset paths.\n"
        "Rebuild from this directory with esbuild bridge/pet.ts --bundle --format=esm --charset=utf8 --outfile=../pet.js\n"
        "Studio code: AGPL-3.0. For artwork see ../../characters/chatgpt/LICENSE.md.\n", "utf8")


def populate(output: Path) -> None:
    Settings.release_defaults().save(output / "config/settings.json")
    install_renderer(output)
    (output / "README.txt").write_text(
        "ChatGPT 桌宠\n\n1. 解压到任意文件夹，保留所有子文件夹。\n"
        "2. 双击 DesktopPet.exe 启动。\n"
        "3. 点 ⚙ → 打开完整配置中心，按提示配好你自己的 AI 和角色！\n\n"
        "无需安装 Python。AI 对话需要本机安装并登录 Codex。请使用可写文件夹。\n"
        "请分享原始压缩包，使用后的文件夹可能包含个人设置、密钥、聊天和记忆。\n"
        "角色美术权利归原权利人所有。请参阅角色文件夹中的 LICENSE.md。\n"
        "渲染器源码和许可见 vendor/langcore-live2d-studio/dist/assets/source。\n", "utf-8-sig")


FORBIDDEN = ("大宗师", "小氖猫", "大小姐", "大肥鱼", "16267", "AI-Memory",
             "youyou", "柚柚", "银发白龙", "E:/home")


def check_text(name: str, text: str) -> None:
    normalized = re.sub(r"[\\/]+", "/", text).casefold()
    if any(word.casefold() in normalized for word in FORBIDDEN):
        raise ValueError(f"Private content detected in {name}")


TEXT_TYPES = {".json", ".txt", ".md", ".html", ".js", ".mjs", ".ts", ".css"}


def check_path(rel: Path) -> None:
    check_text("release path", rel.as_posix())
    if rel.is_absolute() or ".." in rel.parts or any(p.casefold() == "data" for p in rel.parts):
        raise ValueError(f"Unsafe or private directory in release: {rel}")


def check_content(rel: Path, data: bytes) -> None:
    if rel.suffix.lower() in TEXT_TYPES or rel.name == "LICENSE":
        text = data.decode("utf-8-sig")
        check_text(str(rel), text)
        if rel.suffix.lower() == ".json":
            check_text(str(rel), json.dumps(json.loads(text), ensure_ascii=False))
    elif rel.parts[0] != "_internal" and rel.as_posix() != "DesktopPet.exe":
        if rel.suffix.lower() != ".png" or (rel != CHATGPT.art_path and rel.parent not in (MODEL, MODEL / "parts")):
            raise ValueError(f"Unexpected file: {rel}")
        check_text(str(rel), data.decode("utf8", errors="replace"))


def digest(stream) -> bytes:
    h = sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
    return h.digest()


def audit(output: Path) -> dict[str, bytes]:
    """Check the files and the executable's compressed Python modules before publishing."""
    from PyInstaller.archive.readers import CArchiveReader

    inventory = {}
    for path in output.rglob("*"):
        rel = path.relative_to(output)
        check_path(rel)
        if path.is_symlink() or not path.resolve().is_relative_to(output.resolve()):
            raise ValueError(f"Unsafe link: {rel}")
        if path.is_dir():
            continue
        if rel.parts[0] == "_internal" and rel.suffix.lower() not in TEXT_TYPES:
            with path.open("rb") as stream:
                fingerprint = digest(stream)
        else:
            data = path.read_bytes()
            check_content(rel, data)
            fingerprint = sha256(data).digest()
        inventory[f"{NAME}/{rel.as_posix()}"] = fingerprint

    config = output / "config/settings.json"
    if not config.is_file() or Settings.load(config) != Settings.release_defaults():
        raise ValueError("Release settings differ from clean defaults")
    model = output / MODEL
    if {p.name for p in model.parent.iterdir()} != {CHATGPT.live2d_id}:
        raise ValueError("Unexpected character pack")
    rig = branded_rig()
    if json.loads((model / "rig.json").read_text("utf8")) != rig:
        raise ValueError("Unexpected ChatGPT rig or part paths")
    expected = {"parts/" + p["id"] + ".png" for p in rig["parts"]} | {"avatar.png"}
    if {p.relative_to(model).as_posix() for p in model.rglob("*.png")} != expected:
        raise ValueError("Unexpected character artwork")
    for relative in expected:
        if (model / relative).read_bytes() != (SOURCE / relative).read_bytes():
            raise ValueError(f"Wrong layer: {relative}")
    if (output / CHATGPT.art_path).read_bytes() != PORTRAIT.read_bytes():
        raise ValueError("Wrong portrait")
    for file in ("DesktopPet.exe", "_internal/PySide6/QtWebEngineProcess.exe",
                 f"{Settings.live2d_dist_dir}/index.html", f"{Settings.live2d_dist_dir}/assets/pet.js"):
        if not (output / file).is_file():
            raise FileNotFoundError(file)
    archive = CArchiveReader(str(output / "DesktopPet.exe"))
    pyz = archive.open_embedded_archive("PYZ.pyz")
    if "desktop_pet.characters.workspace" in pyz.toc:
        raise ValueError("Private character module was bundled")
    for name in pyz.toc:
        check_text("module name", name)
        if name.startswith("desktop_pet"):
            check_text(name, marshal.dumps(pyz.extract(name)).decode("utf8", errors="replace"))
    check_text("entry point", archive.extract("run").decode("utf8", errors="replace"))
    print("Privacy audit passed: ChatGPT, 42 layers, clean settings, no personal module or data.")
    return inventory


def verify_zip(package: Path, inventory: dict[str, bytes]) -> None:
    """Read every member back, including internal Qt text, and compare to the audited folder."""
    with ZipFile(package) as archive:
        names = archive.namelist()
        if len(names) != len(inventory) or set(names) != inventory.keys():
            raise ValueError("ZIP members differ from audited folder")
        for name in names:
            rel = Path(name).relative_to(NAME)
            check_path(rel)
            with archive.open(name) as stream:
                if rel.suffix.lower() in TEXT_TYPES or rel.name == "LICENSE":
                    data = stream.read()
                    check_content(rel, data)
                    fingerprint = sha256(data).digest()
                else:
                    fingerprint = digest(stream)
            if fingerprint != inventory[name]:
                raise ValueError(f"ZIP member changed: {name}")
    print(f"ZIP verified against {len(inventory)} audited files.")


def build() -> Path:
    target = RELEASE / NAME
    package = target.with_suffix(".zip")
    if target.is_symlink() or target.resolve() != RELEASE.resolve() / NAME:
        raise ValueError("Unexpected release directory")
    output = freeze()
    populate(output)
    inventory = audit(output)
    staging = WORK / f"{NAME}.zip"
    with ZipFile(staging, "w", ZIP_DEFLATED, compresslevel=5) as archive:
        for name in sorted(inventory):
            archive.write(output / Path(name).relative_to(NAME), name)
    verify_zip(staging, inventory)

    # An earlier installation may contain user files. Keep it entirely outside the new release.
    previous = None
    if target.exists():
        previous = Path(mkdtemp(prefix="previous-", dir=WORK.parent)) / NAME
        target.rename(previous)
        print(f"Previous folder preserved at {previous}")
    try:
        output.rename(target)
        staging.replace(package)
    except OSError:
        if not output.exists():
            target.rename(output)
        if previous:
            previous.rename(target)
        raise
    return package


if __name__ == "__main__":
    print(build())
