"""Medir qué tan bien funciona un perfil.

Sobre datos sintéticos se conoce la respuesta: el generador dice qué parejas
sembró como duplicados y cuáles como trampas. Comparar lo detectado con esa
verdad convierte "creo que funciona bien" en dos números concretos.

Las dos preguntas son distintas y conviene no mezclarlas:

* **Recuperación** — de los duplicados que había, ¿cuántos encontró?
* **Trampas caídas** — de las parejas que se parecen pero no son el mismo,
  ¿en cuántas se equivocó?

Un sistema que dice "sí" a todo tiene recuperación perfecta y cae en todas las
trampas. Por eso las trampas del generador importan tanto como los duplicados.

Las parejas que el sistema juntó y que el generador no sembró se reportan
aparte, sin llamarlas errores: en un catálogo sintético dos filas pueden
parecerse por casualidad, y acusar al sistema de eso sería injusto.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Sequence

from .core.engine import RunResult
from .samples import SeededPair

__all__ = ["Evaluation", "evaluate", "grouped_pairs"]


@dataclass
class Evaluation:
    """El resultado de contrastar lo detectado con la verdad sembrada."""

    duplicates_seeded: int = 0
    duplicates_found: int = 0
    traps_seeded: int = 0
    traps_fallen: int = 0
    pairs_grouped: int = 0
    unseeded_grouped: int = 0
    missed: list[SeededPair] = field(default_factory=list)
    fallen: list[SeededPair] = field(default_factory=list)

    @property
    def recall(self) -> float:
        """De los duplicados que había, cuántos encontró."""
        return self.duplicates_found / self.duplicates_seeded if self.duplicates_seeded else 0.0

    @property
    def trap_rate(self) -> float:
        """De las trampas que había, en cuántas cayó."""
        return self.traps_fallen / self.traps_seeded if self.traps_seeded else 0.0

    @property
    def precision(self) -> float:
        """De lo que afirmó y podemos juzgar, cuánto acertó.

        Solo entran las parejas cuya respuesta conocemos: los duplicados
        sembrados y las trampas. Las coincidencias fortuitas del generador se
        quedan fuera porque no sabemos qué son.
        """
        juzgables = self.duplicates_found + self.traps_fallen
        return self.duplicates_found / juzgables if juzgables else 0.0

    def lines(self) -> list[str]:
        return [
            f"duplicados sembrados      {self.duplicates_seeded:,}",
            f"  encontrados             {self.duplicates_found:,}  ({self.recall:.0%})",
            f"  perdidos                {len(self.missed):,}",
            f"trampas sembradas         {self.traps_seeded:,}",
            f"  cayó en                 {self.traps_fallen:,}  ({self.trap_rate:.0%})",
            f"precisión                 {self.precision:.0%}",
            f"parejas agrupadas         {self.pairs_grouped:,}",
            f"  de ellas, no sembradas  {self.unseeded_grouped:,}",
        ]


def grouped_pairs(result: RunResult) -> set[frozenset[str]]:
    """Todas las parejas que quedaron juntas en algún grupo.

    Estar en el mismo grupo *es* la afirmación del sistema: da igual si el par
    se evaluó directamente o si entraron juntos por encadenarse con un tercero.
    """
    pairs: set[frozenset[str]] = set()
    for group in result.groups:
        miembros = [group.canonical, *group.members]
        for a, b in combinations(miembros, 2):
            pairs.add(frozenset((a, b)))
    return pairs


def evaluate(result: RunResult, seeded: Sequence[SeededPair]) -> Evaluation:
    """Contrasta el resultado con las parejas que el generador sembró."""
    agrupadas = grouped_pairs(result)
    evaluation = Evaluation(pairs_grouped=len(agrupadas))

    conocidas: set[frozenset[str]] = set()
    for pair in seeded:
        conocidas.add(pair.key)
        juntas = pair.key in agrupadas
        if pair.kind == "duplicado":
            evaluation.duplicates_seeded += 1
            if juntas:
                evaluation.duplicates_found += 1
            else:
                evaluation.missed.append(pair)
        elif pair.kind == "trampa":
            evaluation.traps_seeded += 1
            if juntas:
                evaluation.traps_fallen += 1
                evaluation.fallen.append(pair)

    evaluation.unseeded_grouped = len(agrupadas - conocidas)
    return evaluation
