"""Dataset I/O and content-hashing helpers for the DataCraft engine.

Supported v1 formats: ``csv``, ``json``, ``xlsx``, ``txt``, ``parquet``.
Legacy ``.xls`` support is intentionally dropped.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

import pandas as pd

FileFormat = Literal["csv", "json", "xlsx", "txt", "parquet"]
SUPPORTED_FORMATS: tuple[FileFormat, ...] = ("csv", "json", "xlsx", "txt", "parquet")
_HASH_CHUNK_BYTES = 1024 * 1024


def read_dataset(path: Path, nrows: int | None = None) -> pd.DataFrame:
    """Read a tabular dataset into a pandas DataFrame.

    Dispatches on file suffix (``csv``, ``json``, ``xlsx``, ``txt``, ``parquet``).
    Legacy ``.xls`` files and unsupported extensions raise ``ValueError`` with an
    actionable message. Parse and I/O failures are wrapped in ``ValueError``.
    """
    target = Path(path)
    ext = target.suffix.lower()

    if ext == ".xls":
        raise ValueError("Legacy .xls is not supported; convert to .xlsx")
    if ext not in {".csv", ".json", ".xlsx", ".txt", ".parquet"}:
        supported = ", ".join(SUPPORTED_FORMATS)
        raise ValueError(
            f"Unsupported extension '{ext or '(none)'}'. Supported formats: {supported}"
        )
    if not target.exists():
        raise ValueError(f"Dataset file does not exist: {target}")

    try:
        if ext == ".csv":
            return pd.read_csv(target) if nrows is None else pd.read_csv(target, nrows=nrows)
        if ext == ".json":
            return pd.read_json(target) if nrows is None else pd.read_json(target, nrows=nrows)
        if ext == ".xlsx":
            if nrows is None:
                return pd.read_excel(target, engine="openpyxl")
            return pd.read_excel(target, engine="openpyxl", nrows=nrows)
        if ext == ".txt":
            kwargs = {} if nrows is None else {"nrows": nrows}
            try:
                return pd.read_csv(target, sep=None, engine="python", **kwargs)
            except (ValueError, pd.errors.ParserError, pd.errors.EmptyDataError):
                return pd.read_csv(target, sep="\t", **kwargs)
        # .parquet
        df = pd.read_parquet(target, engine="pyarrow")
        return df.head(nrows) if nrows is not None else df
    except ValueError as exc:
        raise ValueError(f"Failed to parse dataset '{target.name}': {exc}") from exc
    except (OSError, KeyError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ValueError(f"Failed to read dataset '{target.name}': {exc}") from exc


def sha256_file(path: Path) -> str:
    """Compute the hexadecimal SHA-256 digest of ``path`` using 1 MB streaming chunks."""
    target = Path(path)
    digest = hashlib.sha256()
    try:
        with target.open("rb") as handle:
            while chunk := handle.read(_HASH_CHUNK_BYTES):
                digest.update(chunk)
    except OSError as exc:
        raise ValueError(f"Failed to hash file '{target}': {exc}") from exc
    return digest.hexdigest()
