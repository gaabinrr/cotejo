"""Perfiles incluidos.

Cuatro dominios muy distintos resueltos con el mismo motor. Están pensados
para copiarse y ajustarse, no para usarse tal cual: los nombres de columna de
tu archivo casi nunca coincidirán con los del ejemplo.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["BUNDLED_DIR", "available", "path_of"]

BUNDLED_DIR = Path(__file__).parent


def available() -> list[str]:
    """Nombres de los perfiles incluidos."""
    return sorted(p.stem for p in BUNDLED_DIR.glob("*.yaml"))


def path_of(name: str) -> Path:
    """Ruta de un perfil incluido, por nombre."""
    candidate = BUNDLED_DIR / f"{name}.yaml"
    if not candidate.exists():
        raise FileNotFoundError(
            f"No hay un perfil incluido llamado '{name}'. Disponibles: {', '.join(available())}"
        )
    return candidate
