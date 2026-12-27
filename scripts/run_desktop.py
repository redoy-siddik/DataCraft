"""Launch the DataCraft desktop shell directly from source during development."""

from __future__ import annotations

import os
from pathlib import Path

from datacraft.desktop.shell import main

if __name__ == "__main__":
    os.environ.setdefault(
        "DATACRAFT_HOME",
        str(Path(__file__).resolve().parent.parent / ".datacraft-dev"),
    )
    raise SystemExit(main())
