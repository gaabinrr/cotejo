"""Extractores de rasgos.

Un extractor recibe un valor ya normalizado y devuelve una lista de cadenas:
los rasgos que después usarán el bloqueo, los comparadores y los vetos.
Devolver siempre listas de cadenas mantiene uniforme todo lo que viene
después, y hace que los rasgos sean serializables sin esfuerzo.

Los rasgos son la memoria del sistema: se calculan una sola vez por registro
y se reutilizan en todas las comparaciones.
"""

from __future__ import annotations

import re
from typing import Iterable

from ..normalize.stopwords import BY_LANGUAGE, SPANISH
from ..registry import extractor
from .units import DEFAULT_EQUIVALENCES, DEFAULT_UNITS

__all__ = ["strip_zeros_in_segments"]

#: Separadores estructurales por omisión. El punto queda fuera a propósito:
#: así ``2.1.7`` sobrevive como un solo rasgo y puede contrastarse con ``2.1.18``.
DEFAULT_SEPARATORS = " -/,;_():=[]<>!?*|"

_DIGIT_RUN = re.compile(r"\d+")


def strip_zeros_in_segments(token: str) -> str:
    """Quita los ceros a la izquierda de cada tramo numérico del token.

    Se aplica por tramo y no solo al principio, porque los ceros de relleno
    aparecen también en medio de los códigos::

        "040X160"  -> "40X160"
        "63X025"   -> "63X25"
        "0010"     -> "10"
        "2.1.7"    -> "2.1.7"
    """
    return _DIGIT_RUN.sub(lambda m: m.group(0).lstrip("0") or "0", token)


def _split(value: str, separators: str) -> list[str]:
    if not value:
        return []
    table = {ord(c): " " for c in separators}
    return [t for t in value.translate(table).split(" ") if t]


def _resolve_stopwords(words: Iterable[str] | None, language: str) -> set[str]:
    if words is not None:
        return {w.upper() for w in words}
    return set(BY_LANGUAGE.get(language, SPANISH))


def _has_digit(text: str) -> bool:
    return any(c.isdigit() for c in text)


# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------


@extractor("tokens")
def tokens(
    value: str,
    min_length: int = 3,
    stopwords: list[str] | None = None,
    language: str = "es",
    separators: str = DEFAULT_SEPARATORS + ".",
) -> list[str]:
    """Palabras significativas, sin repetir y en orden de aparición.

    Es la base de la similitud entre descripciones. La longitud mínima descarta
    partículas y siglas de dos letras que aparecen en todo el catálogo.
    """
    stops = _resolve_stopwords(stopwords, language)
    out: list[str] = []
    seen: set[str] = set()
    for token in _split(value, separators):
        if len(token) < min_length or token.upper() in stops:
            continue
        if token not in seen:
            seen.add(token)
            out.append(token)
    return out


@extractor("head_word")
def head_word(
    value: str,
    min_length: int = 4,
    exclude: list[str] | None = None,
    only_letters: bool = True,
) -> list[str]:
    """La primera palabra descriptiva del valor, si existe.

    En un catálogo técnico suele ser el sustantivo que nombra la familia del
    artículo (``TORNILLO``, ``RODAMIENTO``, ``VALVULA``). Cuando el valor es un
    código puro no hay ninguna, y la lista sale vacía.

    Devuelve una lista de cero o un elemento, para que todos los extractores
    tengan el mismo tipo de salida.
    """
    excluded = {e.upper() for e in (exclude or [])} | {u.upper() for u in DEFAULT_UNITS}
    for token in _split(value, DEFAULT_SEPARATORS + "."):
        if len(token) < min_length:
            continue
        if only_letters and not token.isalpha():
            continue
        if token.upper() in excluded:
            continue
        return [token]
    return []


# ---------------------------------------------------------------------------
# Números y códigos
# ---------------------------------------------------------------------------


@extractor("numeric_tokens")
def numeric_tokens(
    value: str,
    min_length: int = 1,
    separators: str = DEFAULT_SEPARATORS,
    strip_leading_zeros: bool = True,
) -> list[str]:
    """Tokens que contienen al menos un dígito, con los ceros de relleno quitados.

    Son los discriminadores más fiables de una descripción técnica: ``M5`` y
    ``M6`` son tornillos distintos, ``6203`` y ``6204`` son rodamientos
    distintos. El veto ``exclusive_numeric_token`` se apoya en este rasgo.
    """
    out: list[str] = []
    seen: set[str] = set()
    for token in _split(value, separators):
        if len(token) < min_length or not _has_digit(token):
            continue
        norm = strip_zeros_in_segments(token) if strip_leading_zeros else token
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


