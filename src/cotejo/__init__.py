"""Cotejo — detección de duplicados y búsqueda por similitud con reglas propias.

Un motor genérico sobre datos tabulares: la persona usuaria declara qué
columnas comparar, con qué rol y bajo qué heurísticas, y el sistema explica
cada veredicto en lugar de entregar un número sin origen.

Uso mínimo::

    from cotejo import Engine, load_profile, read_table

    profile = load_profile("mi_perfil.yaml")
    result = Engine(profile).run(read_table("catalogo.csv"))

    for group in result.groups:
        print(group.canonical, "->", group.members)

O buscar dentro de un catálogo en vez de limpiarlo::

    result = Engine(profile).search(consultas, read_table("catalogo.csv"))

    for query in result.queries:
        print(query.query, "->", query.candidates() or "no está")

Para añadir una regla propia sin tocar el paquete::

    from cotejo import veto, VetoResult

    @veto("size_differs")
    def size_differs(left, right, column="talla"):
        '''Descarta el par si ambos traen talla y no coinciden.'''
        a, b = left.norm(column), right.norm(column)
        return VetoResult(bool(a and b and a != b), f"talla {a} != {b}")
"""

from __future__ import annotations

from .core import (
    BLOCKERS,
    COMPARATORS,
    EXTRACTORS,
    NORMALIZERS,
    VETOES,
    Explanation,
    FieldRole,
    Group,
    MissingPolicy,
    Pair,
    PartitionScope,
    QueryResult,
    Record,
    RuleInfo,
    Signal,
    Trace,
    TraceStep,
    VetoResult,
    blocker,
    catalog,
    comparator,
    extractor,
    load_plugins,
    normalizer,
    veto,
)
from .core.engine import Engine, RunResult, RunStats
from .core.explain import (
    PairSummary,
    render_matches,
    explain_value,
    pair_summary,
    render_features,
    render_group,
    render_pair,
    render_record,
    render_summary,
    render_trace,
    summarize_pair,
)
from .core.normalize import NormalizationPipeline, NormalizationStep
from .core.prepare import RecordBuilder
from .core.profile import Profile, load_profile
from .errors import (
    CotejoError,
    RunError,
    PluginLoadError,
    ProfileError,
    RuleParameterError,
    UnknownRuleError,
)
from .core.score import Scorer, ScoringContext, build_context
from .core.tuning import LabelledPair, RuleDiagnosis, ThresholdSuggestion
from .core.tuning import diagnose_rules, suggest_threshold
from .evaluate import Evaluation, evaluate
from .io import Table, read_table, write_groups, write_matches, write_pairs, write_summary
from .io.project import ProjectStore
from .samples import Sample, SeededPair, generate, read_truth, write_sample

__version__ = "0.7.0"

__all__ = [
    "__version__",
    # modelo
    "FieldRole", "MissingPolicy", "PartitionScope", "Record", "Trace", "TraceStep",
    "Signal", "VetoResult", "Explanation", "Pair", "Group", "QueryResult",
    # perfil y preparación
    "Profile", "load_profile", "RecordBuilder",
    "NormalizationPipeline", "NormalizationStep",
    # motor
    "Engine", "RunResult", "RunStats", "Scorer", "ScoringContext", "build_context",
    # catálogo de reglas
    "NORMALIZERS", "EXTRACTORS", "COMPARATORS", "VETOES", "BLOCKERS", "RuleInfo",
    "normalizer", "extractor", "comparator", "veto", "blocker",
    "catalog", "load_plugins",
    # explicabilidad
    "explain_value", "render_trace", "render_features", "render_record",
    "render_pair", "render_group", "render_matches", "summarize_pair", "pair_summary",
    "render_summary", "PairSummary",
    # entrada/salida
    "Table", "read_table", "write_pairs", "write_groups", "write_matches", "write_summary",
    # catálogos de prueba y medición
    "generate", "Sample", "SeededPair", "write_sample", "read_truth",
    "evaluate", "Evaluation",
    # proyecto y aprendizaje
    "ProjectStore", "suggest_threshold", "diagnose_rules",
    "LabelledPair", "ThresholdSuggestion", "RuleDiagnosis",
    # errores
    "CotejoError", "ProfileError", "UnknownRuleError", "RuleParameterError", "RunError",
    "PluginLoadError",
]
