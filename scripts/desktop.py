"""Entry point for the two self-contained desktop releases."""

import os
import shutil
import sys
from pathlib import Path


def main():
    if sys.platform == "win32":
        destination = Path(os.environ["LOCALAPPDATA"]) / "YuXi" / "Data"
    else:
        destination = Path.home() / "Library" / "Application Support" / "YuXi"
    home = Path(os.environ.setdefault("YUXI_HOME", str(destination)))
    assets = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "assets"
    os.environ["YUXI_DESKTOP"] = "1"
    os.environ.setdefault("YUXI_PORT", "8766")
    for section in ("public", "data"):
        folder = home / section
        folder.mkdir(parents=True, exist_ok=True)
        for src in (assets / section).iterdir():
            if src.is_file():
                dest = folder / src.name
                if not dest.exists() or src.read_bytes() != dest.read_bytes():
                    tmp = dest.with_suffix("." + str(os.getpid()) + ".new")
                    shutil.copyfile(src, tmp)
                    tmp.replace(dest)
    import manage

    manage.run()


if __name__ == "__main__":
    main()
