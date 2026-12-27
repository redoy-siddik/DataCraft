"""Shared pytest fixtures for DataCraft Phase 0 tests."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def datacraft_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point ``DATACRAFT_HOME`` to an isolated temporary directory for every test."""
    home = tmp_path / "datacraft_home"
    monkeypatch.setenv("DATACRAFT_HOME", str(home))
    return home


@pytest.fixture
def fixtures_dir(tmp_path: Path) -> Path:
    """Create tiny CSV fixtures covering messy classification, regression, and unseen categories."""
    data_dir = tmp_path / "fixtures"
    data_dir.mkdir(parents=True, exist_ok=True)

    # NaNs, duplicate row, mixed case, and a constant column.
    (data_dir / "messy_classification.csv").write_text(
        "\n".join(
            [
                "id,city,income,constant_col,label",
                "1,Dhaka,50000,1,yes",
                "2,dhaka,,1,no",
                "3,CHITTAGONG,72000,1,yes",
                "3,CHITTAGONG,72000,1,yes",
                "4,,61000,1,no",
                "5,Sylhet,45000,1,yes",
                "6,dhaka,83000,1,no",
                "7,Rajshahi,54000,1,yes",
                "8,SYLHET,49000,1,no",
                "9,Dhaka,91000,1,yes",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Small continuous regression dataset.
    (data_dir / "regression.csv").write_text(
        "\n".join(
            [
                "area,bedrooms,age,price",
                "850,2,10,120000.5",
                "1200,3,5,185000.0",
                "1500,3,12,210500.25",
                "900,2,20,105000.0",
                "2000,4,2,320000.75",
                "1100,2,8,155000.0",
                "1750,4,6,275000.5",
                "1300,3,15,172000.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Category mismatch scenario (rare/unseen categories when split).
    (data_dir / "unseen_categories.csv").write_text(
        "\n".join(
            [
                "color,size,score,target",
                "red,S,1.0,0",
                "red,M,2.0,1",
                "blue,S,3.0,0",
                "blue,L,4.0,1",
                "red,L,5.0,0",
                "blue,M,6.0,1",
                "green,XL,7.0,0",
                "yellow,XS,8.0,1",
                "red,S,9.0,0",
                "blue,L,10.0,1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Negative and zero values for log-shift testing.
    (data_dir / "negative_values.csv").write_text(
        "\n".join(
            [
                "x,z,y",
                "-10.0,0.0,-2.0",
                "-5.0,1.0,0.0",
                "0.0,2.0,3.0",
                "4.0,3.0,7.0",
                "8.0,4.0,12.0",
                "-20.0,-1.0,-5.0",
                "2.0,5.0,9.0",
                "6.0,6.0,11.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Heavy NaNs for final ML-readiness gate rejection test.
    (data_dir / "nan_heavy.csv").write_text(
        "\n".join(
            [
                "a,b,target",
                "1.0,,0",
                ",2.0,1",
                "3.0,,0",
                ",4.0,1",
                "5.0,5.0,0",
                "6.0,6.0,1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    return data_dir
