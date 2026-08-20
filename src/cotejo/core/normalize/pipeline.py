"""Encadenado de reglas de normalización, con traza opcional.

La traza es lo que hace auditable a una normalización agresiva: en lugar de
explicar en prosa qué le pasa a los datos, el sistema lo muestra paso a paso
sobre el dato real de quien lo usa.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator, Sequence

from ..model import Trace, TraceStep
from ..registry import NORMALIZERS

__all__ = ["NormalizationStep", "NormalizationPipeline"]


@dataclass(frozen=True)
class NormalizationStep:
    """Una regla con sus parámetros, tal como la declara el perfil."""

    rule: str
    params: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def parse(cls, spec: "str | dict[str, Any] | NormalizationStep") -> "NormalizationStep":
        """Acepta las tres formas en que el perfil puede declarar un paso.

        ``trim`` · ``{rule: trim}`` · ``{rule: strip_accents, params: {...}}``
        """
        if isinstance(spec, NormalizationStep):
            return spec
        if isinstance(spec, str):
            return cls(rule=spec)
        if isinstance(spec, dict):
            if "rule" not in spec:
                raise ValueError(f"Falta la clave 'rule' en el paso: {spec!r}")
            return cls(rule=str(spec["rule"]), params=dict(spec.get("params") or {}))
        raise TypeError(f"No sé interpretar el paso de normalización: {spec!r}")


class NormalizationPipeline:
    """Secuencia ordenada de reglas aplicada a un mismo campo."""

    def __init__(self, steps: Sequence[NormalizationStep] = ()) -> None:
        self._steps: tuple[NormalizationStep, ...] = tuple(steps)
        # Validación temprana: un nombre mal escrito falla al construir el
        # pipeline, no a la mitad de un proceso de veinte minutos.
        for step in self._steps:
            info = NORMALIZERS.get(step.rule)
            NORMALIZERS._check_params(info, step.params)

    @classmethod
    def from_spec(
        cls, specs: Iterable["str | dict[str, Any] | NormalizationStep"] | None
    ) -> "NormalizationPipeline":
        """Construye el pipeline desde la lista declarada en el perfil."""
        return cls([NormalizationStep.parse(s) for s in (specs or [])])

    # -- ejecución ----------------------------------------------------------

    def apply(self, value: Any) -> str:
        """Aplica todas las reglas y devuelve el resultado."""
        current = _as_text(value)
        for step in self._steps:
            current = NORMALIZERS.call(step.rule, current, **step.params)
        return current

    def trace(self, value: Any) -> Trace:
        """Aplica todas las reglas registrando el valor antes y después de cada una."""
        source = _as_text(value)
        current = source
        steps: list[TraceStep] = []
        for i, step in enumerate(self._steps, start=1):
            before = current
            current = NORMALIZERS.call(step.rule, current, **step.params)
            steps.append(
                TraceStep(
                    index=i,
                    rule=step.rule,
                    params=dict(step.params),
                    before=before,
                    after=current,
                )
            )
        return Trace(source=source, steps=tuple(steps), result=current)

    # -- protocolo ----------------------------------------------------------

    @property
    def steps(self) -> tuple[NormalizationStep, ...]:
        return self._steps

    def __len__(self) -> int:
        return len(self._steps)

    def __iter__(self) -> Iterator[NormalizationStep]:
        return iter(self._steps)

    def __repr__(self) -> str:
        nombres = " -> ".join(s.rule for s in self._steps) or "(vacío)"
        return f"<NormalizationPipeline {nombres}>"


def _as_text(value: Any) -> str:
    """Convierte a texto tolerando nulos y números.

    Los lectores de CSV y de Excel devuelven ``None``, ``NaN`` o números según
    la celda; el pipeline no debería tener que enterarse.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, float):
        # NaN de pandas/openpyxl: no es igual a sí mismo.
        if value != value:
            return ""
        if value.is_integer():
            return str(int(value))
    return str(value)
