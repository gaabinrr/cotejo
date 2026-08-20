"""Comparadores.

Un comparador recibe dos valores y devuelve cuánto se parecen, de 0.0 a 1.0.
Los valores son el texto normalizado de una columna o la lista de rasgos que
se extrajo de ella: lo decide el perfil, indicando ``feature`` en la señal.

Ninguno inventa evidencia donde no la hay: si a cualquiera de los dos lados le
falta el dato, el comparador devuelve 0.0 y es la política de campo
(``missing``) la que decide qué significa eso.
"""

from __future__ import annotations

import math
import re
from typing import Any

from ..registry import comparator
from .distance import jaro_winkler_ratio, levenshtein_ratio

__all__ = ["as_tokens", "as_text"]

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def as_tokens(value: Any) -> list[str]:
    """Normaliza la entrada a lista de tokens, venga como lista o como texto."""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value if str(v)]
    text = str(value).strip()
    return text.split() if text else []


def as_text(value: Any) -> str:
    """Normaliza la entrada a texto, venga como lista o como texto."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        return " ".join(str(v) for v in value)
    return str(value)


def _both_present(a: Any, b: Any) -> bool:
    return bool(as_text(a).strip()) and bool(as_text(b).strip())


# ---------------------------------------------------------------------------
# Igualdad
# ---------------------------------------------------------------------------


@comparator("exact")
def exact(a: Any, b: Any, ignore_case: bool = True) -> float:
    """Igualdad estricta. Sobre listas de rasgos compara los conjuntos completos.

    Es el comparador de los atributos: la marca, el color, el ISBN. Devuelve
    1.0 o 0.0, nunca un valor intermedio.
    """
    if not _both_present(a, b):
        return 0.0
    if isinstance(a, (list, tuple, set)) or isinstance(b, (list, tuple, set)):
        left, right = set(as_tokens(a)), set(as_tokens(b))
        if ignore_case:
            left = {t.upper() for t in left}
            right = {t.upper() for t in right}
        return 1.0 if left == right else 0.0
    left_text, right_text = as_text(a), as_text(b)
    if ignore_case:
        left_text, right_text = left_text.upper(), right_text.upper()
    return 1.0 if left_text == right_text else 0.0


@comparator("prefix")
def prefix(a: Any, b: Any, n: int = 4) -> float:
    """¿Coinciden los primeros ``n`` caracteres?

    Útil como señal barata en códigos con estructura de familia.
    """
    if not _both_present(a, b):
        return 0.0
    left, right = as_text(a)[:n], as_text(b)[:n]
    return 1.0 if len(left) == len(right) == n and left == right else 0.0


# ---------------------------------------------------------------------------
# Distancia entre cadenas
# ---------------------------------------------------------------------------


@comparator("levenshtein")
def levenshtein(a: Any, b: Any, cutoff: float = 0.0) -> float:
    """Similitud por distancia de edición.

    El comparador de referencia para códigos: mide cuántos caracteres hay que
    cambiar para pasar de uno a otro. ``cutoff`` acelera el cálculo abandonando
    los pares que ya no pueden alcanzar ese parecido.
    """
    if not _both_present(a, b):
        return 0.0
    return levenshtein_ratio(as_text(a), as_text(b), cutoff=cutoff)


@comparator("jaro_winkler")
def jaro_winkler(a: Any, b: Any, prefix_weight: float = 0.1) -> float:
    """Similitud de Jaro-Winkler, pensada para nombres propios.

    Premia que las primeras letras coincidan, porque los errores de captura en
    nombres suelen estar al final.
    """
    if not _both_present(a, b):
        return 0.0
    return jaro_winkler_ratio(as_text(a), as_text(b), prefix_weight=prefix_weight)


# ---------------------------------------------------------------------------
# Conjuntos de tokens
# ---------------------------------------------------------------------------


@comparator("jaccard")
def jaccard(a: Any, b: Any, ignore_case: bool = True) -> float:
    """Intersección sobre unión de los tokens.

    Todos los tokens pesan igual, lo que la vuelve simple y predecible. Cuando
    el vocabulario tiene palabras que aparecen en todo el catálogo, conviene
    ``tfidf_cosine`` en su lugar.
    """
    left, right = _token_sets(a, b, ignore_case)
    if not left or not right:
        return 0.0
    union = len(left | right)
    return len(left & right) / union if union else 0.0


@comparator("containment")
def containment(a: Any, b: Any, ignore_case: bool = True) -> float:
    """Cuánto del conjunto más pequeño está contenido en el más grande.

    Reconoce que una descripción corta sea el resumen de una larga, caso que
    Jaccard castiga por la diferencia de tamaño.
    """
    left, right = _token_sets(a, b, ignore_case)
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


@comparator("shared_token")
def shared_token(a: Any, b: Any, min_length: int = 1, ignore_case: bool = True) -> float:
    """¿Comparten al menos un token de longitud suficiente?

    Devuelve 1.0 o 0.0. Es la señal de los identificadores fuertes: compartir
    un código de ocho caracteres no es casualidad, y no importa cuántos otros
    tokens haya alrededor.
    """
    left, right = _token_sets(a, b, ignore_case)
    left = {t for t in left if len(t) >= min_length}
    right = {t for t in right if len(t) >= min_length}
    return 1.0 if left & right else 0.0


def _token_sets(a: Any, b: Any, ignore_case: bool) -> tuple[set[str], set[str]]:
    left = as_tokens(a)
    right = as_tokens(b)
    if ignore_case:
        return {t.upper() for t in left}, {t.upper() for t in right}
    return set(left), set(right)


# ---------------------------------------------------------------------------
# Ponderado por rareza
# ---------------------------------------------------------------------------


@comparator("tfidf_cosine")
def tfidf_cosine(a: Any, b: Any, context: Any = None, ignore_case: bool = True) -> float:
    """Coseno sobre tokens ponderados por su rareza en el conjunto de datos.

    Un token que aparece en la mitad de los registros casi no aporta; uno que
    aparece en tres, mucho. Esta ponderación resuelve por sí sola el problema
    de las descripciones genéricas, que de otro modo hay que atacar marcando a
    mano las que se repiten demasiado.

    ``context`` lo inyecta el motor con las frecuencias de la columna. Sin él,
    todos los tokens pesan igual y el resultado equivale a un coseno simple.
    """
    left, right = _token_sets(a, b, ignore_case)
    if not left or not right:
        return 0.0

    def weight(token: str) -> float:
        return context.idf(token) if context is not None else 1.0

    shared = left & right
    if not shared:
        return 0.0

    numerator = sum(weight(t) ** 2 for t in shared)
    left_norm = math.sqrt(sum(weight(t) ** 2 for t in left))
    right_norm = math.sqrt(sum(weight(t) ** 2 for t in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return min(1.0, numerator / (left_norm * right_norm))


# ---------------------------------------------------------------------------
# Números
# ---------------------------------------------------------------------------


@comparator("numeric_tolerance")
def numeric_tolerance(a: Any, b: Any, tolerance: float = 0.0) -> float:
    """Compara los números que contengan ambos valores, con margen relativo.

    Con ``tolerance`` en 0.0 exige igualdad exacta. Con 0.05, dos valores que
    difieran menos de un 5 % se consideran el mismo.
    """
    left = _first_number(a)
    right = _first_number(b)
    if left is None or right is None:
        return 0.0
    if left == right:
        return 1.0
    scale = max(abs(left), abs(right))
    if scale == 0:
        return 1.0
    return 1.0 if abs(left - right) / scale <= tolerance else 0.0


def _first_number(value: Any) -> float | None:
    match = _NUMBER.search(as_text(value))
    return float(match.group(0)) if match else None
