"""Vetos.

Importar este paquete registra todos los vetos incluidos.
"""

from __future__ import annotations

from . import vetoes  # noqa: F401  (el import registra los vetos)
from .vetoes import values_of

__all__ = ["values_of"]
