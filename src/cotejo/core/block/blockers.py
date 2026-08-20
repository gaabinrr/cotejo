"""Bloqueadores: cómo se generan los pares candidatos.

Comparar todo contra todo es inviable: cien mil registros son cinco mil millones de
pares. El bloqueo genera claves baratas y solo se comparan los registros que
comparten alguna. Es la diferencia entre un proceso de minutos y uno que no
termina nunca.

La regla de oro es que un bloqueador debe ser **generoso**: más vale producir
candidatos de sobra que perder un duplicado real, porque lo que el bloqueo no
propone, el resto del sistema no puede encontrar. Por eso se combinan varios y
basta con compartir clave en cualquiera de ellos.
"""

from __future__ import annotations

import re

from ..model import Record
from ..registry import blocker

__all__ = ["phonetic_key"]


def _text(record: Record, column: str) -> str:
    return record.norm(column)


def _values(record: Record, column: str, feature: str | None) -> list[str]:
    if feature:
        return [str(v) for v in (record.feature(column, feature) or [])]
    text = _text(record, column)
    return text.split() if text else []


# ---------------------------------------------------------------------------


@blocker("prefix")
def prefix(record: Record, column: str = "", n: int = 4) -> list[str]:
    """Los primeros ``n`` caracteres del valor.

    Barato y sorprendentemente eficaz en códigos, donde el prefijo suele
    identificar la familia. No sirve cuando el error de captura está al
    principio: para eso está el sufijo.
    """
    value = _text(record, column)
    return [value[:n]] if len(value) >= n else []


@blocker("suffix")
def suffix(record: Record, column: str = "", n: int = 4) -> list[str]:
    """Los últimos ``n`` caracteres del valor.

    Complementa al prefijo: juntos capturan los pares que difieren en un
    extremo pero coinciden en el otro.
    """
    value = _text(record, column)
    return [value[-n:]] if len(value) >= n else []


@blocker("middle")
def middle(record: Record, column: str = "", n: int = 4) -> list[str]:
    """``n`` caracteres tomados del centro del valor.

    Recoge los pares cuyos dos extremos difieren, que prefijo y sufijo dejan
    escapar.
    """
    value = _text(record, column)
    if len(value) < n * 2:
        return []
    start = (len(value) - n) // 2
    return [value[start : start + n]]


@blocker("token")
def token(
    record: Record, column: str = "", feature: str = "tokens", min_length: int = 3
) -> list[str]:
    """Una clave por cada palabra significativa.

    El bloqueador natural de las descripciones: dos registros que comparten al
    menos una palabra merecen compararse.
    """
    return [t for t in _values(record, column, feature) if len(t) >= min_length]


@blocker("feature")
def feature(record: Record, column: str = "", feature: str = "strong_ids") -> list[str]:
    """Una clave por cada rasgo extraído.

    El más preciso de todos cuando se apunta a los identificadores fuertes o a
    los códigos canónicos: compartir uno casi nunca es casualidad, y el bloque
    que forman es pequeño.
    """
    return _values(record, column, feature)


@blocker("ngram")
def ngram(record: Record, column: str = "", n: int = 3, limit: int = 40) -> list[str]:
    """Todos los trozos de ``n`` caracteres del valor.

    Resistente a errores de captura en cualquier posición, a cambio de generar
    muchas más claves. ``limit`` acota cuántas se producen por registro para
    que un valor muy largo no domine el índice.
    """
    value = _text(record, column).replace(" ", "")
    if len(value) < n:
        return []
    grams = {value[i : i + n] for i in range(len(value) - n + 1)}
    return sorted(grams)[:limit]


@blocker("exact")
def exact(record: Record, column: str = "") -> list[str]:
    """El valor completo como una sola clave.

    Para columnas donde la coincidencia exacta ya es la señal: un ISBN, un
    correo electrónico, un identificador fiscal.
    """
    value = _text(record, column)
    return [value] if value else []


@blocker("phonetic")
def phonetic(record: Record, column: str = "", max_length: int = 6) -> list[str]:
    """Una clave por cómo suena cada palabra, no por cómo se escribe.

    Pensado para nombres de personas y empresas en español, donde las
    confusiones son sistemáticas: *b* y *v*, *s* y *z* y *c*, la *h* muda,
    *ll* e *y*. ``GONZALEZ`` y ``GONSALES`` producen la misma clave.
    """
    return [phonetic_key(t, max_length) for t in _values(record, column, None) if len(t) > 2]


#: Equivalencias fonéticas del español, aplicadas en orden.
_PHONETIC_RULES: tuple[tuple[str, str], ...] = (
    ("QU", "K"), ("GUE", "GE"), ("GUI", "GI"), ("LL", "Y"), ("CH", "X"),
    ("CE", "SE"), ("CI", "SI"), ("Z", "S"), ("C", "K"), ("V", "B"),
    ("H", ""), ("W", "B"), ("J", "G"), ("PH", "F"),
)


def phonetic_key(word: str, max_length: int = 6) -> str:
    """Reduce una palabra a cómo suena, de forma aproximada.

    No pretende ser un algoritmo fonético completo: busca el equilibrio entre
    agrupar lo que suena igual y no meter en el mismo bloque medio catálogo.
    """
    key = re.sub(r"[^A-Z]", "", word.upper())
    if not key:
        return ""
    for src, dst in _PHONETIC_RULES:
        key = key.replace(src, dst)
    first, rest = key[0], key[1:]
    rest = re.sub(r"[AEIOU]", "", rest)
    rest = re.sub(r"(.)\1+", r"\1", rest)
    return (first + rest)[:max_length]
