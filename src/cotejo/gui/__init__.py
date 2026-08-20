"""Interfaz gráfica de escritorio.

Se importa solo cuando hace falta: el núcleo no depende de Qt, y quien use
Cotejo como librería o desde la consola no necesita tener PySide6 instalado.
"""

from __future__ import annotations

__all__ = ["main", "MainWindow", "ProjectState"]


def __getattr__(name: str):
    """Carga perezosa, para que importar ``cotejo.gui`` no exija Qt hasta usarlo."""
    if name in {"main", "MainWindow"}:
        from .app import MainWindow, main

        return {"main": main, "MainWindow": MainWindow}[name]
    if name == "ProjectState":
        from .state import ProjectState

        return ProjectState
    raise AttributeError(f"El módulo 'cotejo.gui' no tiene '{name}'")
