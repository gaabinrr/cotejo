"""Perfilado de columnas y sugerencia de perfil.

Cuando alguien carga un archivo por primera vez, lo último que quiere es
enfrentarse a un formulario en blanco. Este módulo mira los datos y propone un
punto de partida: qué papel juega cada columna y qué perfil tendría sentido.

La propuesta nunca es la última palabra —la persona que conoce el dominio
corrige lo que haga falta— pero cambia por completo la primera impresión de la
herramienta. Y cada sugerencia viene con su razón escrita, para que corregirla
sea una decisión informada y no un tanteo.

No depende de Qt ni de nada gráfico: la interfaz lo consume, pero también la
línea de comandos y las pruebas.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from ..core.cluster import parse_date
from ..core.extract.extractors import dimensions as extract_dimensions
from ..core.extract.extractors import measures as extract_measures
from ..core.model import FieldRole, PartitionScope
from ..core.profile import (
    BlockingSpec,
    BonusSpec,
    FieldSpec,
    Profile,
    ProfileMeta,
    RescueSpec,
    ScoringSpec,
    SignalSpec,
    ThresholdsSpec,
    VetoSpec,
)
from .readers import Table

__all__ = ["ColumnProfile", "profile_column", "profile_table", "suggest_profile"]

#: Cuántos valores se examinan como mucho. Con unos miles la forma de una
#: columna ya es evidente, y el perfilado debe sentirse instantáneo.
SAMPLE_SIZE = 5000

_NUMBER = re.compile(r"^-?\d+(?:[.,]\d+)?$")

#: Un código admite espacios internos: el mismo identificador se captura con
#: guiones, con espacios o junto, y reconocer esas variantes es justamente el
#: trabajo de la herramienta. Lo que lo separa de una descripción no es el
#: espacio, sino que traiga dígitos y sea corto.
#:
#: La lista incluye los caracteres que aparecen en identificadores reales: la
#: arroba de un correo, los paréntesis de un teléfono, el más de un prefijo
#: internacional. Un correo es un código, y tratarlo como texto libre
#: desperdicia la señal más fiable de una cartera de clientes.
_CODE_LIKE = re.compile(r"^[A-Za-z0-9(+][A-Za-z0-9\-_./#&@+() ]*$")

#: Nombres que delatan el papel de una columna. Se comparan sin acentos ni
#: mayúsculas, y como palabra completa.
_NAME_HINTS: dict[FieldRole, tuple[str, ...]] = {
    FieldRole.KEY: ("id", "folio", "clave", "key", "rowid", "registro", "consecutivo", "num"),
    FieldRole.PARTITION: (
        "centro", "tienda", "planta", "sucursal", "almacen", "bodega", "pais",
        "region", "zona", "sede", "site", "store", "plant", "warehouse",
    ),
    FieldRole.DATE: ("fecha", "alta", "creado", "created", "date", "registro"),
    FieldRole.QUANTITY: (
        "existencia", "stock", "cantidad", "precio", "costo", "importe", "qty",
        "quantity", "price", "amount",
    ),
    FieldRole.MEASURE: (
        "presentacion", "medida", "tamano", "dimension", "dimensiones", "peso",
        "volumen", "size", "measure",
    ),
    FieldRole.CODE: (
        "sku", "codigo", "referencia", "clave", "parte", "isbn", "rfc", "ean",
        "upc", "serie", "part", "code", "reference",
    ),
    FieldRole.TEXT: (
        "descripcion", "nombre", "texto", "detalle", "titulo", "razon",
        "description", "name", "title",
    ),
}

_ACCENTS = str.maketrans("áéíóúñÁÉÍÓÚÑ", "aeiounAEIOUN")


@dataclass
class ColumnProfile:
    """Lo que se puede saber de una columna con solo mirarla."""

    name: str
    n_values: int = 0
    n_missing: int = 0
    n_distinct: int = 0
    min_length: int = 0
    max_length: int = 0
    mean_length: float = 0.0
    with_spaces: float = 0.0
    with_digits: float = 0.0
    digit_ratio: float = 0.0
    numeric: float = 0.0
    date_like: float = 0.0
    measure_like: float = 0.0
    code_like: float = 0.0
    samples: list[str] = field(default_factory=list)
    suggested_role: FieldRole = FieldRole.DISPLAY
    confidence: float = 0.0
    reason: str = ""

    @property
    def ratio_missing(self) -> float:
        total = self.n_values + self.n_missing
        return self.n_missing / total if total else 0.0

    @property
    def ratio_distinct(self) -> float:
        return self.n_distinct / self.n_values if self.n_values else 0.0

    @property
    def unique(self) -> bool:
        return self.n_values > 0 and self.n_distinct == self.n_values

    def describe(self) -> str:
        return (
            f"{self.name}: {self.n_values} valores, {self.n_distinct} distintos, "
            f"{self.ratio_missing:.0%} vacíos, longitud media {self.mean_length:.0f}"
        )


# ---------------------------------------------------------------------------
# Perfilado
# ---------------------------------------------------------------------------


def profile_column(name: str, values: Iterable[Any], sample_size: int = SAMPLE_SIZE) -> ColumnProfile:
    """Mide una columna y propone qué papel juega."""
    profile = ColumnProfile(name=name)
    texts: list[str] = []
    counter: Counter[str] = Counter()

    for raw in values:
        if len(texts) >= sample_size:
            break
        text = "" if raw is None else str(raw).strip()
        if not text:
            profile.n_missing += 1
            continue
        texts.append(text)
        counter[text] += 1

    profile.n_values = len(texts)
    profile.n_distinct = len(counter)
    profile.samples = [t for t, _ in counter.most_common(5)]

    if not texts:
        profile.reason = "la columna está vacía"
        return profile

    lengths = [len(t) for t in texts]
    profile.min_length = min(lengths)
    profile.max_length = max(lengths)
    profile.mean_length = sum(lengths) / len(lengths)

    total = len(texts)
    profile.with_spaces = sum(1 for t in texts if " " in t) / total
    profile.with_digits = sum(1 for t in texts if any(c.isdigit() for c in t)) / total
    caracteres = sum(len(t) for t in texts) or 1
    profile.digit_ratio = sum(1 for t in texts for c in t if c.isdigit()) / caracteres
    profile.numeric = sum(1 for t in texts if _NUMBER.match(t)) / total
    profile.date_like = sum(1 for t in texts if parse_date(t) is not None) / total
    profile.measure_like = sum(
        1 for t in texts if extract_measures(t.upper()) or extract_dimensions(t.upper())
    ) / total
    profile.code_like = sum(1 for t in texts if _CODE_LIKE.match(t)) / total

    role, confidence, reason = _suggest_role(profile)
    profile.suggested_role = role
    profile.confidence = confidence
    profile.reason = reason
    return profile


def _normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", name.translate(_ACCENTS).lower())


def _name_suggests(name: str, role: FieldRole) -> bool:
    words = set(_normalize_name(name).split())
    return bool(words & set(_NAME_HINTS.get(role, ())))


def _suggest_role(p: ColumnProfile) -> tuple[FieldRole, float, str]:
    """Decide el rol más probable de una columna, con su razón.

    El orden importa. Las señales inequívocas van primero —una columna que se
    lee como fecha es una fecha— y las ambiguas al final. Entre las ambiguas,
    el nombre de la columna desempata: quien la nombró sabía qué guardaba.
    """
    # Fecha: o los valores se leen como fecha, o el nombre lo anuncia.
    if p.date_like >= 0.8:
        return FieldRole.DATE, 0.95, f"el {p.date_like:.0%} de los valores se lee como fecha"
    if p.date_like >= 0.5 and _name_suggests(p.name, FieldRole.DATE):
        return FieldRole.DATE, 0.8, "el nombre y el contenido apuntan a una fecha"

    # Clave: todos los valores distintos y el nombre lo confirma.
    if p.unique and _name_suggests(p.name, FieldRole.KEY):
        return FieldRole.KEY, 0.95, "todos los valores son distintos y el nombre parece de identificador"

    # Medida: cifra con unidad o dimensión reconocible.
    if p.measure_like >= 0.6:
        return FieldRole.MEASURE, 0.9, f"el {p.measure_like:.0%} trae una medida o una dimensión"
    if p.measure_like >= 0.3 and _name_suggests(p.name, FieldRole.MEASURE):
        return FieldRole.MEASURE, 0.75, "el nombre y el contenido apuntan a una medida"

    # Partición: se comprueba antes que la cantidad, porque un código de planta
    # o de tienda suele ser numérico y no por eso es una cantidad.
    if _repeats_a_lot(p) and _name_suggests(p.name, FieldRole.PARTITION):
        return FieldRole.PARTITION, 0.8, f"solo {p.n_distinct} valores distintos y el nombre indica una ubicación"

    # Cantidad: numérico puro que no identifica nada.
    if p.numeric >= 0.9 and not p.unique:
        return FieldRole.QUANTITY, 0.85, "son números y se repiten: parece una cantidad, no un identificador"
    if p.numeric >= 0.8 and _name_suggests(p.name, FieldRole.QUANTITY):
        return FieldRole.QUANTITY, 0.8, "el nombre y el contenido apuntan a una cantidad"

    # Un puñado de valores cortos que se repiten es un atributo, por mucho que
    # cada uno parezca un código. Los códigos identifican, y para eso tienen que
    # ser muchos: una columna con ocho valores distintos describe una categoría.
    #
    # La excepción son las frases: en un catálogo grande la misma descripción
    # aparece cientos de veces y sigue siendo una descripción.
    parece_frase = p.with_spaces >= 0.5 and p.mean_length >= 15
    if p.n_distinct <= 12 and p.ratio_distinct <= 0.5 and not parece_frase:
        return FieldRole.ATTRIBUTE, 0.75, f"solo {p.n_distinct} valores distintos: parece un atributo"

    # Código: corto y muy variado, por dos caminos distintos.
    #
    #   · Sin espacios —un correo, una URL, un SKU pegado— es un identificador
    #     aunque no traiga un solo dígito.
    #   · Con espacios, hace falta que sea mayoritariamente cifras: así un
    #     teléfono escrito "342 206 3529" entra, y una descripción no.
    #
    # Sin esta segunda condición, cualquier frase corta pasaría por código.
    sin_espacios = p.with_spaces <= 0.1
    mayormente_cifras = p.with_digits >= 0.5 and p.digit_ratio >= 0.3
    if (
        p.code_like >= 0.9
        and p.ratio_distinct >= 0.3
        and p.mean_length <= 40
        and (sin_espacios or mayormente_cifras)
    ):
        confianza = 0.9 if _name_suggests(p.name, FieldRole.CODE) else 0.7
        motivo = (
            "valores variados y sin espacios: parece un identificador"
            if sin_espacios
            else "valores cortos, variados y con muchas cifras: parece un código"
        )
        return FieldRole.CODE, confianza, motivo

    # Texto: frases. No se exige variedad —en un catálogo grande la misma
    # descripción se repite cientos de veces y sigue siendo una descripción—
    # pero sí que sea texto: un teléfono escrito con espacios tiene espacios y
    # longitud suficiente, y no es una descripción de nada.
    if p.with_spaces >= 0.5 and p.mean_length >= 10 and p.digit_ratio < 0.4:
        confianza = 0.9 if _name_suggests(p.name, FieldRole.TEXT) else 0.75
        return FieldRole.TEXT, confianza, "frases con espacios: parece una descripción"

    # Atributo: pocos valores distintos que se repiten mucho.
    if _repeats_a_lot(p):
        return FieldRole.ATTRIBUTE, 0.7, f"solo {p.n_distinct} valores distintos que se repiten: parece un atributo"

    if p.unique:
        return FieldRole.KEY, 0.5, "todos los valores son distintos, podría servir de identificador"

    # Último recurso. Un valor corto se propone como atributo, que al menos
    # participa en la comparación; uno largo se deja fuera para no ensuciarla.
    if p.mean_length <= 20:
        return FieldRole.ATTRIBUTE, 0.4, "no encaja con claridad; se propone como atributo, revísalo"
    return FieldRole.DISPLAY, 0.3, "texto largo y sin forma reconocible; se mostrará sin comparar"


def _repeats_a_lot(p: ColumnProfile) -> bool:
    """¿Los valores se repiten lo bastante como para ser categorías?

    Se exigen las dos cosas —pocos valores distintos **y** que se repitan— para
    que un archivo de siete filas no haga parecer categórica a una columna que
    en realidad es un identificador.
    """
    return p.n_distinct <= 50 and p.ratio_distinct <= 0.5


def profile_table(table: Table | Sequence[dict[str, Any]], columns: Sequence[str] | None = None) -> list[ColumnProfile]:
    """Perfila todas las columnas de una tabla."""
    if isinstance(table, Table):
        names = list(columns or table.columns)
        rows: Sequence[dict[str, Any]] = table.rows
    else:
        rows = list(table)
        names = list(columns or (rows[0].keys() if rows else []))
    return [profile_column(name, (row.get(name) for row in rows)) for name in names]


# ---------------------------------------------------------------------------
# Perfil sugerido
# ---------------------------------------------------------------------------


def suggest_profile(
    table: Table | Sequence[dict[str, Any]], name: str = "mi_perfil"
) -> tuple[Profile, list[ColumnProfile]]:
    """Arma un perfil completo y funcional a partir de los datos.

    No es un esqueleto vacío: trae normalización, bloqueo, señales, vetos y
    umbrales coherentes con los roles detectados. La idea es que la primera
    ejecución sea posible sin escribir una sola línea de configuración, y que
    ajustar venga después, viendo resultados.
    """
    profiles = profile_table(table)
    profiles = _ensure_single_key(profiles)

    fields = [
        FieldSpec(
            column=p.name,
            role=p.suggested_role,
            description=p.reason,
            # Explícito aunque coincida con el valor por omisión: así queda a la
            # vista en el YAML que restringir por partición es una decisión que
            # está ahí para tomarse.
            scope=PartitionScope.IGNORE,
        )
        for p in profiles
    ]

    by_name = {p.name: p for p in profiles}
    by_role: dict[FieldRole, list[str]] = {}
    for p in profiles:
        by_role.setdefault(p.suggested_role, []).append(p.name)

    codes = by_role.get(FieldRole.CODE, [])
    texts = by_role.get(FieldRole.TEXT, [])
    attributes = by_role.get(FieldRole.ATTRIBUTE, [])
    measures = by_role.get(FieldRole.MEASURE, [])

    blocking: list[BlockingSpec] = []
    signals: list[SignalSpec] = []
    vetoes: list[VetoSpec] = []
    rescues: list[RescueSpec] = []

    for column in codes:
        blocking.append(BlockingSpec(blocker="feature", column=column, feature="canonical_codes"))
        blocking.append(BlockingSpec(blocker="feature", column=column, feature="strong_ids"))
        blocking.append(BlockingSpec(blocker="prefix", column=column, params={"n": 6}))
        signals.append(
            SignalSpec(
                name=f"mismo_codigo_{column}",
                comparator="shared_token",
                column=column,
                feature="canonical_codes",
                points=50,
            )
        )
        signals.append(
            SignalSpec(
                name=f"codigo_parecido_{column}",
                comparator="levenshtein",
                column=column,
                threshold=0.88,
                points=35,
            )
        )
        # Los vetos de código correlativo no se proponen sobre columnas cuyos
        # valores son números únicos: eso es un consecutivo de alta, y ahí
        # "el siguiente número" es la norma, no una señal de que sean cosas
        # distintas. Aplicarlos a ciegas descartaría el catálogo entero.
        if not _is_running_number(by_name.get(column)):
            vetoes.append(VetoSpec(rule="sequential_suffix", params={"column": column}))
            vetoes.append(VetoSpec(rule="segment_numeric_divergence", params={"column": column}))

    # Compartir el código canónico es evidencia fuerte: si además los textos
    # divergen en algún número, casi siempre es un artefacto de cómo se separó
    # la descripción ("140 GR" contra "140G"), no una diferencia real.
    for column in codes:
        rescues.append(
            RescueSpec(
                when_signals=[f"mismo_codigo_{column}"],
                neutralizes=["exclusive_numeric_token"],
                reason=(
                    f"el código canónico de '{column}' coincide: la divergencia "
                    "numérica del texto es de tokenización, no de producto"
                ),
            )
        )

    for column in texts:
        blocking.append(BlockingSpec(blocker="token", column=column))
        signals.append(
            SignalSpec(
                name=f"texto_parecido_{column}",
                comparator="tfidf_cosine",
                column=column,
                threshold=0.6,
                points=35,
            )
        )
        vetoes.append(VetoSpec(rule="exclusive_numeric_token", params={"column": column}))

    for column in attributes:
        signals.append(
            SignalSpec(name=f"mismo_{column}", comparator="exact", column=column, points=10)
        )
        vetoes.append(VetoSpec(rule="attribute_differs", params={"column": column}))

    for column in measures:
        vetoes.append(VetoSpec(rule="measure_differs", params={"column": column}))
        vetoes.append(VetoSpec(rule="unit_differs", params={"column": column}))

    if not blocking and texts:
        blocking.append(BlockingSpec(blocker="token", column=texts[0]))

    profile = Profile(
        meta=ProfileMeta(
            name=name,
            description=(
                "Perfil propuesto automáticamente a partir de los datos. Los umbrales "
                "son generosos a propósito, para que veas candidatos y puedas ajustar "
                "viendo resultados. Revisa los roles antes de confiar en la salida."
            ),
        ),
        fields=fields,
        blocking=blocking,
        vetoes=vetoes,
        rescues=rescues,
        scoring=ScoringSpec(signals=signals, bonuses=[BonusSpec(when_signals=2, points=5)]),
        # Umbrales deliberadamente generosos. Un perfil recién nacido debe
        # mostrar candidatos para que se pueda ajustar viendo resultados; subir
        # el corte es fácil, adivinar qué se perdió no lo es.
        thresholds=ThresholdsSpec(safe_duplicate=85, review=65, minimum_report=45),
    )
    return profile, profiles


def _is_running_number(profile: ColumnProfile | None) -> bool:
    """¿La columna es un consecutivo (números que nunca se repiten)?"""
    return bool(profile and profile.numeric >= 0.9 and profile.unique)


def _ensure_single_key(profiles: list[ColumnProfile]) -> list[ColumnProfile]:
    """El perfil exige exactamente un campo clave; aquí se garantiza.

    Si ninguna columna se propuso como clave, gana la primera con todos los
    valores distintos. Si no hay ninguna, se marca la primera columna y se dice
    por qué: es mejor una clave imperfecta que un perfil que no carga.
    """
    keys = [p for p in profiles if p.suggested_role is FieldRole.KEY]

    if len(keys) == 1:
        return profiles

    if len(keys) > 1:
        for extra in keys[1:]:
            extra.suggested_role = FieldRole.CODE
            extra.confidence = min(extra.confidence, 0.6)
            extra.reason = "también es único, pero ya hay una clave: se trata como código"
        return profiles

    for p in profiles:
        if p.unique:
            p.suggested_role = FieldRole.KEY
            p.confidence = 0.6
            p.reason = "no había ninguna columna de identificador, y esta no repite valores"
            return profiles

    if profiles:
        first = profiles[0]
        first.suggested_role = FieldRole.KEY
        first.confidence = 0.2
        first.reason = "ninguna columna sirve de identificador; revisa esta asignación"
    return profiles
