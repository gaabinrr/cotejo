"""Comparadores y distancias.

Importar este paquete registra todos los comparadores incluidos.
"""

from __future__ import annotations

from . import comparators  # noqa: F401  (el import registra los comparadores)
from .comparators import as_text, as_tokens
from .distance import BACKEND, jaro_winkler_ratio, levenshtein_distance, levenshtein_ratio

__all__ = [
    "as_tokens",
    "as_text",
    "levenshtein_distance",
    "levenshtein_ratio",
    "jaro_winkler_ratio",
    "BACKEND",
]
