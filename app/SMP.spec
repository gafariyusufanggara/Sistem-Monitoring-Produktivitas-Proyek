# -*- mode: python ; coding: utf-8 -*-
"""Bundel PyInstaller aplikasi SMP (fase 1: lokal, satu folder).

Bangun:
    uv run --extra local pyinstaller SMP.spec --noconfirm --distpath .build --workpath .build/_work

Hasil: ``.build/SMP/SMP.exe``. Template, aset statis, dan skrip alembic ikut
dibundel; basis data tetap dibuat di folder ``data`` sebelah .exe.
"""

from PyInstaller.utils.hooks import collect_submodules

hiddenimports = [
    "sqlalchemy.dialects.sqlite.pysqlite",
    "waitress",
    *collect_submodules("alembic", filter=lambda name: ".testing" not in name),
]

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("smp/views", "smp/views"),
        ("smp/static", "smp/static"),
        ("migrations", "migrations"),
        ("alembic.ini", "."),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "ruff", "mypy"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SMP",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SMP",
)