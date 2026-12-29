"""PyInstaller entry script for DataCraft."""

from __future__ import annotations

import multiprocessing
import os


def _patch_typeguard_for_frozen() -> None:
    """Avoid ``OSError: could not get source code`` from ``@typechecked`` in frozen builds."""
    try:
        import typeguard._decorators as tg_dec
    except ImportError:
        return

    orig_instrument = tg_dec.instrument

    def _safe_instrument(func: object) -> object:
        try:
            return orig_instrument(func)
        except OSError:
            return "source unavailable in frozen build"

    tg_dec.instrument = _safe_instrument


def _run() -> int:
    os.environ["JOBLIB_MULTIPROCESSING"] = "0"
    multiprocessing.freeze_support()
    _patch_typeguard_for_frozen()
    from datacraft.desktop.shell import main

    return main()


if __name__ == "__main__":
    raise SystemExit(_run())
