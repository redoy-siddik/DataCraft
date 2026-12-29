# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder spec for DataCraft (Windows desktop build)."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"

datas = [
    (str(ROOT / "web"), "web"),
    (str(ROOT / "branding"), "branding"),
    (str(SRC / "datacraft" / "server" / "schema.sql"), "datacraft/server"),
    (str(SRC / "datacraft" / "demo_data"), "datacraft/demo_data"),
]
datas += collect_data_files("ydata_profiling")
datas += collect_data_files("matplotlib")

hiddenimports = [
    "pkg_resources",
    "argon2",
    "argon2._ffi",
    "_argon2_cffi_bindings",
    "itsdangerous",
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "platformdirs",
    "multipart",
    "openpyxl",
    "webview",
    "clr",
]
hiddenimports += collect_submodules("datacraft")
# ydata_profiling dynamically imports model/pandas/* and renders SVG/PNG via matplotlib.
hiddenimports += collect_submodules("ydata_profiling")
hiddenimports += collect_submodules("visions")
hiddenimports += collect_submodules("multimethod")
hiddenimports += [
    "matplotlib.backends.backend_svg",
    "matplotlib.backends.backend_agg",
]

excludes = [
    "tkinter",
    "tests",
    "legacy",
    "docs",
    "IPython",
    "jupyter",
]

icon_path = ROOT / "packaging" / "icon.ico"

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DataCraft",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(icon_path) if icon_path.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="DataCraft",
)
