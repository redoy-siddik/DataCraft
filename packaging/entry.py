"""PyInstaller entry script for DataCraft."""

from __future__ import annotations

import multiprocessing
import os


def _run() -> int:
    os.environ["JOBLIB_MULTIPROCESSING"] = "0"
    multiprocessing.freeze_support()
    from datacraft.desktop.shell import main

    return main()


if __name__ == "__main__":
    raise SystemExit(_run())
