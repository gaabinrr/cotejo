"""Distancias entre cadenas.

Implementaciones en Python puro con corte temprano, y uso automático de
``rapidfuzz`` cuando está instalado. La diferencia de velocidad es de dos
órdenes de magnitud, pero el resultado es el mismo: la dependencia es opcional
a propósito, para que el núcleo siga funcionando en cualquier entorno.
"""

from __future__ import annotations

__all__ = ["levenshtein_distance", "levenshtein_ratio", "jaro_winkler_ratio", "BACKEND"]

try:  # pragma: no cover - depende del entorno
    from rapidfuzz.distance import JaroWinkler as _rf_jw
    from rapidfuzz.distance import Levenshtein as _rf_lev

    BACKEND = "rapidfuzz"
except ImportError:  # pragma: no cover
    _rf_lev = None
    _rf_jw = None
    BACKEND = "python"


def levenshtein_distance(a: str, b: str, max_distance: int | None = None) -> int:
    """Número mínimo de ediciones para convertir ``a`` en ``b``.

    Con ``max_distance``, abandona en cuanto sabe que el resultado lo supera y
    devuelve ``max_distance + 1``. En un catálogo grande la mayoría de los
    pares candidatos son muy distintos entre sí, y ese corte es lo que hace
    viable la comparación.
    """
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)

    if max_distance is not None and abs(len(a) - len(b)) > max_distance:
        return max_distance + 1

    if _rf_lev is not None:  # pragma: no cover - depende del entorno
        cutoff = None if max_distance is None else max_distance
        result = _rf_lev.distance(a, b, score_cutoff=cutoff)
        if max_distance is not None and result > max_distance:
            return max_distance + 1
        return int(result)

    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        best_in_row = i
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            value = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            current.append(value)
            if value < best_in_row:
                best_in_row = value
        if max_distance is not None and best_in_row > max_distance:
            return max_distance + 1
        previous = current
    return previous[-1]


def levenshtein_ratio(a: str, b: str, cutoff: float = 0.0) -> float:
    """Similitud de 0 a 1: ``1 - distancia / longitud de la más larga``.

    ``cutoff`` permite abandonar temprano: si el resultado no puede alcanzar
    ese valor, devuelve 0.0 sin terminar el cálculo.
    """
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0

    longest = max(len(a), len(b))
    max_distance = int((1.0 - cutoff) * longest) if cutoff > 0 else None
    distance = levenshtein_distance(a, b, max_distance)
    if max_distance is not None and distance > max_distance:
        return 0.0
    return 1.0 - distance / longest


def jaro_ratio(a: str, b: str) -> float:
    """Similitud de Jaro: pensada para cadenas cortas como los nombres propios."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0

    window = max(len(a), len(b)) // 2 - 1
    if window < 0:
        window = 0

    a_matched = [False] * len(a)
    b_matched = [False] * len(b)
    matches = 0

    for i, ca in enumerate(a):
        start = max(0, i - window)
        end = min(i + window + 1, len(b))
        for j in range(start, end):
            if b_matched[j] or b[j] != ca:
                continue
            a_matched[i] = b_matched[j] = True
            matches += 1
            break

    if matches == 0:
        return 0.0

    transpositions = 0
    k = 0
    for i, matched in enumerate(a_matched):
        if not matched:
            continue
        while not b_matched[k]:
            k += 1
        if a[i] != b[k]:
            transpositions += 1
        k += 1

    transpositions //= 2
    return (matches / len(a) + matches / len(b) + (matches - transpositions) / matches) / 3


def jaro_winkler_ratio(a: str, b: str, prefix_weight: float = 0.1) -> float:
    """Jaro con premio a los prefijos iguales.

    Los errores de captura en nombres tienden a estar al final, no al
    principio: quien escribe "Rodriguez" por "Rodríguez" acierta las primeras
    letras. Este ajuste recoge esa regularidad.
    """
    if _rf_jw is not None:  # pragma: no cover - depende del entorno
        return float(_rf_jw.similarity(a, b, prefix_weight=prefix_weight))

    base = jaro_ratio(a, b)
    if base == 0.0:
        return 0.0

    prefix = 0
    for ca, cb in zip(a[:4], b[:4]):
        if ca != cb:
            break
        prefix += 1
    return base + prefix * prefix_weight * (1 - base)
