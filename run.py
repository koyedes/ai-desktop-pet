import logging
from pathlib import Path
import sys


def launch() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    try:
        from desktop_pet.main import main
        return main()
    except Exception as error:
        logging.exception("Could not start DesktopPet")
        if sys.platform == "win32" and sys.stderr is None:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, f"{error}\n\n请检查桌宠文件是否完整，安装目录是否可写。", "DesktopPet", 0x10
            )
        return 1


if __name__ == "__main__":
    sys.exit(launch())
