"""Manage only the desktop pet's opt-in Windows Startup launcher."""
import os
import sys
from pathlib import Path

from .characters.presets import workspace
from .settings import ROOT


def set_auto_start(enabled: bool, root: Path = ROOT, startup_dir: Path | None = None) -> Path:
    if startup_dir is None:
        appdata = os.environ.get("APPDATA")
        if not appdata:
            raise OSError("APPDATA is unavailable")
        startup_dir = Path(appdata) / "Microsoft/Windows/Start Menu/Programs/Startup"
    frozen = getattr(sys, "frozen", False)
    name = "DesktopPet" if frozen else workspace.STARTUP_NAME
    marker = f"@rem {name} startup\r\n".encode()
    path = startup_dir / f"{name}.bat"
    if path.exists() and not path.read_bytes().startswith(marker):
        raise FileExistsError(f"An unrelated {path.name} already exists")
    if enabled:
        launcher = Path(sys.executable).resolve() if frozen else (root / "start_pet.bat").resolve()
        if not launcher.is_file():
            raise FileNotFoundError(launcher)
        startup_dir.mkdir(parents=True, exist_ok=True)
        target = str(launcher).replace("%", "%%")
        command = f'start "" "{target}"' if frozen else f'"{target}"'
        path.write_bytes(marker + f'@echo off\r\n@chcp 65001 >nul\r\n@{command}\r\n'.encode())
    else:
        path.unlink(missing_ok=True)
    return path
