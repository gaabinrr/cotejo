"""Catálogo de reglas extensibles.

Cinco familias de piezas se registran aquí: normalizadores, extractores,
comparadores, vetos y bloqueadores. Cada una tiene una firma estable, de modo
que quien conoce su dominio puede añadir la suya sin bifurcar el paquete:
basta con dejar un archivo ``.py`` en la carpeta de reglas del proyecto.

    from cotejo import veto, VetoResult

    @veto("size_differs")
    def size_differs(left, right, column="size"):
        '''Descarta el par si ambos traen talla y no coinciden.'''
        a, b = left.norm(column), right.norm(column)
        if a and b and a != b:
            return VetoResult(True, f"talla {a} != {b}")
        return VetoResult(False)

El registro guarda además la firma y el docstring de cada regla. La interfaz
gráfica los usa para construir sus formularios sin saber nada de las reglas
concretas: pregunta al catálogo qué existe y qué parámetros admite.
"""

from __future__ import annotations

import importlib.util
import inspect
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from ..errors import PluginLoadError, RuleParameterError, UnknownRuleError

__all__ = [
    "ParamInfo",
    "RuleInfo",
    "Registry",
    "NORMALIZERS",
    "EXTRACTORS",
    "COMPARATORS",
    "VETOES",
    "BLOCKERS",
    "normalizer",
    "extractor",
    "comparator",
    "veto",
    "blocker",
    "load_plugins",
    "catalog",
]


@dataclass(frozen=True)
class ParamInfo:
    """Un parámetro configurable de una regla."""

    name: str
    default: Any
    annotation: str
    required: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "default": self.default,
            "type": self.annotation,
            "required": self.required,
        }


@dataclass(frozen=True)
class RuleInfo:
    """Una regla registrada, con todo lo que la interfaz necesita saber."""

    name: str
    kind: str
    func: Callable[..., Any]
    summary: str
    doc: str
    params: tuple[ParamInfo, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "summary": self.summary,
            "doc": self.doc,
            "params": [p.to_dict() for p in self.params],
        }


def _describe_params(func: Callable[..., Any], skip: int) -> tuple[ParamInfo, ...]:
    """Extrae los parámetros configurables, saltando los posicionales fijos."""
    signature = inspect.signature(func)
    out: list[ParamInfo] = []
    for i, param in enumerate(signature.parameters.values()):
        if i < skip:
            continue
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        annotation = (
            param.annotation
            if isinstance(param.annotation, str)
            else getattr(param.annotation, "__name__", str(param.annotation))
        )
        if param.annotation is inspect.Parameter.empty:
            annotation = "any"
        out.append(
            ParamInfo(
                name=param.name,
                default=None if param.default is inspect.Parameter.empty else param.default,
                annotation=annotation,
                required=param.default is inspect.Parameter.empty,
            )
        )
    return tuple(out)


