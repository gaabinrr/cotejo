"""Generación de pares candidatos.

Construye un índice invertido por cada estrategia de bloqueo declarada y
propone como candidatos los registros que comparten alguna clave. Los bloques
demasiado grandes se descartan y se reportan: un bloque de cinco mil registros
no aporta información, solo cuesta tiempo, y casi siempre delata una clave mal
elegida.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Iterable, Sequence

from ..model import FieldRole, PartitionScope, Record
from ..profile import BlockingSpec, Profile
from ..registry import BLOCKERS

__all__ = ["BlockingStats", "BlockIndex", "CandidateGenerator", "default_blocking"]


@dataclass
class BlockIndex:
    """Un índice invertido sobre un conjunto de registros.

    Separarlo de la generación de pares es lo que permite indexar un catálogo
    una sola vez y luego preguntarle por registros de otro archivo: es la
    diferencia entre limpiar un catálogo y buscar dentro de él.
    """

    postings: dict[str, list[int]] = field(default_factory=dict)
    dropped: list[tuple[str, int]] = field(default_factory=list)
    size: int = 0

    def lookup(self, keys: Iterable[str]) -> set[int]:
        """Las posiciones que comparten alguna clave con las dadas."""
        out: set[int] = set()
        for key in keys:
            out.update(self.postings.get(key, ()))
        return out

    @property
    def keys(self) -> int:
        return len(self.postings)


@dataclass
class BlockingStats:
    """Qué hizo el bloqueo, en números."""

    strategies: int = 0
    keys: int = 0
    dropped_blocks: list[tuple[str, int]] = field(default_factory=list)
    candidate_pairs: int = 0
    total_possible_pairs: int = 0
    filtered_by_partition: int = 0

    @property
    def reduction(self) -> float:
        """Qué proporción de las comparaciones posibles nos ahorramos."""
        if not self.total_possible_pairs:
            return 0.0
        return 1.0 - self.candidate_pairs / self.total_possible_pairs

    def summary(self) -> str:
        return (
            f"{self.candidate_pairs:,} pares candidatos de "
            f"{self.total_possible_pairs:,} posibles "
            f"({self.reduction:.2%} evitados) · "
            f"{self.keys:,} claves · {len(self.dropped_blocks)} bloques descartados"
        )


def default_blocking(profile: Profile) -> list[BlockingSpec]:
    """Bloqueo razonable deducido de los roles, cuando el perfil no declara uno.

    Permite que un perfil mínimo funcione sin que su autor tenga que entender
    todavía qué es el bloqueo. En cuanto declara el suyo, este se ignora.
    """
    specs: list[BlockingSpec] = []
    for spec in profile.fields:
        if spec.role is FieldRole.CODE:
            specs.append(BlockingSpec(blocker="prefix", column=spec.column, params={"n": 4}))
            specs.append(BlockingSpec(blocker="suffix", column=spec.column, params={"n": 4}))
            specs.append(
                BlockingSpec(blocker="feature", column=spec.column, params={"feature": "strong_ids"})
            )
            specs.append(
                BlockingSpec(
                    blocker="feature", column=spec.column, params={"feature": "canonical_codes"}
                )
            )
        elif spec.role is FieldRole.TEXT:
            specs.append(BlockingSpec(blocker="token", column=spec.column))
    return specs


class CandidateGenerator:
    """Propone qué pares vale la pena comparar."""

    def __init__(self, profile: Profile) -> None:
        self.profile = profile
        self.specs = profile.blocking or default_blocking(profile)
        self._partitions = [
            spec
            for spec in profile.fields
            if spec.role is FieldRole.PARTITION and spec.scope is not PartitionScope.IGNORE
        ]

    # -- claves -------------------------------------------------------------

    def keys_for(self, record: Record) -> list[str]:
        """Todas las claves de bloqueo de un registro, con su estrategia."""
        out: list[str] = []
        for index, spec in enumerate(self.specs):
            params = dict(spec.params)
            if spec.column:
                params.setdefault("column", spec.column)
            if spec.feature:
                params.setdefault("feature", spec.feature)
            for key in BLOCKERS.call(spec.blocker, record, **params):
                if key:
                    out.append(f"{index}:{spec.blocker}:{key}{self._partition_suffix(record)}")
        return out

    def _partition_suffix(self, record: Record) -> str:
        """Encierra la clave dentro de su partición cuando el alcance lo pide.

        Con alcance ``within`` basta con meter el valor de la partición en la
        clave: los registros de tiendas distintas dejan de encontrarse, sin
        pagar el coste de generarlos y descartarlos después.
        """
        parts = [
            record.norm(spec.column)
            for spec in self._partitions
            if spec.scope is PartitionScope.WITHIN
        ]
        return ("@" + "|".join(parts)) if parts else ""

    def _crosses_partition(self, left: Record, right: Record) -> bool:
        """Con alcance ``across``, solo interesan los pares de particiones distintas."""
        for spec in self._partitions:
            if spec.scope is not PartitionScope.ACROSS:
                continue
            a, b = left.norm(spec.column), right.norm(spec.column)
            if a and b and a == b:
                return False
        return True

    # -- índice -------------------------------------------------------------

    def build_index(
        self, records: Sequence[Record], max_block_size: int | None = None
    ) -> BlockIndex:
        """Indexa un conjunto de registros por sus claves de bloqueo.

        Los bloques que superan el tope se apartan aquí, una sola vez, en lugar
        de descubrirse al generar cada par.
        """
        limit = max_block_size if max_block_size is not None else self.profile.max_block_size
        index = BlockIndex(size=len(records))
        for position, record in enumerate(records):
            for key in self.keys_for(record):
                index.postings.setdefault(key, []).append(position)

        for key, members in list(index.postings.items()):
            if len(members) > limit:
                index.dropped.append((key, len(members)))
                del index.postings[key]
        return index

    # -- generación ---------------------------------------------------------

    def generate(
        self, records: Sequence[Record], max_block_size: int | None = None
    ) -> tuple[list[tuple[int, int]], BlockingStats]:
        """Devuelve los pares candidatos como índices dentro de ``records``."""
        stats = BlockingStats(strategies=len(self.specs))
        n = len(records)
        stats.total_possible_pairs = n * (n - 1) // 2

        index = self.build_index(records, max_block_size)
        stats.keys = index.keys + len(index.dropped)
        stats.dropped_blocks = list(index.dropped)

        pairs: set[tuple[int, int]] = set()
        for members in index.postings.values():
            if len(members) < 2:
                continue
            for a, b in combinations(sorted(members), 2):
                pairs.add((a, b))

        if any(spec.scope is PartitionScope.ACROSS for spec in self._partitions):
            kept = set()
            for a, b in pairs:
                if self._crosses_partition(records[a], records[b]):
                    kept.add((a, b))
                else:
                    stats.filtered_by_partition += 1
            pairs = kept

        ordered = sorted(pairs)
        stats.candidate_pairs = len(ordered)
        return ordered, stats

    def generate_across(
        self,
        queries: Sequence[Record],
        catalog: Sequence[Record],
        max_block_size: int | None = None,
    ) -> tuple[list[tuple[int, int]], BlockingStats]:
        """Pares entre dos conjuntos distintos: cada consulta contra el catálogo.

        Nunca se comparan dos registros del mismo lado. Es la diferencia entre
        limpiar un catálogo —donde cualquiera puede ser duplicado de cualquiera—
        y cruzarlo con otro, donde lo que se pregunta es a qué corresponde cada
        fila del primero dentro del segundo.
        """
        stats = BlockingStats(strategies=len(self.specs))
        stats.total_possible_pairs = len(queries) * len(catalog)

        index = self.build_index(catalog, max_block_size)
        stats.keys = index.keys + len(index.dropped)
        stats.dropped_blocks = list(index.dropped)

        pairs: list[tuple[int, int]] = []
        for position, record in enumerate(queries):
            encontrados = index.lookup(self.keys_for(record))
            for other in sorted(encontrados):
                if self._partitions and not self._allowed(record, catalog[other]):
                    stats.filtered_by_partition += 1
                    continue
                pairs.append((position, other))

        stats.candidate_pairs = len(pairs)
        return pairs, stats

    def _allowed(self, left: Record, right: Record) -> bool:
        """¿Este par respeta el alcance declarado para las particiones?"""
        for spec in self._partitions:
            a, b = left.norm(spec.column), right.norm(spec.column)
            if not a or not b:
                continue
            if spec.scope is PartitionScope.WITHIN and a != b:
                return False
            if spec.scope is PartitionScope.ACROSS and a == b:
                return False
        return True
