"""Núcleo de Cotejo: modelo de datos, catálogo de reglas y motor.

Este subpaquete no importa nada de la interfaz gráfica ni de la línea de
comandos. Es una regla de arquitectura, no una casualidad: permite probar todo
el motor sin abrir una ventana y sustituir la interfaz sin tocar la lógica.
"""

from __future__ import annotations

# Importar los submódulos es lo que registra sus reglas en el catálogo. El de
# vetos se importa con otro nombre porque ``veto`` es también el decorador que
# se exporta más abajo, y una cosa no debe tapar a la otra.
from . import block, compare, extract, normalize  # noqa: F401  (registran sus reglas)
from . import veto as _veto_rules  # noqa: F401
from .model import (
    Explanation,
    FieldRole,
    Group,
    MissingPolicy,
    Pair,
    PartitionScope,
    QueryResult,
    Record,
    Signal,
    Trace,
    TraceStep,
    VetoResult,
)
from .registry import (
    BLOCKERS,
    COMPARATORS,
    EXTRACTORS,
    NORMALIZERS,
    VETOES,
    RuleInfo,
    blocker,
    catalog,
    comparator,
    extractor,
    load_plugins,
    normalizer,
    veto,
)

__all__ = [
    "Explanation", "FieldRole", "Group", "MissingPolicy", "Pair", "QueryResult",
    "PartitionScope", "Record", "Signal", "Trace", "TraceStep", "VetoResult",
    "NORMALIZERS", "EXTRACTORS", "COMPARATORS", "VETOES", "BLOCKERS",
    "RuleInfo", "normalizer", "extractor", "comparator", "veto", "blocker",
    "catalog", "load_plugins",
]
