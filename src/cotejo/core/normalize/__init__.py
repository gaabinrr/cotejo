"""Normalización de valores.

Importar este paquete registra todas las reglas incluidas en el catálogo.
"""

from __future__ import annotations

from . import rules  # noqa: F401  (el import registra las reglas)
from .pipeline import NormalizationPipeline, NormalizationStep
from .stopwords import BY_LANGUAGE, ENGLISH, SPANISH, TECHNICAL_NOISE

__all__ = [
    "NormalizationPipeline",
    "NormalizationStep",
    "SPANISH",
    "ENGLISH",
    "TECHNICAL_NOISE",
    "BY_LANGUAGE",
]
