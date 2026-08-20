"""Construcción de registros: de una fila cruda a un :class:`Record`.

Es el puente entre el archivo del usuario y el motor. Aplica, columna por
columna, la normalización y la extracción que el perfil declara, y guarda el
resultado junto al valor original.

Los pipelines se compilan una sola vez, al construir el ``RecordBuilder``, y se
reutilizan para todas las filas. En un catálogo de cientos de miles de
registros esa diferencia se nota.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Iterator, Mapping, Sequence

from .model import FieldRole, Record, Trace
from .normalize import NormalizationPipeline
from .profile import ExtractorSpec, FieldSpec, Profile
from .registry import EXTRACTORS

__all__ = ["ColumnPlan", "RecordBuilder"]


@dataclass(frozen=True)
class ColumnPlan:
    """Todo lo que hay que hacerle a una columna, ya resuelto."""

    spec: FieldSpec
    pipeline: NormalizationPipeline
    extractors: tuple[ExtractorSpec, ...]

    @property
    def column(self) -> str:
        return self.spec.column

    @property
    def role(self) -> FieldRole:
        return self.spec.role


class RecordBuilder:
    """Convierte filas en registros según un perfil."""

    def __init__(self, profile: Profile) -> None:
        self.profile = profile
        self._plans: tuple[ColumnPlan, ...] = tuple(
            ColumnPlan(
                spec=field,
                pipeline=field.pipeline(),
                extractors=tuple(field.extraction_steps()),
            )
            for field in profile.fields
        )
        self._by_column = {p.column: p for p in self._plans}
        self._key_column = profile.key_field.column

    # -- introspección ------------------------------------------------------

    @property
    def plans(self) -> tuple[ColumnPlan, ...]:
        return self._plans

    def plan(self, column: str) -> ColumnPlan:
        try:
            return self._by_column[column]
        except KeyError:
            disponibles = ", ".join(self._by_column)
            raise KeyError(
                f"El perfil no declara la columna '{column}'. Declara: {disponibles}"
            ) from None

    def missing_columns(self, available: Iterable[str]) -> list[str]:
        """Columnas que el perfil espera y el archivo no trae.

        Se reporta antes de procesar: es el error más común al estrenar un
        perfil sobre un archivo nuevo, y conviene detectarlo de inmediato.
        """
        present = set(available)
        return [p.column for p in self._plans if p.column not in present]

    # -- construcción -------------------------------------------------------

    def build(
        self, row: Mapping[str, Any], *, fallback_key: str | None = None, source: str = ""
    ) -> Record:
        """Normaliza y extrae rasgos de una fila."""
        raw = {p.column: row.get(p.column) for p in self._plans}
        key = _as_key(row.get(self._key_column), fallback_key)

        normalized: dict[str, str] = {}
        features: dict[str, dict[str, Any]] = {}

        for plan in self._plans:
            if plan.role is FieldRole.DISPLAY and not plan.pipeline:
                normalized[plan.column] = ""
                continue
            value = plan.pipeline.apply(row.get(plan.column))
            normalized[plan.column] = value
            if not plan.extractors:
                continue
            extracted: dict[str, Any] = {}
            for spec in plan.extractors:
                extracted[spec.feature_name] = EXTRACTORS.call(
                    spec.extractor, value, **spec.params
                )
            features[plan.column] = extracted

        return Record(
            key=key, raw=raw, normalized=normalized, features=features, source=source
        )

    def build_many(
        self, rows: Iterable[Mapping[str, Any]], *, source: str = ""
    ) -> Iterator[Record]:
        """Procesa un flujo de filas. Genera perezosamente: no carga todo en memoria."""
        for i, row in enumerate(rows, start=1):
            yield self.build(row, fallback_key=str(i), source=source)

    # -- explicabilidad -----------------------------------------------------

    def trace(self, column: str, value: Any) -> Trace:
        """Traza de normalización de un valor suelto, para el laboratorio de reglas."""
        return self.plan(column).pipeline.trace(value)

    def features_of(self, column: str, normalized_value: str) -> dict[str, Any]:
        """Rasgos que se extraerían de un valor ya normalizado."""
        plan = self.plan(column)
        return {
            spec.feature_name: EXTRACTORS.call(spec.extractor, normalized_value, **spec.params)
            for spec in plan.extractors
        }


def _as_key(value: Any, fallback: str | None) -> str:
    """La clave siempre es texto; una fila sin clave usa su número de orden."""
    if value is None or value == "":
        if fallback is None:
            raise ValueError("La fila no tiene valor en el campo clave y no hay respaldo.")
        return fallback
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def duplicate_keys(records: Sequence[Record]) -> list[str]:
    """Claves repetidas, que casi siempre indican un mapeo de campos equivocado."""
    seen: set[str] = set()
    repeated: set[str] = set()
    for record in records:
        if record.key in seen:
            repeated.add(record.key)
        seen.add(record.key)
    return sorted(repeated)