@extractor("strong_ids")
def strong_ids(
    value: str,
    min_length: int = 5,
    separators: str = " ;|,",
    exclude_prefixes: list[str] | None = None,
) -> list[str]:
    """Tokens largos con dígitos: los identificadores de verdad.

    Un token de cinco caracteres o más que además contiene cifras rara vez es
    casual. Compartir uno entre dos registros es evidencia fuerte de que hablan
    del mismo elemento, y por eso este rasgo suele usarse también para bloquear.

    Se descartan los patrones que son claramente medidas (``40X20``, ``M8X40``),
    porque esos discriminan en lugar de identificar.

    A diferencia de otros extractores, aquí el guion **no** separa: ``66-38D``
    es un identificador completo, no dos tramos sueltos.
    """
    prefixes = tuple(p.upper() for p in (exclude_prefixes or []))
    out: list[str] = []
    seen: set[str] = set()
    for token in _split(value, separators):
        if len(token) < min_length or not _has_digit(token):
            continue
        upper = token.upper()
        if prefixes and upper.startswith(prefixes):
            continue
        if _DIMENSION_LIKE.fullmatch(upper):
            continue
        if token not in seen:
            seen.add(token)
            out.append(token)
    return out


_DIMENSION_LIKE = re.compile(r"M?\d+(?:\.\d+)?(?:X\d+(?:\.\d+)?)+")


@extractor("segments")
def segments(value: str, separators: str = "-/_,;:=()[]<>#") -> list[str]:
    """Tramos del valor al partirlo por separadores estructurales.

    Conserva el orden y las repeticiones: la posición importa. El veto
    ``segment_numeric_divergence`` compara estos tramos uno a uno para
    distinguir ``N230-026-01-02-04`` de ``N230-026-01-02-13``.
    """
    table = {ord(c): " " for c in separators}
    return [t for t in value.translate(table).split(" ") if t]


@extractor("canonical_codes")
def canonical_codes(
    value: str,
    min_length: int = 5,
    min_numeric_digits: int = 8,
    max_letter_prefix_on_space: int = 4,
    ignore_prefixes: list[str] | None = None,
    segment_separator: str = ";",
) -> list[str]:
    """El mismo código escrito de formas distintas, reducido a una sola forma.

    Resuelve el problema de que cada persona captura el identificador a su
    manera::

        "M-066-68"  ->  "M06668"
        "M 066 68"  ->  "M06668"
        "M06668"    ->  "M06668"
        "4210-2089-87" -> "4210208987"

    Un tramo solo se canoniza si es un código limpio: prefijo de letras seguido
    de dígitos, sin puntos ni barras de por medio. Esa restricción es
    deliberada, y evita que ``M0025.02.00`` produzca el falso código ``M0025``.

    Los umbrales son más estrictos cuando el separador era un espacio, porque
    el espacio también separa palabras reales: ``MOTOR 4081 0417`` no debe
    convertirse en un código.
    """
    ignored = {p.upper() for p in (ignore_prefixes or [])}
    out: list[str] = []
    seen: set[str] = set()
    for chunk in value.split(segment_separator):
        code = _canonize(
            chunk.strip(), min_length, min_numeric_digits, max_letter_prefix_on_space, ignored
        )
        if code and code not in seen:
            seen.add(code)
            out.append(code)
    return out


def _canonize(
    chunk: str,
    min_length: int,
    min_numeric_digits: int,
    max_letter_prefix_on_space: int,
    ignored: set[str],
) -> str | None:
    if not chunk:
        return None
    joined: list[str] = []
    had_space = False
    for ch in chunk:
        if ch.isalnum():
            joined.append(ch)
        elif ch == " ":
            had_space = True
        elif ch == "-":
            continue
        else:
            # Cualquier otro carácter descalifica el tramo completo.
            return None
    code = "".join(joined).upper()
    if not code:
        return None

    prefix_len = 0
    while prefix_len < len(code) and code[prefix_len].isalpha():
        prefix_len += 1
    rest = code[prefix_len:]
    if not rest.isdigit():
        return None

    if prefix_len == 0:
        # Numérico puro: solo se unifica si es largo, para no fusionar
        # números de dos o tres cifras que se repiten por casualidad.
        if len(code) < min_numeric_digits:
            return None
    else:
        if len(code) < min_length:
            return None
        if had_space:
            if prefix_len > max_letter_prefix_on_space:
                return None
            if code[:prefix_len] in ignored:
                return None
    return code


