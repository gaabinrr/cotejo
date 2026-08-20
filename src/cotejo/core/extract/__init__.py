"""Extracción de rasgos.

Importar este paquete registra todos los extractores incluidos en el catálogo.
"""

from __future__ import annotations

from . import extractors  # noqa: F401  (el import registra los extractores)
from .extractors import strip_zeros_in_segments
from .units import DEFAULT_EQUIVALENCES, DEFAULT_UNITS

__all__ = ["strip_zeros_in_segments", "DEFAULT_UNITS", "DEFAULT_EQUIVALENCES"]
