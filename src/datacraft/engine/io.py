"""Dataset I/O and content-hashing helpers (Phase 1 skeleton).

Supported v1 formats: ``csv``, ``json``, ``xlsx``, ``txt``, ``parquet``.
Legacy ``.xls`` support is intentionally dropped.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import pandas as pd

FileFormat = Literal["csv", "json", "xlsx", "txt", "parquet"]
SUPPORTED_FORMATS: tuple[FileFormat, ...] = ("csv", "json", "xlsx", "txt", "parquet")


def read_dataset(path: Path) -> pd.DataFrame:
    """Read a tabular dataset into a pandas DataFrame.

    Phase 1 will dispatch on format (``csv``, ``json``, ``xlsx``, ``txt``,
    ``parquet``) and reject unsupported extensions such as ``.xls``.
    """
    raise NotImplementedError("Phase 1: read_dataset is not implemented yet")


def sha256_file(path: Path) -> str:
    """Compute the hexadecimal SHA-256 digest of ``path`` using chunked reads."""
    raise NotImplementedError("Phase 1: sha256_file is not implemented yet")
