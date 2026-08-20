"""Bloqueo y generación de candidatos.

Importar este paquete registra todos los bloqueadores incluidos.
"""

from __future__ import annotations

from . import blockers  # noqa: F401  (el import registra los bloqueadores)
from .blockers import phonetic_key
from .candidates import BlockingStats, CandidateGenerator, default_blocking

__all__ = ["CandidateGenerator", "BlockingStats", "default_blocking", "phonetic_key"]