# ---------------------------------------------------------------------------
# Medidas
# ---------------------------------------------------------------------------


@extractor("measures")
def measures(
    value: str,
    units: list[str] | None = None,
    equivalences: dict[str, str] | None = None,
    require_space: bool = False,
) -> list[str]:
    """Magnitudes con unidad, normalizadas a una forma canónica.

    ``355ML``, ``355 ml`` y ``0355 ML`` producen todos ``355 ML``. Las formas
    equivalentes colapsan (``GR`` a ``G``, ``LT`` a ``L``), de modo que el veto
    ``measure_differs`` puede comparar sin sorpresas.

    Este es el rasgo que resuelve el caso del mismo producto en distinta
    presentación: mismo nombre, misma marca, mismo código de referencia, pero
    ``355 ML`` contra ``600 ML`` son artículos diferentes.
    """
    known = {u.upper() for u in (units or DEFAULT_UNITS)}
    equiv = dict(DEFAULT_EQUIVALENCES if equivalences is None else equivalences)
    gap = r"\s+" if require_space else r"\s*"
    pattern = re.compile(rf"(?<![A-Za-z0-9])(\d+(?:[.,]\d+)?){gap}([A-Za-z]+)\b")

    out: list[str] = []
    seen: set[str] = set()
    for match in pattern.finditer(value):
        raw_unit = match.group(2).upper()
        unit = equiv.get(raw_unit, raw_unit)
        if unit not in known and raw_unit not in known:
            continue
        number = strip_zeros_in_segments(match.group(1).replace(",", "."))
        item = f"{number} {unit}"
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


@extractor("dimensions")
def dimensions(value: str) -> list[str]:
    """Dimensiones y roscas, etiquetadas por tipo para que no se confundan entre sí.

    Reconoce solo patrones inequívocos, porque una dimensión mal leída puede
    descartar un duplicado real::

        "40 X 20"    -> "2D:40X20"
        "30X40X50"   -> "3D:30X40X50"
        "M8X40"      -> "TH:M8X40"
        "D=107"      -> "EQ:D=107"
        '3/4"'       -> "FR:3/4IN"
        '1 1/4"'     -> "FR:1+1/4IN"
    """
    out: list[str] = []
    seen: set[str] = set()

    def add(item: str) -> None:
        if item not in seen:
            seen.add(item)
            out.append(item)

    text = value.upper()
    num = r"\d+(?:\.\d+)?"

    for m in re.finditer(rf"(?<![A-Z0-9])({num})\s*X\s*({num})\s*X\s*({num})(?![\d.])", text):
        add(f"3D:{m.group(1)}X{m.group(2)}X{m.group(3)}")

    for m in re.finditer(rf"(?<![A-Z0-9])M({num})\s*X\s*({num})(?![\d.])(?!\s*X)", text):
        add(f"TH:M{m.group(1)}X{m.group(2)}")

    for m in re.finditer(rf"(?<![A-Z0-9])({num})\s*X\s*({num})(?![\d.])(?!\s*X)", text):
        add(f"2D:{m.group(1)}X{m.group(2)}")

    for m in re.finditer(rf"(?<![A-Z0-9])([DLH])\s*=\s*({num})(?![\d.])", text):
        add(f"EQ:{m.group(1)}={m.group(2)}")

    for m in re.finditer(r'(?:(\d+)\s+)?(\d+)\s*/\s*(\d+)\s*"', text):
        whole = f"{m.group(1)}+" if m.group(1) else ""
        add(f"FR:{whole}{m.group(2)}/{m.group(3)}IN")

    return out


# ---------------------------------------------------------------------------
# Escape
# ---------------------------------------------------------------------------


@extractor("regex_feature")
def regex_feature(
    value: str, pattern: str = "", group: int = 0, ignore_case: bool = True
) -> list[str]:
    """Rasgos definidos por una expresión regular del perfil.

    La válvula de escape de la extracción: si tu dominio tiene una estructura
    que Cotejo no anticipó, la declaras aquí y el resto del motor la trata como
    cualquier otro rasgo::

        { extractor: regex_feature,
          params: { pattern: "LOTE\\\\s*([A-Z]{2}\\\\d{4})", group: 1 } }
    """
    if not pattern:
        return []
    flags = re.IGNORECASE if ignore_case else 0
    out: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(pattern, value, flags):
        try:
            item = match.group(group)
        except (IndexError, re.error):  # pragma: no cover - patrón del usuario
            continue
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out