class Registry:
    """Catálogo de reglas de una familia."""

    def __init__(self, kind: str, positional: int = 1, implemented: bool = True) -> None:
        self.kind = kind
        self._positional = positional
        self._rules: dict[str, RuleInfo] = {}
        self.implemented = implemented
        """¿El motor ya usa esta familia de reglas?

        Los perfiles pueden declarar desde hoy secciones que corresponden a
        fases posteriores del motor. Mientras la familia no esté implementada,
        la validación no exige que los nombres existan: el perfil se escribe
        completo de una vez y la comprobación se activa sola cuando la fase
        entra en juego. Una regla propia registrada por el usuario no debe
        cambiar ese criterio, y por eso es una bandera explícita y no una
        deducción a partir de cuántas reglas hay registradas."""

    # -- registro -----------------------------------------------------------

    def register(
        self, name: str, *, replace: bool = False
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorador que da de alta una regla en el catálogo."""

        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            if name in self._rules and not replace:
                raise RuleParameterError(
                    f"Ya existe un/a {self.kind} llamado '{name}'. "
                    f"Usa replace=True si tu intención es sustituirlo."
                )
            doc = inspect.cleandoc(func.__doc__ or "")
            summary = doc.split("\n", 1)[0] if doc else ""
            self._rules[name] = RuleInfo(
                name=name,
                kind=self.kind,
                func=func,
                summary=summary,
                doc=doc,
                params=_describe_params(func, self._positional),
            )
            return func

        return decorator

    # -- consulta -----------------------------------------------------------

    def get(self, name: str) -> RuleInfo:
        try:
            return self._rules[name]
        except KeyError:
            raise UnknownRuleError(self.kind, name, list(self._rules)) from None

    def has(self, name: str) -> bool:
        return name in self._rules

    def names(self) -> list[str]:
        return sorted(self._rules)

    def describe(self) -> list[RuleInfo]:
        """Todas las reglas del catálogo, ordenadas por nombre."""
        return [self._rules[n] for n in self.names()]

    # -- ejecución ----------------------------------------------------------

    def call(self, name: str, *args: Any, **params: Any) -> Any:
        """Ejecuta una regla validando primero que los parámetros existan."""
        info = self.get(name)
        self._check_params(info, params)
        return info.func(*args, **params)

    def _check_params(self, info: RuleInfo, params: dict[str, Any]) -> None:
        allowed = {p.name for p in info.params}
        unknown = set(params) - allowed
        if unknown:
            esperados = ", ".join(sorted(allowed)) or "(ninguno)"
            raise RuleParameterError(
                f"El/la {info.kind} '{info.name}' no admite el parámetro "
                f"{', '.join(sorted(unknown))}. Admite: {esperados}"
            )

    def __contains__(self, name: object) -> bool:
        return name in self._rules

    def __len__(self) -> int:
        return len(self._rules)

    def __repr__(self) -> str:
        return f"<Registry {self.kind}: {len(self._rules)} reglas>"


# ---------------------------------------------------------------------------
# Las cinco familias
# ---------------------------------------------------------------------------

#: ``(value: str, **params) -> str``
NORMALIZERS = Registry("normalizador", positional=1)

#: ``(value: str, **params) -> list[str] | dict``
EXTRACTORS = Registry("extractor", positional=1)

#: ``(a: str, b: str, **params) -> float``  en el rango 0.0 a 1.0
COMPARATORS = Registry("comparador", positional=2)

#: ``(left: Record, right: Record, **params) -> VetoResult``
VETOES = Registry("veto", positional=2)

#: ``(record: Record, **params) -> list[str]``
BLOCKERS = Registry("bloqueador", positional=1)


normalizer = NORMALIZERS.register
extractor = EXTRACTORS.register
comparator = COMPARATORS.register
veto = VETOES.register
blocker = BLOCKERS.register


def catalog() -> dict[str, list[dict[str, Any]]]:
    """Catálogo completo, serializable. Lo consume la interfaz gráfica."""
    return {
        "normalizers": [r.to_dict() for r in NORMALIZERS.describe()],
        "extractors": [r.to_dict() for r in EXTRACTORS.describe()],
        "comparators": [r.to_dict() for r in COMPARATORS.describe()],
        "vetoes": [r.to_dict() for r in VETOES.describe()],
        "blockers": [r.to_dict() for r in BLOCKERS.describe()],
    }


# ---------------------------------------------------------------------------
# Reglas propias del usuario
# ---------------------------------------------------------------------------


def load_plugins(paths: Iterable[Path | str]) -> list[str]:
    """Importa archivos ``.py`` sueltos para que registren sus reglas.

    Acepta rutas a archivos o a carpetas (en cuyo caso importa todos los
    ``.py`` que no empiecen por guion bajo). Devuelve los módulos cargados.

    Es el mecanismo que permite adaptar Cotejo a un dominio nuevo sin tocar el
    paquete: el conocimiento específico vive en el proyecto del usuario.

    .. warning::
       Esto **ejecuta** el archivo, con los permisos de quien abre el perfil.
       Es inevitable —un complemento es código, no datos—, pero tiene una
       consecuencia que no es obvia: un perfil YAML que declare ``plugins:``
       deja de ser un archivo inerte. Un perfil ajeno merece el mismo cuidado
       que un ``.py`` ajeno. ``cotejo validate`` enseña qué se importaría antes
       de que ocurra.
    """
    loaded: list[str] = []
    for raw in paths:
        path = Path(raw)
        files = (
            sorted(p for p in path.glob("*.py") if not p.name.startswith("_"))
            if path.is_dir()
            else [path]
        )
        for file in files:
            if not file.exists():
                raise PluginLoadError(f"No existe el archivo de reglas: {file}")
            module_name = f"cotejo_plugin_{file.stem}"
            spec = importlib.util.spec_from_file_location(module_name, file)
            if spec is None or spec.loader is None:
                raise PluginLoadError(f"No se pudo preparar la carga de {file}")
            module = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(module)
            except Exception as exc:  # noqa: BLE001 - se reporta al usuario
                raise PluginLoadError(f"Error al cargar {file}: {exc}") from exc
            loaded.append(str(file))
    return loaded
