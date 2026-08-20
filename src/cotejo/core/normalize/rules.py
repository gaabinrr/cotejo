"""Reglas de normalización.

Cada regla es una función pura ``(value, **params) -> str`` registrada en el
catálogo. El perfil decide cuáles se aplican, en qué orden y con qué
parámetros: no hay una normalización "correcta" universal, hay una adecuada
para cada dominio.

Las reglas están agrupadas por lo que hacen:

* **Limpieza**            trim, collapse_spaces, strip_invisible
* **Unificación**         unify_dashes, unify_quotes, strip_accents, uppercase
* **Separadores**         replace_chars, separators_to_space, contextual_dot
* **Estructura**          merge_alphanumeric_segments, decimal_comma_to_dot
* **Vocabulario**         expand_abbreviations, remove_stopwords
* **Escape**              regex_replace
"""

from __future__ import annotations

import re
import unicodedata

from ..registry import normalizer
from .stopwords import BY_LANGUAGE, SPANISH

__all__ = ["DASHES", "QUOTES", "INVISIBLE"]

# ---------------------------------------------------------------------------
# Tablas de caracteres
# ---------------------------------------------------------------------------

#: Todas las variantes Unicode de guion que aparecen en datos reales.
DASHES = "‐‑‒–—―⁃−－"

#: Comillas tipográficas y angulares.
QUOTES = {
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "‘": "'", "’": "'", "‚": "'", "′": "'", "″": '"',
}

#: Caracteres que no se ven pero rompen las comparaciones exactas.
INVISIBLE = "​‌‍﻿­⁠"

#: Equivalencias que la descomposición Unicode no resuelve por sí sola.
_SPECIAL_LETTERS = {
    "ß": "ss", "ẞ": "SS", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE",
    "ø": "o", "Ø": "O", "ð": "d", "Ð": "D", "þ": "th", "Þ": "TH",
    "ł": "l", "Ł": "L",
}

#: Centinelas en la zona de uso privado de Unicode: protegen la eñe de la
#: descomposición NFKD sin riesgo de colisionar con datos reales.
_ENYE_LOWER = "\ue000"
_ENYE_UPPER = "\ue001"

_PUNCTUATION = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"


def _is_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def _is_ascii_letter(ch: str) -> bool:
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z")


# ---------------------------------------------------------------------------
# Limpieza
# ---------------------------------------------------------------------------


@normalizer("trim")
def trim(value: str) -> str:
    """Quita espacios al principio y al final."""
    return value.strip()


@normalizer("collapse_spaces")
def collapse_spaces(value: str) -> str:
    """Convierte cualquier secuencia de espacios en blanco en un solo espacio.

    Incluye tabulaciones y saltos de línea, que en datos exportados de sistemas
    corporativos aparecen dentro de las celdas con más frecuencia de la que uno
    esperaría.
    """
    return re.sub(r"\s+", " ", value).strip()


@normalizer("strip_invisible")
def strip_invisible(value: str, nbsp_to_space: bool = True) -> str:
    """Elimina caracteres invisibles y, opcionalmente, convierte el NBSP en espacio.

    Los espacios de ancho cero y las marcas BOM son la causa más común de que
    dos valores idénticos a la vista no coincidan al compararlos.
    """
    out = value.translate({ord(c): None for c in INVISIBLE})
    if nbsp_to_space:
        out = out.replace(" ", " ").replace(" ", " ")
    return out


# ---------------------------------------------------------------------------
# Unificación
# ---------------------------------------------------------------------------


@normalizer("unify_dashes")
def unify_dashes(value: str) -> str:
    """Convierte cualquier variante de guion Unicode en el guion ASCII."""
    return value.translate({ord(c): "-" for c in DASHES})


@normalizer("unify_quotes")
def unify_quotes(value: str) -> str:
    """Convierte comillas tipográficas y angulares en comillas ASCII."""
    return value.translate({ord(k): v for k, v in QUOTES.items()})


