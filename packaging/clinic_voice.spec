# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir specification for ``clinic-voice`` (D29, T22).

The bundle is self-contained: Python code, the bundled knowledge base, the
Alembic migrations and the built React console all travel inside the onedir
tree. GPL engines (Piper) and system services (Asterisk) are never bundled;
they run as separate processes/containers.
"""

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

ROOT = Path(SPECPATH).resolve()
if ROOT.name == "packaging":
    ROOT = ROOT.parent
PACKAGE = ROOT / "src" / "clinic_voice_agent"
RESOURCES = PACKAGE / "resources"
MIGRATIONS = PACKAGE / "adapters" / "persistence" / "migrations"
WEB_STATIC = PACKAGE / "web" / "static"

datas = [
    (str(RESOURCES), "clinic_voice_agent/resources"),
    (str(MIGRATIONS), "clinic_voice_agent/adapters/persistence/migrations"),
]
if WEB_STATIC.is_dir():
    datas.append((str(WEB_STATIC), "clinic_voice_agent/web/static"))

binaries = []
hiddenimports = []

# Packages with data files, dynamic libraries or modules PyInstaller cannot see
# statically (checked against the D2 pins on 2026-11-23).
for package in ("ctranslate2", "onnxruntime", "faster_whisper", "tokenizers"):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

datas += collect_data_files("sqlite_vec")
binaries += collect_dynamic_libs("sqlite_vec")
hiddenimports += collect_submodules("sqlite_vec")

for package in (
    "aiosqlite",
    "alembic",
    "argon2",
    "fastapi",
    "httpx",
    "langchain_core",
    "langchain_ollama",
    "langgraph",
    "pydantic",
    "sqlalchemy",
    "sqlalchemy.dialects.sqlite",
    "starlette",
    "structlog",
    "uvicorn",
    "websockets",
):
    hiddenimports += collect_submodules(package)

hiddenimports += [
    "langgraph.checkpoint.sqlite",
    "langgraph.checkpoint.sqlite.aio",
    "langgraph.checkpoint.serde.jsonplus",
    "sqlalchemy.dialects.sqlite.aiosqlite",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
]

a = Analysis(  # noqa: F821 - injected by PyInstaller
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "scipy",
        "torch",
        "IPython",
        "pytest",
        "piper",
        "phonemizer",
        "espeakng_loader",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="clinic-voice",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="clinic-voice",
)
