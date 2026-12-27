"""Development server launcher opening Swagger UI until the desktop shell exists."""

from __future__ import annotations

import os
import threading
import webbrowser
from pathlib import Path

import uvicorn


def main() -> None:
    """Run the DataCraft FastAPI app on 127.0.0.1:8765 and open ``/docs``."""
    os.environ.setdefault(
        "DATACRAFT_HOME",
        str(Path(__file__).resolve().parent.parent / ".datacraft-dev"),
    )
    port = int(os.environ.get("DATACRAFT_PORT", "8765"))
    url = f"http://127.0.0.1:{port}/docs"
    timer = threading.Timer(1.0, webbrowser.open, args=(url,))
    timer.daemon = True
    timer.start()

    uvicorn.run(
        "datacraft.server.app:create_app",
        factory=True,
        host="127.0.0.1",
        port=port,
        reload=True,
    )


if __name__ == "__main__":
    main()
