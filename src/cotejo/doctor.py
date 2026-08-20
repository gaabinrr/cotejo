"""Diagnóstico del entorno.

Responde a una pregunta concreta: ¿puedo ejecutar esto, y si no, qué me falta?

Cada comprobación dice tres cosas —qué se necesita, si está, y qué hacer si no—
para que nadie tenga que buscar el remedio en otra parte. Ninguna adivina: o
importa la biblioteca de verdad, o consulta la versión real del intérprete.
"""

from __future__ import annotations

import importlib
import platform
import sys
from dataclasses import dataclass
from typing import Callable

__all__ = ["Check", "run_checks", "MINIMUM_PYTHON"]

#: La versión mínima de Python con la que el proyecto está probado.
MINIMUM_PYTHON = (3, 10)


@dataclass
class Check:
    """El resultado de una comprobación."""

    name: str
    ok: bool
    detail: str
    remedy: str = ""
    required: bool = True

    @property
    def status(self) -> str:
        if self.ok:
            return "ok"
        return "falta" if self.required else "opcional"


def _python_version() -> Check:
    version = sys.version_info
    actual = f"{version.major}.{version.minor}.{version.micro}"
    ok = version[:2] >= MINIMUM_PYTHON
    minima = ".".join(str(p) for p in MINIMUM_PYTHON)
    return Check(
        name="Python",
        ok=ok,
        detail=f"{actual} en {platform.system()}",
        remedy="" if ok else f"Cotejo necesita Python {minima} o superior. Descárgalo de python.org.",
    )


def _stdlib(module: str, purpose: str) -> Callable[[], Check]:
    """Comprueba un módulo de la biblioteca estándar.

    Estos no se instalan: vienen dentro de Python. Si uno falta, el intérprete
    está incompleto —una compilación propia a la que le faltó una biblioteca de
    sistema— y la solución es reinstalar Python, no ejecutar pip.
    """

    def check() -> Check:
        try:
            importlib.import_module(module)
        except ImportError as exc:
            return Check(
                name=f"{module} ({purpose})",
                ok=False,
                detail=f"no se pudo importar: {exc}",
                remedy=(
                    f"'{module}' forma parte de la biblioteca estándar de Python y no se instala "
                    "aparte. Que falte significa que este intérprete está incompleto: reinstala "
                    "Python desde python.org."
                ),
            )
        extra = ""
        if module == "sqlite3":
            import sqlite3

            extra = f" · motor {sqlite3.sqlite_version}"
        return Check(name=f"{module} ({purpose})", ok=True, detail="incluido en Python" + extra)

    return check


def _package(module: str, purpose: str, install: str, required: bool = True) -> Callable[[], Check]:
    def check() -> Check:
        try:
            modulo = importlib.import_module(module)
        except ImportError:
            return Check(
                name=f"{module} ({purpose})",
                ok=False,
                detail="no instalado",
                remedy=f"pip install {install}",
                required=required,
            )
        version = getattr(modulo, "__version__", "") or getattr(modulo, "VERSION", "")
        return Check(
            name=f"{module} ({purpose})",
            ok=True,
            detail=str(version) or "instalado",
            required=required,
        )

    return check


def _qt() -> Check:
    """PySide6 aparte: importarlo no basta, hay que poder crear la aplicación."""
    try:
        from PySide6 import QtCore
    except ImportError:
        return Check(
            name="PySide6 (interfaz gráfica)",
            ok=False,
            detail="no instalado",
            remedy='pip install "cotejo[gui]"',
            required=False,
        )
    return Check(
        name="PySide6 (interfaz gráfica)",
        ok=True,
        detail=f"Qt {QtCore.__version__}",
        required=False,
    )


#: Las comprobaciones, en el orden en que conviene leerlas.
CHECKS: list[Callable[[], Check]] = [
    _python_version,
    _stdlib("sqlite3", "guardar el proyecto"),
    _stdlib("csv", "leer y escribir CSV"),
    _stdlib("unicodedata", "normalizar acentos"),
    _package("pydantic", "validar perfiles", "pydantic"),
    _package("yaml", "leer perfiles", "pyyaml"),
    _package("rich", "consola con formato", '"cotejo[cli]"', required=False),
    _package("rapidfuzz", "distancias rápidas", '"cotejo[speed]"', required=False),
    _package("openpyxl", "leer archivos de Excel", '"cotejo[excel]"', required=False),
    _qt,
]


def run_checks() -> list[Check]:
    """Ejecuta todas las comprobaciones."""
    return [check() for check in CHECKS]
