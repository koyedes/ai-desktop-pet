"""Shared file operations for local Markdown and state snapshots."""
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


def validate_id(character_id: str) -> None:
    if not re.fullmatch(r"[\w-]+", character_id):
        raise ValueError("角色标识无效")


def clean_text(raw_text: str) -> str:
    text = raw_text.lstrip("\ufeff").replace("\x00", "").strip()
    if not text:
        raise ValueError("记忆内容为空")
    return "\n".join(line.rstrip() for line in text.splitlines())


def write_snapshot(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        staging = Path(file.name)
    try:
        staging.write_text(text, encoding="utf-8", newline="\n")
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)


def append_lines(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab+") as stream:
        if stream.tell():
            stream.seek(-1, 2)
            if stream.read(1) != b"\n":
                text = "\n" + text
        stream.write(text.encode("utf-8"))
