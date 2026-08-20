"""Modelo de datos del núcleo.

Estas estructuras son el vocabulario común de todo el sistema: las produce el
motor y las consumen la CLI, la interfaz gráfica y los exportadores. Son
deliberadamente simples (dataclasses, sin dependencias) para que puedan
serializarse y probarse sin infraestructura.

Convención del proyecto: los identificadores están en inglés; la documentación
y los mensajes dirigidos a la persona usuaria, en español.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

# ---------------------------------------------------------------------------
# Roles de campo
# ---------------------------------------------------------------------------


class FieldRole(str, Enum):
    """Rol semántico que la persona usuaria asigna a cada columna.

    Es el corazón del diseño: el motor no conoce nombres de columnas de ningún
    dominio, solo roles. Un catálogo industrial y un inventario de abarrotes se
    describen con el mismo vocabulario.
    """

    KEY = "key"
    """Identificador único de la fila. Obligatorio. No se compara."""

    CODE = "code"
    """Identificador estructurado legible por máquina (SKU, part number, ISBN)."""

    TEXT = "text"
    """Descripción en lenguaje natural."""

    ATTRIBUTE = "attribute"
    """Atributo discreto que distingue variantes (color, talla, voltaje)."""

    MEASURE = "measure"
    """Magnitud con unidad (355 ML, 40x20 MM, M8x40)."""

    QUANTITY = "quantity"
    """Cantidad numérica informativa (existencia, precio)."""

    DATE = "date"
    """Antigüedad del registro; sirve para elegir el registro canónico."""

    PARTITION = "partition"
    """Divide el universo de comparación (centro, tienda, país)."""

    DISPLAY = "display"
    """Solo se muestra en los resultados; no participa en el cálculo."""


class MissingPolicy(str, Enum):
    """Qué hacer cuando un campo está vacío en alguno de los dos registros."""

    NEUTRAL = "neutral"
    """No aporta ni resta. Es el comportamiento por defecto."""

    PENALIZE = "penalize"
    """Resta puntos: la ausencia de dato se considera evidencia en contra."""

    DISCARD = "discard"
    """Descarta el par por completo."""


class PartitionScope(str, Enum):
    """Cómo usar un campo de partición al generar pares."""

    WITHIN = "within"
    """Solo se comparan registros de la misma partición."""

    ACROSS = "across"
    """Solo se comparan registros de particiones distintas."""

    IGNORE = "ignore"
    """La partición no restringe la generación de pares."""


# ---------------------------------------------------------------------------
# Trazas de normalización
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TraceStep:
    """Un paso de normalización, con el valor antes y después de aplicarlo."""

    index: int
    rule: str
    params: dict[str, Any]
    before: str
    after: str

    @property
    def changed(self) -> bool:
        """¿La regla modificó el valor?"""
        return self.before != self.after


@dataclass(frozen=True)
class Trace:
    """Traza completa de la normalización de un valor.

    Es lo que alimenta ``explain()``: permite mostrar exactamente qué le hizo
    el sistema a un dato y por qué el resultado es el que es.
    """

    source: str
    steps: tuple[TraceStep, ...]
    result: str

    @property
    def changed_steps(self) -> tuple[TraceStep, ...]:
        """Solo los pasos que efectivamente modificaron el valor."""
        return tuple(s for s in self.steps if s.changed)


# ---------------------------------------------------------------------------
# Registros
# ---------------------------------------------------------------------------


@dataclass
class Record:
    """Una fila del conjunto de datos, ya procesada.

    ``raw`` conserva siempre el valor original: nunca se pierde el dato de
    entrada, igual que en el sistema original cada columna sobrevivía junto a
    su versión normalizada.
    """

    key: str
    raw: dict[str, Any] = field(default_factory=dict)
    normalized: dict[str, str] = field(default_factory=dict)
    features: dict[str, dict[str, Any]] = field(default_factory=dict)
    source: str = ""
    """De qué archivo salió, cuando se cruzan dos.

    Vacío al limpiar un solo catálogo, que es el caso habitual. Al cruzar dos
    archivos deja de estar vacío porque dos filas de orígenes distintos pueden
    traer la misma clave sin ser la misma cosa."""

    @property
    def uid(self) -> str:
        """Identidad dentro de una ejecución, ya sin ambigüedad de origen.

        Es lo que viaja en los pares. Cuando hay un solo archivo coincide con
        la clave; cuando hay dos, la clave sola no basta para saber de quién se
        habla."""
        return f"{self.source}:{self.key}" if self.source else self.key

    def norm(self, column: str, default: str = "") -> str:
        """Valor normalizado de una columna."""
        return self.normalized.get(column, default)

    def feature(self, column: str, name: str, default: Any = None) -> Any:
        """Rasgo extraído de una columna (``tokens``, ``measures``, ...)."""
        return self.features.get(column, {}).get(name, default)

    def all_features(self, name: str) -> list[Any]:
        """Todos los valores de un rasgo, en todas las columnas que lo tengan."""
        out: list[Any] = []
        for by_name in self.features.values():
            value = by_name.get(name)
            if value:
                out.extend(value if isinstance(value, list) else [value])
        return out


# ---------------------------------------------------------------------------
# Señales, vetos y pares  (se usan a partir de la fase 2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Signal:
    """Evidencia a favor de que dos registros sean el mismo."""

    name: str
    column: str
    comparator: str
    score: float
    threshold: float | None
    points: float
    active: bool

    def describe(self) -> str:
        marca = "si" if self.active else "no"
        umbral = "" if self.threshold is None else f" (umbral {self.threshold:.2f})"
        return (
            f"[{marca}] {self.comparator}({self.column}) = {self.score:.2f}"
            f"{umbral} -> {self.points:+.0f}"
        )


@dataclass(frozen=True)
class VetoResult:
    """Resultado de evaluar un veto sobre un par.

    Un veto anula el par sin importar cuánto puntaje haya acumulado. Es la
    generalización de los discriminadores duros del sistema original.
    """

    applies: bool
    reason: str = ""
    rule: str = ""


@dataclass
class Explanation:
    """Por qué un par obtuvo el veredicto que obtuvo."""

    signals: list[Signal] = field(default_factory=list)
    bonuses: list[tuple[str, float]] = field(default_factory=list)
    vetoes_evaluated: list[VetoResult] = field(default_factory=list)
    rescues: list[str] = field(default_factory=list)
    raw_score: float = 0.0
    final_score: float = 0.0

    @property
    def veto_applied(self) -> VetoResult | None:
        for v in self.vetoes_evaluated:
            if v.applies:
                return v
        return None


@dataclass
class Pair:
    """Dos registros evaluados como posible duplicado."""

    left: str
    right: str
    score: float
    explanation: Explanation = field(default_factory=Explanation)

    @property
    def rejected(self) -> bool:
        return self.explanation.veto_applied is not None


@dataclass
class QueryResult:
    """Lo que se encontró para un registro consultado.

    Es la forma que toma el resultado cuando no se está limpiando un catálogo
    sino preguntándole algo: *¿existe ya este material?*, *¿a qué corresponde
    esta fila del proveedor?*. La respuesta no es un grupo, es una lista de
    candidatos ordenados, que puede estar vacía — y que esté vacía es una
    respuesta, no un fallo.
    """

    query: str
    matches: list["Pair"] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return bool(self.matches)

    @property
    def best(self) -> "Pair | None":
        return self.matches[0] if self.matches else None

    @property
    def best_score(self) -> float:
        return self.matches[0].score if self.matches else 0.0

    def candidates(self) -> list[str]:
        """Las claves de los candidatos, del mejor al peor."""
        return [m.right for m in self.matches]


@dataclass
class Group:
    """Conjunto de registros considerados el mismo elemento."""

    group_id: int
    canonical: str
    members: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)

    @property
    def size(self) -> int:
        return len(self.members) + 1
