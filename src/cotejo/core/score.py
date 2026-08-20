"""Puntaje: de dos registros a un número con su explicación.

El orden de evaluación no es casual. Primero los vetos, que son baratos y
descartan la mayoría de los candidatos; solo después las señales, que implican
medir distancias. Y si un veto se activa pero el perfil declara un rescate que
podría neutralizarlo, entonces sí se calculan las señales necesarias para
decidir.

Cada par sale de aquí con la lista completa de lo que se evaluó: qué señales se
activaron y con cuánto, qué vetos se comprobaron y cuáles aplicaron. Un número
sin esa lista no sirve para revisar nada.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Sequence

from .model import Explanation, FieldRole, MissingPolicy, Pair, Record, Signal, VetoResult
from .profile import Profile, SignalSpec
from .registry import COMPARATORS, VETOES

__all__ = ["FieldContext", "ScoringContext", "build_context", "Scorer"]


# ---------------------------------------------------------------------------
# Contexto: estadísticas del conjunto de datos
# ---------------------------------------------------------------------------


@dataclass
class FieldContext:
    """Frecuencias de una columna, para los comparadores que pesan por rareza."""

    column: str
    document_frequency: dict[str, int]
    n_documents: int

    def idf(self, token: str) -> float:
        """Cuánto informa un token: mucho si es raro, casi nada si está en todo.

        Se usa la variante suavizada, que nunca devuelve cero ni divide por él.
        """
        frequency = self.document_frequency.get(token.upper(), 0)
        return math.log((1 + self.n_documents) / (1 + frequency)) + 1.0


@dataclass
class ScoringContext:
    """Estadísticas de todo el conjunto, calculadas una sola vez."""

    n_documents: int = 0
    frequencies: dict[str, dict[str, int]] = field(default_factory=dict)

    def for_column(self, column: str) -> FieldContext:
        return FieldContext(
            column=column,
            document_frequency=self.frequencies.get(column, {}),
            n_documents=self.n_documents,
        )


def build_context(records: Sequence[Record], profile: Profile) -> ScoringContext:
    """Cuenta en cuántos registros aparece cada token de cada columna de texto.

    Es lo que permite que ``tfidf_cosine`` sepa que "TORNILLO" no discrimina
    nada en un catálogo de tornillos, sin que nadie tenga que decírselo.
    """
    context = ScoringContext(n_documents=len(records))
    columns = [f.column for f in profile.fields if f.role in (FieldRole.TEXT, FieldRole.CODE)]
    for column in columns:
        counter: Counter[str] = Counter()
        for record in records:
            tokens = record.feature(column, "tokens")
            if tokens is None:
                value = record.norm(column)
                tokens = value.split() if value else []
            counter.update({str(t).upper() for t in tokens})
        context.frequencies[column] = dict(counter)
    return context


# ---------------------------------------------------------------------------
# Evaluación de un par
# ---------------------------------------------------------------------------


class Scorer:
    """Evalúa pares según un perfil."""

    def __init__(self, profile: Profile, context: ScoringContext | None = None) -> None:
        self.profile = profile
        self.context = context or ScoringContext()
        self._signals = profile.scoring.signals
        self._vetoes = [v for v in profile.vetoes if v.enabled]
        self._rescues = profile.rescues
        self._comparator_wants_context = {
            spec.comparator: self._wants_context(spec.comparator) for spec in self._signals
        }
        # Qué vetos podría neutralizar algún rescate: si un veto no está en este
        # conjunto, activarlo cierra el caso sin calcular una sola distancia.
        self._rescuable = {rule for r in self._rescues for rule in r.neutralizes}

    @staticmethod
    def _wants_context(comparator: str) -> bool:
        if not COMPARATORS.has(comparator):
            return False
        return any(p.name == "context" for p in COMPARATORS.get(comparator).params)

    # -- API ----------------------------------------------------------------

    def evaluate(self, left: Record, right: Record) -> Pair:
        """Compara dos registros y devuelve el par con su explicación."""
        explanation = Explanation()

        vetoes = self._run_vetoes(left, right)
        explanation.vetoes_evaluated = vetoes
        applied = {v.rule for v in vetoes if v.applies}

        if applied and not applied.issubset(self._rescuable):
            # Ningún rescate puede levantar este veto: no hace falta medir nada.
            return Pair(left=left.uid, right=right.uid, score=0.0, explanation=explanation)

        signals = self._run_signals(left, right)
        explanation.signals = signals

        if applied:
            rescued, reasons = self._check_rescues(applied, signals)
            explanation.rescues = reasons
            if not rescued:
                return Pair(left=left.uid, right=right.uid, score=0.0, explanation=explanation)
            # El rescate levanta el veto: el par sigue vivo y se puntúa normal.
            explanation.vetoes_evaluated = [
                VetoResult(False, f"{v.reason} (rescatado)", v.rule) if v.applies else v
                for v in vetoes
            ]

        score = self._aggregate(left, right, signals, explanation)
        explanation.final_score = score
        return Pair(left=left.uid, right=right.uid, score=score, explanation=explanation)

    # -- vetos --------------------------------------------------------------

    def _run_vetoes(self, left: Record, right: Record) -> list[VetoResult]:
        results: list[VetoResult] = []
        for spec in self._vetoes:
            result = VETOES.call(spec.rule, left, right, **spec.params)
            if not result.rule:
                result = VetoResult(result.applies, result.reason, spec.rule)
            results.append(result)
        for spec in self.profile.fields:
            if spec.missing is not MissingPolicy.DISCARD:
                continue
            if not left.norm(spec.column) or not right.norm(spec.column):
                results.append(
                    VetoResult(True, f"falta el dato en {spec.column}", f"missing:{spec.column}")
                )
        return results

    def _check_rescues(
        self, applied: set[str], signals: list[Signal]
    ) -> tuple[bool, list[str]]:
        active = {s.name for s in signals if s.active}
        neutralized: set[str] = set()
        reasons: list[str] = []
        for rescue in self._rescues:
            if not rescue.when_signals:
                continue
            if set(rescue.when_signals).issubset(active):
                neutralized |= set(rescue.neutralizes)
                reasons.append(
                    rescue.reason.strip()
                    or f"señales {', '.join(rescue.when_signals)} presentes"
                )
        return applied.issubset(neutralized), reasons

    # -- señales ------------------------------------------------------------

    def _run_signals(self, left: Record, right: Record) -> list[Signal]:
        signals: list[Signal] = []
        for spec in self._signals:
            signals.append(self._evaluate_signal(spec, left, right))
        return signals

    def _evaluate_signal(self, spec: SignalSpec, left: Record, right: Record) -> Signal:
        name = spec.name or f"{spec.comparator}({spec.column})"
        a = self._value(left, spec)
        b = self._value(right, spec)

        params = dict(spec.params)
        if self._comparator_wants_context.get(spec.comparator):
            params.setdefault("context", self.context.for_column(spec.column))

        missing = not _present(a) or not _present(b)
        if missing:
            score = 0.0
        else:
            score = float(COMPARATORS.call(spec.comparator, a, b, **params))

        threshold = 1.0 if spec.threshold is None else spec.threshold
        active = (not missing) and score >= threshold

        points = spec.points if active else 0.0
        if missing:
            policy = self._policy(spec.column)
            if policy is MissingPolicy.PENALIZE:
                points = -abs(spec.points)

        return Signal(
            name=name,
            column=spec.column,
            comparator=spec.comparator,
            score=score,
            threshold=threshold,
            points=points,
            active=active,
        )

    def _value(self, record: Record, spec: SignalSpec) -> Any:
        if spec.feature:
            return record.feature(spec.column, spec.feature) or []
        return record.norm(spec.column)

    def _policy(self, column: str) -> MissingPolicy:
        try:
            return self.profile.field(column).missing
        except Exception:  # pragma: no cover - columna no declarada
            return MissingPolicy.NEUTRAL

    # -- agregación ---------------------------------------------------------

    def _aggregate(
        self, left: Record, right: Record, signals: list[Signal], explanation: Explanation
    ) -> float:
        if self.profile.scoring.mode == "weighted":
            score = self._weighted(left, right, explanation)
        else:
            score = self._additive(signals, explanation)
        explanation.raw_score = score
        return max(0.0, min(self.profile.scoring.cap, score))

    def _additive(self, signals: list[Signal], explanation: Explanation) -> float:
        total = sum(s.points for s in signals)
        active = sum(1 for s in signals if s.active)
        for bonus in self.profile.scoring.bonuses:
            if active >= bonus.when_signals:
                total += bonus.points
                explanation.bonuses.append((f"{bonus.when_signals} señales activas", bonus.points))
        return total

    def _weighted(self, left: Record, right: Record, explanation: Explanation) -> float:
        """Media ponderada de los parecidos, normalizada a 100.

        A diferencia del modo aditivo, aquí no hay umbrales por señal: cada
        columna aporta su parecido crudo multiplicado por su peso. Es más suave
        y más difícil de razonar a mano, pero no exige calibrar puntos.
        """
        weights = dict(self.profile.scoring.weights)
        total_weight = 0.0
        accumulated = 0.0
        for spec in self.profile.fields:
            weight = weights.get(spec.column, spec.weight)
            if not weight or not spec.comparator:
                continue
            a, b = left.norm(spec.column), right.norm(spec.column)
            if not a or not b:
                if spec.missing is MissingPolicy.PENALIZE:
                    total_weight += weight
                continue
            similarity = float(COMPARATORS.call(spec.comparator, a, b))
            accumulated += weight * similarity
            total_weight += weight
            explanation.signals.append(
                Signal(
                    name=f"{spec.comparator}({spec.column})",
                    column=spec.column,
                    comparator=spec.comparator,
                    score=similarity,
                    threshold=None,
                    points=weight * similarity,
                    active=similarity > 0,
                )
            )
        if total_weight == 0:
            return 0.0
        return 100.0 * accumulated / total_weight


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (list, tuple, set)):
        return bool(value)
    return bool(str(value).strip())