@normalizer("strip_accents")
def strip_accents(value: str, keep_enye: bool = False) -> str:
    """Sustituye las letras acentuadas por su equivalente sin acento.

    Con ``keep_enye`` activo, la eñe sobrevive. Conviene activarlo cuando el
    campo contiene nombres propios en español, donde ``PENA`` y ``PEÑA`` son
    apellidos distintos; conviene dejarlo apagado en códigos y descripciones
    técnicas, donde la eñe suele ser ruido de captura.
    """
    out = value
    for src_ch, dst in _SPECIAL_LETTERS.items():
        out = out.replace(src_ch, dst)
    if keep_enye:
        out = out.replace("ñ", _ENYE_LOWER).replace("Ñ", _ENYE_UPPER)
    decomposed = unicodedata.normalize("NFKD", out)
    out = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    if keep_enye:
        out = out.replace(_ENYE_LOWER, "ñ").replace(_ENYE_UPPER, "Ñ")
    return out


@normalizer("uppercase")
def uppercase(value: str) -> str:
    """Pasa todo a mayúsculas."""
    return value.upper()


@normalizer("lowercase")
def lowercase(value: str) -> str:
    """Pasa todo a minúsculas."""
    return value.lower()


# ---------------------------------------------------------------------------
# Separadores
# ---------------------------------------------------------------------------


@normalizer("replace_chars")
def replace_chars(value: str, mapping: dict[str, str] | None = None) -> str:
    """Sustituye caracteres o secuencias según un diccionario del perfil.

    Las claves pueden tener más de un carácter, lo que la vuelve útil para
    unificar separadores compuestos::

        { rule: replace_chars,
          params: { mapping: { "#": "-", " / ": ";" } } }

    La almohadilla como separador alternativo al guion y la barra rodeada de
    espacios como separador de códigos son dos convenciones frecuentes en
    catálogos capturados a mano.
    """
    if not mapping:
        return value
    out = value
    for src, dst in mapping.items():
        out = out.replace(src, dst)
    return out


@normalizer("separators_to_space")
def separators_to_space(value: str, chars: str = "_") -> str:
    """Convierte en espacio los caracteres indicados.

    El guion bajo funciona como separador en la gran mayoría de los catálogos,
    de ahí que sea el valor por omisión.
    """
    return value.translate({ord(c): " " for c in chars})


@normalizer("contextual_dot")
def contextual_dot(value: str) -> str:
    """Convierte en espacio los puntos que no separan dígitos.

    Un punto entre dos cifras es parte del número y se conserva; en cualquier
    otra posición es puntuación y separa palabras::

        "NR.39"      -> "NR 39"
        "CILINDRO."  -> "CILINDRO"
        "2.5 MM"     -> "2.5 MM"
        "2.1.7"      -> "2.1.7"
    """
    out: list[str] = []
    last = len(value) - 1
    for i, ch in enumerate(value):
        if ch != ".":
            out.append(ch)
            continue
        prev_digit = i > 0 and _is_digit(value[i - 1])
        next_digit = i < last and _is_digit(value[i + 1])
        out.append("." if prev_digit and next_digit else " ")
    return "".join(out)


@normalizer("decimal_comma_to_dot")
def decimal_comma_to_dot(value: str) -> str:
    """Convierte la coma decimal en punto, solo cuando separa dos dígitos.

    Deja intactas las comas que separan elementos de una enumeración::

        "40X8,7"   -> "40X8.7"
        "MM, 84"   -> "MM, 84"
    """
    return re.sub(r"(?<=\d),(?=\d)", ".", value)


@normalizer("strip_degree_sign")
def strip_degree_sign(value: str, replacement: str = " ") -> str:
    """Sustituye el símbolo de grado, que casi nunca aporta a la comparación."""
    return value.replace("°", replacement).replace("º", replacement)


@normalizer("strip_punctuation")
def strip_punctuation(value: str, keep: str = "", replacement: str = " ") -> str:
    """Elimina la puntuación ASCII, salvo los caracteres listados en ``keep``."""
    targets = set(_PUNCTUATION) - set(keep)
    return value.translate({ord(c): replacement for c in targets})


