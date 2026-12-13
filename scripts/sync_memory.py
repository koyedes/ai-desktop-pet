"""Sync desktop pet snapshots or import a user-provided cloud memory export."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from desktop_pet.memory.importer import import_cloud_memory_file
from desktop_pet.memory.registry import source_for_id
from desktop_pet.settings import ROOT, Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="同步桌宠本地记忆，或导入云端记忆文件")
    parser.add_argument("--character", help="角色 ID，默认使用当前角色")
    parser.add_argument("--import-file", type=Path, help="导入 UTF-8 .md 或 .txt 文件")
    args = parser.parse_args(argv)
    try:
        settings = Settings.load()
        character_id = args.character or settings.active_character
        if args.import_file:
            path = import_cloud_memory_file(character_id, args.import_file, settings.directory("memory_dir"))
            print(f"已导入云端记忆：{path}")
            return 0
        source = source_for_id(character_id, settings, ROOT)
        ok, message = source.sync()
        print(f"{character_id} · {message}")
        return 0 if ok else 1
    except (OSError, ValueError) as exc:
        print(f"记忆操作失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
