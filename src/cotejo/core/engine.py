"""El motor: orquesta el proceso completo.

Cuatro fases, siempre las mismas: preparar los registros, proponer candidatos,
evaluarlos y agruparlos. El motor no sabe nada de interfaces; informa su avance
llamando a una función que le pasan, de modo que la línea de comandos, una
ventana o un cuaderno pueden mostrarlo como quieran.

Los tres modos del sistema comparten este pipeline. Solo cambia qué se indexa y
de dónde salen los candidatos:

* ``deduplicate`` — un conjunto contra sí mismo
* ``link``        — un conjunto contra otro
* ``search``      — consultas puntuales contra un conjunto ya preparado
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Iterable, Mapping, Sequence, Sized

from ..errors import RunError
from .block import BlockingStats, CandidateGenerator
from .cluster import ClusterStats, build_groups
from .model import Group, Pair, QueryResult, Record
from .prepare import RecordBuilder
from .profile import Profile
from .score import Scorer, ScoringContext, build_context

__all__ = [
    "RunStats",
    "RunResult",
    "Engine",
    "ProgressCallback",
    "QUERY_SOURCE",
    "CATALOG_SOURCE",
]

#: Etiquetas de origen de cada lado cuando se cruzan dos archivos. Se anteponen
#: a la clave para formar la identidad de la ejecución: dos filas de archivos
#: distintos pueden traer la misma clave sin ser la misma cosa.
QUERY_SOURCE = "consulta"
CATALOG_SOURCE = "catalogo"

#: ``(fase, hechos, total)`` — el total es 0 cuando no se conoce de antemano.
ProgressCallback = Callable[[str, int, int], None]


@dataclass
class RunStats:
    """Todo lo que pasó durante una ejecución, en números."""

    mode: str = "deduplicate"
    n_records: int = 0
    n_catalog: int = 0
    """Registros del segundo archivo. Solo en los modos que cruzan dos."""
    n_queries: int = 0
    """Consultas resueltas. Solo en los modos que cruzan dos."""
    n_found: int = 0
    """Consultas con al menos un candidato."""
    n_evaluated: int = 0
    n_reported: int = 0
    vetoed: Counter = field(default_factory=Counter)
    by_band: dict[str, int] = field(default_factory=dict)
    blocking: BlockingStats = field(default_factory=BlockingStats)
    cluster: ClusterStats = field(default_factory=ClusterStats)
    timings: dict[str, float] = field(default_factory=dict)

    @property
    def total_time(self) -> float:
        return sum(self.timings.values())

    @property
    def n_not_found(self) -> int:
        return max(self.n_queries - self.n_found, 0)

    def lines(self) -> list[str]:
        """Resumen legible, una idea por línea."""
        if self.mode == "deduplicate":
            out = [f"registros            {self.n_records:,}"]
        else:
            out = [
                f"consultas            {self.n_queries:,}",
                f"catálogo             {self.n_catalog:,}",
            ]
        out += [
            f"bloqueo              {self.blocking.summary()}",
            f"pares evaluados      {self.n_evaluated:,}",
        ]
        if self.vetoed:
            out.append("descartados por veto")
            for rule, count in self.vetoed.most_common():
                out.append(f"    {rule:34} {count:,}")
        out.append(f"pares reportados     {self.n_reported:,}")
        for band, count in self.by_band.items():
            out.append(f"    {band:34} {count:,}")
        if self.mode == "deduplicate":
            out.append(f"agrupamiento         {self.cluster.summary()}")
        else:
            out.append(f"consultas con algo   {self.n_found:,}")
            out.append(f"consultas sin nada   {self.n_not_found:,}")
        out.append("tiempos")
        for phase, seconds in self.timings.items():
            out.append(f"    {phase:34} {seconds:.2f} s")
        return out


@dataclass
class RunResult:
    """Resultado completo de una ejecución."""

    profile: Profile
    records: list[Record]
    pairs: list[Pair]
    groups: list[Group]
    stats: RunStats
    context: ScoringContext
    mode: str = "deduplicate"
    catalog: list[Record] = field(default_factory=list)
    """El segundo archivo, cuando lo hay. Vacío al limpiar un solo catálogo."""
    queries: list[QueryResult] = field(default_factory=list)
    """Lo encontrado para cada consulta, cuando se cruzan dos archivos.

    Al limpiar un catálogo el resultado son grupos: *estas filas son la misma
    cosa*. Al cruzar dos es otra pregunta —*¿a qué corresponde esta fila allá?*—
    y la respuesta va por consulta, con sus candidatos ordenados."""
    rejected: list[Pair] = field(default_factory=list)
    """Una muestra de los pares que algún veto descartó.

    Sin esto, un veto mal calibrado es invisible: descarta pares en silencio y
    nadie llega a verlos nunca. Se guardan unos pocos ejemplos **de cada regla**
    —no los primeros que aparezcan— porque lo que sirve para calibrar es ver
    qué está descartando cada una."""

    def rejected_by(self, rule: str) -> list[Pair]:
        """Los ejemplos guardados de un veto concreto."""
        return [
            p
            for p in self.rejected
            if (p.explanation.veto_applied or None) and p.explanation.veto_applied.rule == rule
        ]

    @property
    def is_cross(self) -> bool:
        """¿Esta ejecución cruzó dos archivos?"""
        return self.mode != "deduplicate"

    @property
    def by_key(self) -> dict[str, Record]:
        """Todos los registros de la ejecución, por su identidad (``uid``).

        Es lo que usan los pares: al cruzar dos archivos la clave sola no
        identifica a nadie, porque las dos fuentes pueden repetirla."""
        merged = {r.uid: r for r in self.catalog}
        merged.update({r.uid: r for r in self.records})
        return merged

    def found(self) -> list[QueryResult]:
        """Las consultas que sí encontraron algo."""
        return [q for q in self.queries if q.found]

    def not_found(self) -> list[QueryResult]:
        """Las consultas que no encontraron nada. Suele ser el resultado buscado."""
        return [q for q in self.queries if not q.found]

    def band_of(self, score: float) -> str:
        """En qué franja cae un puntaje, según los umbrales del perfil."""
        t = self.profile.thresholds
        if score >= t.safe_duplicate:
            return "duplicado_seguro"
        if score >= t.review:
            return "revisar"
        return "dudoso"


class Engine:
    """Ejecuta el proceso completo sobre un conjunto de datos."""

    #: Cuántos ejemplos se conservan de cada veto. Suficientes para hacerse una
    #: idea, pocos para no cargar la memoria en un catálogo grande.
    MAX_REJECTED_PER_RULE = 25

    def __init__(
        self,
        profile: Profile,
        progress: ProgressCallback | None = None,
        keep_rejected: int | None = None,
    ) -> None:
        self.profile = profile
        self.progress = progress or (lambda phase, done, total: None)
        self.builder = RecordBuilder(profile)
        self.candidates = CandidateGenerator(profile)
        self.keep_rejected = (
            self.MAX_REJECTED_PER_RULE if keep_rejected is None else keep_rejected
        )

    # -- API ----------------------------------------------------------------

    def run(
        self,
        rows: Iterable[Mapping[str, Any]],
        other: Iterable[Mapping[str, Any]] | None = None,
        *,
        prepared: Sequence[Record] | None = None,
        prepared_other: Sequence[Record] | None = None,
    ) -> RunResult:
        """Ejecuta lo que pida el perfil. Es la puerta de entrada normal.

        El modo lo decide el perfil, no quien llama: así la misma orden sirve
        para limpiar un catálogo, cruzarlo con el de un proveedor o preguntarle
        si ya tiene algo, y lo que cambia es un renglón del archivo de
        configuración.

        ``prepared`` y ``prepared_other`` permiten entregar los registros ya
        normalizados en lugar de las filas —lo que hace la caché del proyecto—.
        El motor no pregunta de dónde salieron: quien los pasa se hace cargo de
        que correspondan a estos datos y a este perfil.
        """
        mode = self.profile.mode
        if mode == "deduplicate":
            if other is not None:
                raise RunError(
                    "El perfil está en modo 'deduplicate' y solo trabaja con un archivo. "
                    "Para cruzar dos, cambia 'mode' a 'link' o a 'search'."
                )
            return self.deduplicate(rows, prepared=prepared)
        if other is None:
            raise RunError(
                f"El perfil está en modo '{mode}' y necesita dos archivos: "
                "el que se consulta y el catálogo contra el que se busca."
            )
        cruzar = self.link if mode == "link" else self.search
        return cruzar(rows, other, prepared=prepared, prepared_catalog=prepared_other)

    def deduplicate(
        self,
        rows: Iterable[Mapping[str, Any]],
        *,
        prepared: Sequence[Record] | None = None,
    ) -> RunResult:
        """Un conjunto contra sí mismo: prepara, compara y agrupa.

        El resultado trae todo lo necesario para revisar."""
        stats = RunStats(mode="deduplicate")

        with _timed(stats, "preparar"):
            records = self._prepare(rows, prepared)
            stats.n_records = len(records)
            self.progress("preparar", len(records), len(records))

        with _timed(stats, "contexto"):
            context = build_context(records, self.profile)

        with _timed(stats, "bloquear"):
            pairs_index, blocking = self.candidates.generate(records)
            stats.blocking = blocking
            self.progress("bloquear", len(pairs_index), len(pairs_index))

        scorer = Scorer(self.profile, context)
        threshold = self.profile.thresholds.minimum_report
        reported: list[Pair] = []
        rejected: list[Pair] = []
        kept_per_rule: Counter[str] = Counter()

        with _timed(stats, "comparar"):
            total = len(pairs_index)
            for done, (i, j) in enumerate(pairs_index, start=1):
                pair = scorer.evaluate(records[i], records[j])
                stats.n_evaluated += 1
                applied = pair.explanation.veto_applied
                if applied is not None:
                    stats.vetoed[applied.rule] += 1
                    if kept_per_rule[applied.rule] < self.keep_rejected:
                        kept_per_rule[applied.rule] += 1
                        rejected.append(pair)
                    continue
                if pair.score >= threshold:
                    reported.append(pair)
                if done % 5000 == 0:
                    self.progress("comparar", done, total)
            self.progress("comparar", total, total)

        reported.sort(key=lambda p: -p.score)
        stats.n_reported = len(reported)

        by_key = {r.key: r for r in records}
        with _timed(stats, "agrupar"):
            groups, cluster_stats = build_groups(reported, by_key, self.profile)
            stats.cluster = cluster_stats
            self.progress("agrupar", len(groups), len(groups))

        result = RunResult(
            profile=self.profile,
            records=records,
            pairs=reported,
            groups=groups,
            stats=stats,
            context=context,
            mode="deduplicate",
            rejected=rejected,
        )
        stats.by_band = _count_bands(reported, result)
        return result

    # -- cruzar dos archivos -------------------------------------------------

    def link(
        self,
        left_rows: Iterable[Mapping[str, Any]],
        right_rows: Iterable[Mapping[str, Any]],
        *,
        prepared: Sequence[Record] | None = None,
        prepared_catalog: Sequence[Record] | None = None,
    ) -> RunResult:
        """Cruza dos archivos: a qué corresponde cada fila del primero en el segundo.

        Es el caso de la lista de un proveedor contra el catálogo propio, o del
        archivo de una planta contra el de otra. Nunca compara dos filas del
        mismo lado: no se está limpiando ninguno de los dos, se están
        emparejando.
        """
        return self._cross(
            left_rows, right_rows, mode="link",
            prepared=prepared, prepared_catalog=prepared_catalog,
        )

    def search(
        self,
        query_rows: Iterable[Mapping[str, Any]],
        catalog_rows: Iterable[Mapping[str, Any]],
        *,
        prepared: Sequence[Record] | None = None,
        prepared_catalog: Sequence[Record] | None = None,
    ) -> RunResult:
        """Consultas puntuales contra un catálogo: *¿ya existe esto?*

        Mecánicamente es lo mismo que ``link``; lo que cambia es la escala y la
        intención. Aquí las consultas son pocas —a veces una— y lo que se busca
        muchas veces es confirmar que **no** está, antes de dar de alta algo
        nuevo. Por eso las consultas sin resultado también salen en el informe.
        """
        return self._cross(
            query_rows, catalog_rows, mode="search",
            prepared=prepared, prepared_catalog=prepared_catalog,
        )

    def _cross(
        self,
        query_rows: Iterable[Mapping[str, Any]],
        catalog_rows: Iterable[Mapping[str, Any]],
        mode: str,
        prepared: Sequence[Record] | None = None,
        prepared_catalog: Sequence[Record] | None = None,
    ) -> RunResult:
        """Motor común de los dos modos que cruzan dos archivos."""
        stats = RunStats(mode=mode)
        spec = self.profile.search

        with _timed(stats, "preparar"):
            queries = self._prepare(query_rows, prepared, source=QUERY_SOURCE)
            catalog = self._prepare(catalog_rows, prepared_catalog, source=CATALOG_SOURCE)
            stats.n_queries = stats.n_records = len(queries)
            stats.n_catalog = len(catalog)
            self.progress("preparar", len(queries) + len(catalog), len(queries) + len(catalog))

        with _timed(stats, "contexto"):
            # La rareza se mide sobre los dos lados juntos: una palabra que es
            # común en el catálogo lo sigue siendo cuando llega en una consulta.
            context = build_context(queries + catalog, self.profile)

        with _timed(stats, "bloquear"):
            pairs_index, blocking = self.candidates.generate_across(queries, catalog)
            stats.blocking = blocking
            self.progress("bloquear", len(pairs_index), len(pairs_index))

        scorer = Scorer(self.profile, context)
        found: dict[int, list[Pair]] = {}
        rejected: list[Pair] = []
        kept_per_rule: Counter[str] = Counter()

        with _timed(stats, "comparar"):
            total = len(pairs_index)
            for done, (q, c) in enumerate(pairs_index, start=1):
                pair = scorer.evaluate(queries[q], catalog[c])
                stats.n_evaluated += 1
                applied = pair.explanation.veto_applied
                if applied is not None:
                    stats.vetoed[applied.rule] += 1
                    if kept_per_rule[applied.rule] < self.keep_rejected:
                        kept_per_rule[applied.rule] += 1
                        rejected.append(pair)
                    continue
                if pair.score >= spec.minimum_score:
                    found.setdefault(q, []).append(pair)
                if done % 5000 == 0:
                    self.progress("comparar", done, total)
            self.progress("comparar", total, total)

        with _timed(stats, "resolver"):
            results: list[QueryResult] = []
            reported: list[Pair] = []
            for position, record in enumerate(queries):
                matches = sorted(found.get(position, ()), key=lambda p: -p.score)
                matches = matches[: spec.top_n] if spec.top_n > 0 else matches
                if not matches and not spec.include_not_found:
                    continue
                results.append(QueryResult(query=record.uid, matches=matches))
                reported.extend(matches)
            stats.n_found = sum(1 for q in results if q.found)
            stats.n_reported = len(reported)
            self.progress("resolver", len(results), len(results))

        result = RunResult(
            profile=self.profile,
            records=queries,
            pairs=reported,
            groups=[],
            stats=stats,
            context=context,
            mode=mode,
            catalog=catalog,
            queries=results,
            rejected=rejected,
        )
        stats.by_band = _count_bands(reported, result)
        return result

    # -- preparación --------------------------------------------------------

    def _prepare(
        self,
        rows: Iterable[Mapping[str, Any]],
        prepared: Sequence[Record] | None,
        source: str = "",
    ) -> list[Record]:
        """Normaliza las filas, salvo que ya se las den normalizadas.

        Es el punto por donde entra la caché del proyecto sin que el motor
        tenga que saber que existe un archivo, una base de datos ni una
        ventana. Lo que sí comprueba es que lo que le dan corresponda a lo que
        le dijeron: unos registros de otro archivo darían un resultado
        aparentemente normal y completamente falso.
        """
        if prepared is None:
            return list(self.builder.build_many(rows, source=source))

        if isinstance(rows, Sized) and len(rows) != len(prepared):
            raise RunError(
                f"Se entregaron {len(prepared):,} registros ya preparados para "
                f"{len(rows):,} filas. No son los mismos datos."
            )
        # El origen lo pone el motor, que es quien sabe de qué lado viene cada
        # cosa. Si el registro ya trae uno, se respeta.
        return [
            r if r.source or not source else replace(r, source=source) for r in prepared
        ]

    # -- comparación puntual ------------------------------------------------

    def compare(self, left: Record, right: Record, records: Sequence[Record] | None = None) -> Pair:
        """Evalúa un solo par, para el laboratorio de reglas.

        Si se le pasa el conjunto completo, calcula el contexto de rareza para
        que el resultado coincida exactamente con el de una ejecución normal.
        """
        context = build_context(records, self.profile) if records else ScoringContext()
        return Scorer(self.profile, context).evaluate(left, right)


def _count_bands(pairs: Sequence[Pair], result: RunResult) -> dict[str, int]:
    counter: Counter[str] = Counter(result.band_of(p.score) for p in pairs)
    return {band: counter.get(band, 0) for band in ("duplicado_seguro", "revisar", "dudoso")}


class _timed:
    """Mide cuánto tarda una fase y lo anota en las estadísticas."""

    def __init__(self, stats: RunStats, phase: str) -> None:
        self.stats = stats
        self.phase = phase

    def __enter__(self) -> "_timed":
        self.start = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.stats.timings[self.phase] = time.perf_counter() - self.start