# ---------------------------------------------------------------------------
# Estructura
# ---------------------------------------------------------------------------


def _is_mergeable_segment(segment: str) -> bool:
    """Un segmento se puede fusionar si contiene un dígito o es una sola letra."""
    if not segment:
        return False
    if any(_is_digit(c) for c in segment):
        return True
    return len(segment) == 1 and _is_ascii_letter(segment)


@normalizer("merge_alphanumeric_segments")
def merge_alphanumeric_segments(value: str, separator: str = "-") -> str:
    """Une los segmentos de un código partido por guiones, si todos son código.

    Resuelve el caso de que el mismo identificador aparezca escrito de formas
    distintas según quien lo capturó. Una palabra se fusiona solo si *todos*
    sus segmentos parecen código, de manera que las palabras compuestas
    sobreviven::

        "39-D-1301"   -> "39D1301"
        "66-38D"      -> "6638D"
        "30-MM"       -> "30-MM"      (MM son dos letras: no es código)
        "MOTOR-BOMBA" -> "MOTOR-BOMBA"
    """
    words = value.split(" ")
    out: list[str] = []
    for word in words:
        if separator not in word:
            out.append(word)
            continue
        segments = word.split(separator)
        if all(_is_mergeable_segment(s) for s in segments):
            out.append("".join(segments))
        else:
            out.append(word)
    return " ".join(out)


# ---------------------------------------------------------------------------
# Vocabulario
# ---------------------------------------------------------------------------


@normalizer("expand_abbreviations")
def expand_abbreviations(
    value: str, mapping: dict[str, str] | None = None, word_boundary: bool = True
) -> str:
    """Expande abreviaturas propias del dominio.

    Es una de las reglas más rentables y de las más específicas: nadie fuera de
    tu organización sabe que ``P/`` significa ``PARA`` o que ``TORN`` es
    ``TORNILLO``. Por eso vive en el perfil y no en el código::

        { rule: expand_abbreviations,
          params: { mapping: { "P/": "PARA ", "TORN": "TORNILLO" } } }
    """
    if not mapping:
        return value
    out = value
    for src, dst in mapping.items():
        if not src:
            continue
        if word_boundary:
            # El límite se exige solo del lado donde la abreviatura es
            # alfanumérica. Así "TORN" no coincide dentro de "TORNEADO", pero
            # "P/" sí expande en "P/CILINDRO": la barra ya delimita.
            left = r"(?<![A-Za-z0-9])" if src[0].isalnum() else ""
            right = r"(?![A-Za-z0-9])" if src[-1].isalnum() else ""
            out = re.sub(left + re.escape(src) + right, dst, out)
        else:
            out = out.replace(src, dst)
    return out


@normalizer("remove_stopwords")
def remove_stopwords(
    value: str, words: list[str] | None = None, language: str = "es"
) -> str:
    """Elimina palabras vacías, que aparecen en todo y no discriminan nada.

    Sin ``words``, usa la lista del idioma indicado. La comparación no
    distingue mayúsculas.
    """
    stops = {w.upper() for w in words} if words else set(BY_LANGUAGE.get(language, SPANISH))
    kept = [tok for tok in value.split(" ") if tok and tok.upper() not in stops]
    return " ".join(kept)


# ---------------------------------------------------------------------------
# Escape
# ---------------------------------------------------------------------------


@normalizer("regex_replace")
def regex_replace(
    value: str, pattern: str = "", replacement: str = "", ignore_case: bool = False
) -> str:
    """Sustitución por expresión regular, para lo que las demás reglas no cubran.

    Es la válvula de escape del sistema: si tu dominio tiene una peculiaridad
    que Cotejo no anticipó, la declaras aquí sin escribir código.
    """
    if not pattern:
        return value
    flags = re.IGNORECASE if ignore_case else 0
    return re.sub(pattern, replacement, value, flags=flags)
