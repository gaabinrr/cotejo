"""Aprender de lo revisado.

Cada vez que alguien confirma o rechaza un par deja un dato etiquetado. Con
unos cuantos se pueden responder dos preguntas que antes solo tenían respuesta
por intuición:

* **¿Dónde conviene poner el corte?** Con los puntajes y los veredictos a la
  vista, se puede calcular qué precisión y qué recuperación da cada umbral, en
  lugar de moverlo a ojo.
* **¿Qué regla se equivoca?** Si un veto descarta pares que la persona confirmó
  como duplicados, ese veto está mal calibrado para estos datos. Si una señal
  se activa sobre todo en los pares que se rechazan, no está informando.

Nada de esto sustituye el criterio de quien conoce el dominio: son
observaciones sobre lo que ya decidió, no instrucciones.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Sequence

__all__ = [
    "LabelledPair",
    "ThresholdPoint",
    "ThresholdSuggestion",
    "RuleDiagnosis",
    "suggest_threshold",
    "diagnose_rules",
    "MIN_DECISIONS",
]

#: Por debajo de esta cantidad de decisiones, cualquier conclusión es ruido.
MIN_DECISIONS = 12


@dataclass(frozen=True)
class LabelledPair:
    """Un par con lo que dijo el sistema y lo que dijo la persona."""

    score: float | None
    confirmed: bool
    veto: str = ""
    signals: tuple[str, ...] = ()


@dataclass(frozen=True)
class ThresholdPoint:
    """Qué pasaría si el corte estuviera aquí."""

    threshold: float
    kept: int
    correct: int
    missed: int

    @property
    def precision(self) -> float:
        return self.correct / self.kept if self.kept else 0.0

    @property
    def recall(self) -> float:
        total = self.correct + self.missed
        return self.correct / total if total else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0


@dataclass
class ThresholdSuggestion:
    """Qué corte conviene, según lo que se ha revisado."""

    current: float
    suggested: float | None = None
    points: list[ThresholdPoint] = field(default_factory=list)
    decisions_used: int = 0
    reason: str = ""

    @property
    def enough_evidence(self) -> bool:
        return self.decisions_used >= MIN_DECISIONS

    def point_at(self, threshold: float) -> ThresholdPoint | None:
        return next((p for p in self.points if p.threshold == threshold), None)

    def lines(self) -> list[str]:
        if not self.enough_evidence:
            return [
                f"decisiones revisadas   {self.decisions_used}",
                f"hacen falta al menos   {MIN_DECISIONS} para decir algo con sentido",
            ]
        out = [f"corte actual           {self.current:.0f}"]
        actual = self.point_at(self.current)
        if actual:
            out.append(
                f"  con él, aciertas     {actual.precision:.0%} y encuentras {actual.recall:.0%}"
            )
        if self.suggested is not None and self.suggested != self.current:
            sugerido = self.point_at(self.suggested)
            out.append(f"corte sugerido         {self.suggested:.0f}")
            if sugerido:
                out.append(
                    f"  con él, acertarías   {sugerido.precision:.0%} y encontrarías "
                    f"{sugerido.recall:.0%}"
                )
        out.append(self.reason)
        return out


def suggest_threshold(
    labelled: Sequence[LabelledPair], current: float, step: float = 5.0
) -> ThresholdSuggestion:
    """Propone dónde poner el corte, mirando lo que ya se revisó.

    Se recorre cada corte candidato y se cuenta qué pasaría con él: cuántos
    pares quedarían dentro, cuántos de esos la persona confirmó, y cuántos
    confirmados se perderían por quedar debajo. El corte propuesto es el que
    mejor equilibra ambas cosas.

    Solo entran los pares con puntaje: los que un veto descartó nunca llegaron
    a tener uno, y su problema no se arregla moviendo un umbral.
    """
    usables = [p for p in labelled if p.score is not None]
    suggestion = ThresholdSuggestion(current=current, decisions_used=len(usables))
    if len(usables) < MIN_DECISIONS:
        suggestion.reason = (
            "Revisa unos cuantos pares más y esta sugerencia empezará a significar algo."
        )
        return suggestion

    confirmados = sum(1 for p in usables if p.confirmed)
    if confirmados == 0:
        suggestion.reason = "Todo lo revisado se rechazó: no hay nada que el corte pueda salvar."
        return suggestion

    candidatos = sorted({round(t, 2) for t in _candidates(usables, step)})
    for threshold in candidatos:
        dentro = [p for p in usables if (p.score or 0) >= threshold]
        correctos = sum(1 for p in dentro if p.confirmed)
        perdidos = confirmados - correctos
        suggestion.points.append(
            ThresholdPoint(
                threshold=threshold, kept=len(dentro), correct=correctos, missed=perdidos
            )
        )

    mejor = max(suggestion.points, key=lambda p: (p.f1, p.threshold))
    suggestion.suggested = mejor.threshold

    actual = suggestion.point_at(current)
    if actual is None or mejor.threshold == current:
        suggestion.reason = "El corte actual es el que mejor equilibra aciertos y cobertura."
    elif mejor.threshold > current:
        suggestion.reason = (
            "Subir el corte quitaría de en medio pares que vienes rechazando, "
            "sin perder casi ninguno de los que confirmas."
        )
    else:
        suggestion.reason = (
            "Bajar el corte recuperaría duplicados que hoy quedan fuera, "
            "y por lo revisado no traería mucho ruido."
        )
    return suggestion


def _candidates(labelled: Sequence[LabelledPair], step: float) -> list[float]:
    """Los cortes que vale la pena probar: la rejilla más los puntajes reales."""
    grid = [float(t) for t in range(0, 101, int(step))]
    reales = [round(p.score or 0) for p in labelled]
    return grid + [float(r) for r in reales]


# ---------------------------------------------------------------------------
# Diagnóstico de reglas
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RuleDiagnosis:
    """Una observación sobre una regla, a partir de lo revisado."""

    kind: str        # "veto" | "señal"
    rule: str
    times_seen: int
    against: int     # veces que contradijo a la persona
    message: str

    @property
    def rate(self) -> float:
        return self.against / self.times_seen if self.times_seen else 0.0


def diagnose_rules(
    labelled: Sequence[LabelledPair], min_observations: int = 3, tolerance: float = 0.25
) -> list[RuleDiagnosis]:
    """Busca reglas que contradicen sistemáticamente a quien revisa.

    Dos preguntas distintas:

    * Un **veto** falla cuando descarta pares que la persona confirmó como
      duplicados. Es el error caro: descarta en silencio y nadie lo ve.
    * Una **señal** falla cuando se activa sobre todo en los pares que se
      rechazan. No está aportando evidencia; está sumando ruido.

    ``tolerance`` es cuánto desacuerdo se admite antes de decir nada: ninguna
    regla acierta siempre, y señalar la primera discrepancia sería insufrible.
    """
    out: list[RuleDiagnosis] = []

    vetos_vistos: Counter[str] = Counter()
    vetos_contra: Counter[str] = Counter()
    for pair in labelled:
        if not pair.veto:
            continue
        vetos_vistos[pair.veto] += 1
        if pair.confirmed:
            vetos_contra[pair.veto] += 1

    for rule, vistos in vetos_vistos.items():
        contra = vetos_contra[rule]
        if vistos < min_observations or contra == 0:
            continue
        proporcion = contra / vistos
        if proporcion <= tolerance:
            continue
        out.append(
            RuleDiagnosis(
                kind="veto",
                rule=rule,
                times_seen=vistos,
                against=contra,
                message=(
                    f"«{rule}» descartó {contra} de {vistos} pares que después confirmaste "
                    "como duplicados. Revisa sus parámetros, o añade un rescate para el caso "
                    "que se le escapa."
                ),
            )
        )

    señales_vistas: Counter[str] = Counter()
    señales_contra: Counter[str] = Counter()
    for pair in labelled:
        if pair.veto:
            continue
        for signal in pair.signals:
            señales_vistas[signal] += 1
            if not pair.confirmed:
                señales_contra[signal] += 1

    for rule, vistas in señales_vistas.items():
        contra = señales_contra[rule]
        if vistas < min_observations:
            continue
        proporcion = contra / vistas
        if proporcion < 0.75:
            continue
        out.append(
            RuleDiagnosis(
                kind="señal",
                rule=rule,
                times_seen=vistas,
                against=contra,
                message=(
                    f"«{rule}» se activó en {vistas} pares y rechazaste {contra}. "
                    "Está sumando puntos donde no hay evidencia: bájale el peso o súbele "
                    "el umbral."
                ),
            )
        )

    return sorted(out, key=lambda d: -d.rate)
