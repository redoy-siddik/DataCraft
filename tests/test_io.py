"""Tests for engine dataset I/O and SHA-256 hashing."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from datacraft.engine.io import read_dataset, sha256_file


def test_all_supported_formats_round_trip(tmp_path: Path) -> None:
    expected = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})

    csv_path = tmp_path / "data.csv"
    expected.to_csv(csv_path, index=False)
    pd.testing.assert_frame_equal(read_dataset(csv_path), expected)
    assert len(read_dataset(csv_path, nrows=2)) == 2

    json_path = tmp_path / "data.json"
    expected.to_json(json_path, orient="records")
    pd.testing.assert_frame_equal(read_dataset(json_path), expected)

    xlsx_path = tmp_path / "data.xlsx"
    expected.to_excel(xlsx_path, index=False, engine="openpyxl")
    pd.testing.assert_frame_equal(read_dataset(xlsx_path), expected)

    txt_path = tmp_path / "data.txt"
    expected.to_csv(txt_path, sep="\t", index=False)
    pd.testing.assert_frame_equal(read_dataset(txt_path), expected)

    parquet_path = tmp_path / "data.parquet"
    expected.to_parquet(parquet_path, index=False, engine="pyarrow")
    pd.testing.assert_frame_equal(read_dataset(parquet_path), expected)
    assert len(read_dataset(parquet_path, nrows=1)) == 1


def test_xls_and_unknown_extensions_rejected(tmp_path: Path) -> None:
    xls_path = tmp_path / "legacy.xls"
    xls_path.write_bytes(b"fake")
    with pytest.raises(ValueError, match=r"Legacy \.xls is not supported; convert to \.xlsx"):
        read_dataset(xls_path)

    unknown = tmp_path / "notes.xml"
    unknown.write_text("<x/>", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported extension"):
        read_dataset(unknown)


def test_sha256_known_vector(tmp_path: Path) -> None:
    payload = b"datacraft-mission-zero"
    target = tmp_path / "payload.bin"
    target.write_bytes(payload)
    assert sha256_file(target) == hashlib.sha256(payload).hexdigest()
