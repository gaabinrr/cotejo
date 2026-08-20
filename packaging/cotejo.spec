# -*- mode: python ; coding: utf-8 -*-
"""Receta del ejecutable de escritorio.

Se construye con::

    python tools/build_exe.py

Un solo archivo, sin consola detrás y con los perfiles incluidos dentro. La
idea es que quien lo reciba pueda hacer doble clic sin instalar Python ni saber
qué es un entorno virtual.
"""

from PyInstaller.utils.hooks import collect_data_files

# Los perfiles incluidos son archivos .yaml que el paquete busca junto a su
# propio código. Sin esto, el ejecutable arrancaría y diría que no hay ninguno.
datas = collect_data_files("cotejo", includes=["profiles/*.yaml"])

# Qt trae mucho más de lo que esta aplicación usa. Quitar lo que no se toca
# baja el ejecutable de unos 180 MB a unos 90 MB, y lo que no se incluye no
# puede fallar en la máquina de nadie.
excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.QtMultimedia",
    "PySide6.QtNetwork",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "tkinter",
    "matplotlib",
    "numpy",
    "pytest",
]

a = Analysis(
    ["cotejo_gui.py"],
    pathex=["../src"],
    binaries=[],
    datas=datas,
    hiddenimports=["cotejo.core.block", "cotejo.core.compare", "cotejo.core.extract",
                   "cotejo.core.normalize", "cotejo.core.veto"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Cotejo",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # es una aplicación de ventana, no de consola
    disable_windowed_traceback=False,
    icon="cotejo.ico",
    version=None,
)
