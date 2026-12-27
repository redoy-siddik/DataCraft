"""Development server launcher for browser-based work before the desktop shell exists."""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn


def main() -> None:
    """Run the DataCraft FastAPI app on localhost with auto-reload."""
    os.environ.setdefault(
        "DATACRAFT_HOME",
        str(Path(__file__).resolve().parent.parent / ".datacraft-dev"),
    )
    uvicorn.run(
        "datacraft.server.app:create_app",
        factory=True,
        host="127.0.0.1",
        port=8000,
        reload=True,
    )


if __name__ == "__main__":
    main()
