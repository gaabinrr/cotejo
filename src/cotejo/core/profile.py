"""El perfil: la configuración que convierte al motor genérico en tu herramienta.

Un perfil declara qué columnas se comparan, con qué rol, cómo se normalizan,
qué rasgos se extraen, qué heurísticas aplican y dónde están los cortes. Es el
producto principal de quien conoce el dominio, y por eso es un archivo de texto
versionable y no una pantalla de opciones perdida en un menú.

El perfil se valida al cargarse: un nombre de regla mal escrito falla de
inmediato y con un mensaje que dice qué reglas sí existen, en lugar de romper a
la mitad de un proceso largo.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from ..errors import ProfileError
from .model import FieldRole, MissingPolicy, PartitionScope
from .normalize import NormalizationPipeline
from .registry import BLOCKERS, COMPARATORS, EXTRACTORS, NORMALIZERS, VETOES

__all__ = [
    "RuleSpec",
    "ExtractorSpec",
    "FieldSpec",
    "BlockingSpec",
    "VetoSpec",
    "RescueSpec",
    "SignalSpec",
    "BonusSpec",
    "ScoringSpec",
    "ThresholdsSpec",
    "GroupingSpec",
    "SearchSpec",
    "ProfileMeta",
    "Profile",
    "load_profile",
    "DEFAULT_NORMALIZATION",
    "DEFAULT_EXTRACTION",
]


# ---------------------------------------------------------------------------
# Valores por omisión según el rol
# ---------------------------------------------------------------------------

#: Normalización aplicada cuando el campo no declara la suya.
#: Permite que un perfil mínimo funcione, sin renunciar al control:
#: declarar una lista vacía desactiva la normalización por completo.
DEFAULT_NORMALIZATION: dict[FieldRole, list[str]] = {
    FieldRole.CODE: [
        "trim", "strip_invisible", "unify_dashes", "uppercase",
        "strip_accents", "collapse_spaces",
    ],
    FieldRole.TEXT: [
        "trim", "strip_invisible", "unify_dashes", "unify_quotes", "uppercase",
        "strip_accents", "collapse_spaces",
    ],
    FieldRole.ATTRIBUTE: ["trim", "uppercase", "strip_accents", "collapse_spaces"],
    FieldRole.MEASURE: [
        "trim", "uppercase", "strip_accents", "decimal_comma_to_dot", "collapse_spaces",
    ],
    FieldRole.PARTITION: ["trim", "uppercase", "collapse_spaces"],
    FieldRole.KEY: ["trim"],
    FieldRole.QUANTITY: ["trim"],
    FieldRole.DATE: ["trim"],
    FieldRole.DISPLAY: [],
}

#: Rasgos extraídos cuando el campo no declara los suyos.
DEFAULT_EXTRACTION: dict[FieldRole, list[str]] = {
    FieldRole.CODE: ["segments", "strong_ids", "canonical_codes", "numeric_tokens"],
    FieldRole.TEXT: ["tokens", "numeric_tokens", "head_word"],
    FieldRole.MEASURE: ["measures", "dimensions"],
    FieldRole.ATTRIBUTE: [],
    FieldRole.PARTITION: [],
    FieldRole.KEY: [],
    FieldRole.QUANTITY: [],
    FieldRole.DATE: [],
    FieldRole.DISPLAY: [],
}


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ---------------------------------------------------------------------------
# Piezas
# ---------------------------------------------------------------------------


class RuleSpec(_Base):
    """Una regla con sus parámetros.

    Admite las tres formas habituales en el YAML::

        normalize: [trim, uppercase]
        normalize: [{ rule: strip_accents }]
        normalize: [{ rule: strip_accents, params: { keep_enye: true } }]
    """

    rule: str
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _accept_plain_string(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"rule": data}
        return data


class ExtractorSpec(_Base):
    """Un extractor y el nombre con el que se guardará su resultado."""

    extractor: str
    params: dict[str, Any] = Field(default_factory=dict)
    store_as: str | None = Field(default=None, alias="as")

    @model_validator(mode="before")
    @classmethod
    def _accept_plain_string(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"extractor": data}
        return data

    @property
    def feature_name(self) -> str:
        return self.store_as or self.extractor


class FieldSpec(_Base):
    """Una columna del archivo con el papel que juega en la comparación.

    ``scope`` solo aplica al rol ``partition``, y por omisión es ``ignore``:
    marcar una columna como partición describe los datos, no restringe la
    comparación. Limitarla a ``within`` o a ``across`` es una decisión
    deliberada, porque cualquiera de las dos hace desaparecer pares.
    """

    column: str
    role: FieldRole
    normalize: list[RuleSpec] | None = None
    extract: list[ExtractorSpec] | None = None
    comparator: str | None = None
    weight: float = 0.0
    missing: MissingPolicy = MissingPolicy.NEUTRAL
    scope: PartitionScope = PartitionScope.IGNORE
    description: str = ""

    def normalization_steps(self) -> list[RuleSpec]:
        """Los pasos declarados, o los del rol si el campo no declara ninguno."""
        if self.normalize is not None:
            return self.normalize
        return [RuleSpec(rule=r) for r in DEFAULT_NORMALIZATION.get(self.role, [])]

    def extraction_steps(self) -> list[ExtractorSpec]:
        """Los extractores declarados, o los del rol si el campo no declara ninguno."""
        if self.extract is not None:
            return self.extract
        return [ExtractorSpec(extractor=e) for e in DEFAULT_EXTRACTION.get(self.role, [])]

    def pipeline(self) -> NormalizationPipeline:
        """Pipeline de normalización listo para aplicar a esta columna."""
        return NormalizationPipeline.from_spec(
            [{"rule": s.rule, "params": s.params} for s in self.normalization_steps()]
        )


class BlockingSpec(_Base):
    """Una estrategia para generar pares candidatos sin comparar todo con todo."""

    blocker: str
    column: str | None = None
    feature: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class VetoSpec(_Base):
    """Una heurística que descarta pares."""

    rule: str
    params: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class RescueSpec(_Base):
    """Condición que neutraliza un veto cuando hay evidencia fuerte en otro lado."""

    when_signals: list[str] = Field(default_factory=list)
    neutralizes: list[str] = Field(default_factory=list)
    reason: str = ""


class SignalSpec(_Base):
    """Una evidencia a favor, con su umbral y su aportación al puntaje."""

    comparator: str
    column: str
    feature: str | None = None
    threshold: float | None = None
    points: float = 0.0
    params: dict[str, Any] = Field(default_factory=dict)
    name: str = ""


class BonusSpec(_Base):
    """Puntos extra por acumular varias evidencias independientes."""

    when_signals: int
    points: float


class ScoringSpec(_Base):
    """Cómo se combina la evidencia en un número."""

    mode: Literal["additive", "weighted"] = "additive"
    signals: list[SignalSpec] = Field(default_factory=list)
    bonuses: list[BonusSpec] = Field(default_factory=list)
    weights: dict[str, float] = Field(default_factory=dict)
    cap: float = 100.0


class ThresholdsSpec(_Base):
    """Los rangos de coincidencia que decide la persona usuaria."""

    safe_duplicate: float = 90.0
    review: float = 70.0
    minimum_report: float = 55.0

    @model_validator(mode="after")
    def _check_order(self) -> "ThresholdsSpec":
        if not (self.minimum_report <= self.review <= self.safe_duplicate):
            raise ValueError(
                "Los umbrales deben ir en orden: "
                "minimum_report <= review <= safe_duplicate "
                f"(recibido {self.minimum_report}, {self.review}, {self.safe_duplicate})"
            )
        return self


class GroupingSpec(_Base):
    """Cómo se arman los grupos a partir de los pares."""

    max_members: int = 3
    regroup_threshold: float = 90.0
    hard_cap: int = 5
    canonical_by: Literal["oldest_date", "lowest_key", "highest_quantity"] = "oldest_date"
    drop_singletons: bool = True


class SearchSpec(_Base):
    """Cuántos candidatos devolver por consulta y desde qué puntaje.

    Solo aplica a los modos ``link`` y ``search``. Son los dos controles que
    de verdad se tocan al buscar: cuántas opciones quiero ver y a partir de qué
    parecido merece la pena enseñármelas.
    """

    top_n: int = 5
    minimum_score: float = 60.0
    include_not_found: bool = True
    """Si las consultas sin ninguna coincidencia aparecen en el resultado.

    Por omisión sí: saber que algo **no** está en el catálogo suele ser
    justamente lo que se fue a averiguar."""


class ProfileMeta(_Base):
    """Quién escribió el perfil, para qué y en qué versión."""

    name: str
    description: str = ""
    author: str = ""
    version: str = "1.0"


# ---------------------------------------------------------------------------
# El perfil
# ---------------------------------------------------------------------------


class Profile(_Base):
    """Configuración completa de una comparación."""

    meta: ProfileMeta
    mode: Literal["deduplicate", "link", "search"] = "deduplicate"
    fields: list[FieldSpec] = Field(default_factory=list)
    blocking: list[BlockingSpec] = Field(default_factory=list)
    max_block_size: int = 500
    vetoes: list[VetoSpec] = Field(default_factory=list)
    rescues: list[RescueSpec] = Field(default_factory=list)
    scoring: ScoringSpec = Field(default_factory=ScoringSpec)
    thresholds: ThresholdsSpec = Field(default_factory=ThresholdsSpec)
    grouping: GroupingSpec = Field(default_factory=GroupingSpec)
    search: SearchSpec = Field(default_factory=SearchSpec)
    plugins: list[str] = Field(default_factory=list)

    # -- validación estructural --------------------------------------------

    @field_validator("fields")
    @classmethod
    def _check_fields(cls, fields: list[FieldSpec]) -> list[FieldSpec]:
        if not fields:
            raise ValueError("El perfil debe declarar al menos un campo.")
        columns = [f.column for f in fields]
        duplicated = {c for c in columns if columns.count(c) > 1}
        if duplicated:
            raise ValueError(
                f"Hay columnas declaradas más de una vez: {', '.join(sorted(duplicated))}"
            )
        keys = [f for f in fields if f.role is FieldRole.KEY]
        if len(keys) != 1:
            encontrados = ", ".join(f.column for f in keys) or "ninguno"
            raise ValueError(
                f"El perfil debe declarar exactamente un campo con rol 'key' "
                f"(encontrados: {encontrados})."
            )
        return fields

    # -- acceso -------------------------------------------------------------

    @property
    def key_field(self) -> FieldSpec:
        """El campo identificador. Su unicidad ya está garantizada."""
        return next(f for f in self.fields if f.role is FieldRole.KEY)

    def field(self, column: str) -> FieldSpec:
        for f in self.fields:
            if f.column == column:
                return f
        disponibles = ", ".join(f.column for f in self.fields)
        raise ProfileError(f"El perfil no declara la columna '{column}'. Declara: {disponibles}")

    def fields_by_role(self, *roles: FieldRole) -> list[FieldSpec]:
        wanted = set(roles)
        return [f for f in self.fields if f.role in wanted]

    def columns(self) -> list[str]:
        return [f.column for f in self.fields]

    # -- validación de reglas ----------------------------------------------

    def validate_rules(self) -> None:
        """Comprueba que todas las reglas nombradas existan en el catálogo.

        Los catálogos que el motor todavía no usa (comparadores, vetos y
        bloqueadores, hasta la fase 2) no exigen que los nombres existan. Así
        el perfil se escribe completo de una vez, y la comprobación se activa
        sola cuando la familia correspondiente se marca como implementada.
        """
        problems: list[str] = []

        for f in self.fields:
            for step in f.normalization_steps():
                if not NORMALIZERS.has(step.rule):
                    problems.append(
                        f"campo '{f.column}': no existe el normalizador '{step.rule}'"
                    )
            for step in f.extraction_steps():
                if not EXTRACTORS.has(step.extractor):
                    problems.append(
                        f"campo '{f.column}': no existe el extractor '{step.extractor}'"
                    )
            if f.comparator and COMPARATORS.implemented and not COMPARATORS.has(f.comparator):
                problems.append(f"campo '{f.column}': no existe el comparador '{f.comparator}'")

        if COMPARATORS.implemented:
            for s in self.scoring.signals:
                if not COMPARATORS.has(s.comparator):
                    problems.append(f"señal: no existe el comparador '{s.comparator}'")
        if VETOES.implemented:
            for v in self.vetoes:
                if not VETOES.has(v.rule):
                    problems.append(f"veto: no existe la regla '{v.rule}'")
        if BLOCKERS.implemented:
            for b in self.blocking:
                if not BLOCKERS.has(b.blocker):
                    problems.append(f"bloqueo: no existe el bloqueador '{b.blocker}'")

        # Las columnas citadas por señales y bloqueo deben existir.
        declared = set(self.columns())
        for s in self.scoring.signals:
            if s.column not in declared:
                problems.append(f"señal: la columna '{s.column}' no está declarada en 'fields'")
        for b in self.blocking:
            if b.column and b.column not in declared:
                problems.append(f"bloqueo: la columna '{b.column}' no está declarada en 'fields'")

        if problems:
            detalle = "\n  - ".join(problems)
            raise ProfileError(f"El perfil tiene {len(problems)} problema(s):\n  - {detalle}")

    # -- construcción -------------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, validate: bool = True) -> "Profile":
        try:
            profile = cls.model_validate(data)
        except ValidationError as exc:
            raise ProfileError(_format_validation_error(exc)) from exc
        if validate:
            profile.validate_rules()
        return profile

    @classmethod
    def from_yaml(cls, text: str, *, validate: bool = True) -> "Profile":
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ProfileError(f"El YAML del perfil no se pudo interpretar: {exc}") from exc
        if not isinstance(data, dict):
            raise ProfileError("El perfil debe ser un mapa de claves en el nivel superior.")
        return cls.from_dict(data, validate=validate)

    def to_yaml(self) -> str:
        return yaml.safe_dump(
            self.model_dump(mode="json", exclude_none=True, by_alias=True),
            allow_unicode=True,
            sort_keys=False,
        )


def load_profile(path: Path | str, *, validate: bool = True) -> Profile:
    """Carga un perfil desde disco, cargando antes sus reglas propias.

    El orden importa: los archivos listados en ``plugins`` se importan antes de
    validar, para que las reglas del usuario ya estén en el catálogo cuando se
    comprueben los nombres.
    """
    from .registry import load_plugins

    file = Path(path)
    if not file.exists():
        raise ProfileError(f"No existe el perfil: {file}")
    text = file.read_text(encoding="utf-8")

    profile = Profile.from_yaml(text, validate=False)
    if profile.plugins:
        load_plugins([_resolve(file, p) for p in profile.plugins])
    if validate:
        profile.validate_rules()
    return profile


def _resolve(profile_path: Path, entry: str) -> Path:
    """Las rutas de reglas se interpretan relativas al propio perfil."""
    candidate = Path(entry)
    return candidate if candidate.is_absolute() else (profile_path.parent / candidate)


def _format_validation_error(exc: ValidationError) -> str:
    """Traduce el error de pydantic a algo que una persona pueda accionar."""
    lineas: list[str] = []
    for err in exc.errors():
        ubicacion = " -> ".join(str(p) for p in err["loc"]) or "(raíz)"
        lineas.append(f"{ubicacion}: {err['msg']}")
    return "El perfil no es válido:\n  - " + "\n  - ".join(lineas)


def iter_profile_files(folder: Path | str) -> Iterable[Path]:
    """Todos los perfiles de una carpeta, ordenados por nombre."""
    return sorted(Path(folder).glob("*.yaml"))
