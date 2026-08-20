"""Construye la aplicación de escritorio como un solo archivo.

    python tools/build_exe.py

En Windows produce ``dist/Cotejo.exe``: doble clic y se abre, sin instalar
Python ni saber qué es un entorno virtual. El mismo mandato funciona en macOS y
en Linux y produce el binario equivalente, pero **cada sistema hay que
construirlo en su sistema**: PyInstaller empaqueta el intérprete de la máquina
donde corre, no puede fabricar un .exe desde Linux.

Si no quieres construirlo tú, cada publicación del repositorio trae el .exe ya
hecho por la integración continua.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SPEC = RAIZ / "packaging" / "cotejo.spec"


def comprobar() -> list[str]:
    """Lo que tiene que estar antes de empezar, dicho sin rodeos."""
    faltan = []
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        faltan.append("PyInstaller  ->  pip install pyinstaller")
    try:
        import PySide6  # noqa: F401
    except ImportError:
        faltan.append("PySide6      ->  pip install \"cotejo[gui]\"")
    if not SPEC.exists():  # pragma: no cover - solo si alguien mueve el archivo
        faltan.append(f"falta la receta {SPEC}")
    return faltan


def main() -> int:
    faltan = comprobar()
    if faltan:
        print("No se puede construir todavía:")
        for linea in faltan:
            print("   " + linea)
        return 2

    for carpeta in ("build", "dist"):
        shutil.rmtree(RAIZ / carpeta, ignore_errors=True)

    print(f"construyendo con {SPEC.relative_to(RAIZ)} …")
    resultado = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(SPEC.name)],
        cwd=SPEC.parent,
    )
    if resultado.returncode != 0:
        return resultado.returncode

    # PyInstaller escribe donde está la receta; el resultado se quiere arriba.
    origen = SPEC.parent / "dist"
    destino = RAIZ / "dist"
    if origen.exists():
        shutil.rmtree(destino, ignore_errors=True)
        shutil.move(str(origen), str(destino))
        shutil.rmtree(SPEC.parent / "build", ignore_errors=True)

    salidas = sorted(p for p in destino.glob("*") if p.is_file() or p.suffix == ".app")
    if not salidas:  # pragma: no cover
        print("PyInstaller terminó bien pero no dejó nada en dist/.")
        return 1
    for salida in salidas:
        print(f"listo: {salida}  ({salida.stat().st_size / 1_048_576:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
