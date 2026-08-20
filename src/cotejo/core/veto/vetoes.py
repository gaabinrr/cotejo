"""Vetos: las heurísticas que descartan pares.

Un veto anula el par sin importar cuánto puntaje haya acumulado. Es la parte
más valiosa del sistema y la que más conocimiento de dominio concentra, porque
saber qué **no** es un duplicado suele ser más difícil que notar qué se parece.

Todos siguen el mismo criterio de prudencia: un veto solo actúa cuando **ambos**
registros traen el dato en cuestión. Si a uno le falta, no hay divergencia que
declarar, solo información incompleta — y descartar por falta de datos
escondería duplicados reales.

Se evalúan antes de calcular el puntaje: son baratos y eliminan la mayoría de
los candidatos, así que evitan el trabajo costoso de medir distancias en pares
que ya sabemos que no van a ninguna parte.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from ..model import Record, VetoResult
from ..registry import veto

__all__ = ["values_of"]

_PURE_NUMBER = re.compile(r"^\d+$")


def values_of(record: Record, column: str, feature: str | None) -> list[str]:
    """Los rasgos de una columna, o su valor normalizado si no se pide rasgo."""
    if feature:
        return [str(v) for v in (record.feature(column, feature) or [])]
    value = record.norm(column)
    return [value] if value else []


def _no(rule: str) -> VetoResult:
    return VetoResult(False, rule=rule)


# ---------------------------------------------------------------------------
# Divergencia numérica
# ---------------------------------------------------------------------------


@veto("exclusive_numeric_token")
def exclusive_numeric_token(
    left: Record,
    right: Record,
    column: str = "",
    feature: str = "numeric_tokens",
    min_length: int = 1,
    ignore_tokenization: bool = True,
) -> VetoResult:
    """Cada lado tiene un número que el otro no tiene.

    En una descripción técnica los números son los discriminadores más fiables:
    ``M5`` y ``M6`` son tornillos distintos, ``6203`` y ``6204`` rodamientos
    distintos. Cuando ambos textos traen números y cada uno tiene alguno propio,
    hablan de cosas diferentes por mucho que el resto coincida.

    La condición es simétrica a propósito. Si los números de un lado son un
    subconjunto de los del otro no hay divergencia: es una descripción más
    detallada que la otra, y bien puede ser el mismo artículo.

    Con ``ignore_tokenization`` —activo por omisión— tampoco se declara
    divergencia cuando los dos lados contienen exactamente las mismas cifras y
    solo cambia dónde se partieron::

        "55-57D 216518"   ->  55 · 57D · 216518
        "5557D 216518"    ->  5557D · 216518

    Son el mismo código escrito sin el guion. Sin esta comprobación el veto lo
    descartaría, que es justo lo contrario de lo que debe hacer: la herramienta
    existe para reconocer el mismo dato capturado de formas distintas.
    """
    rule = "exclusive_numeric_token"
    todos_a = values_of(left, column, feature)
    todos_b = values_of(right, column, feature)
    a = {t for t in todos_a if len(t) >= min_length}
    b = {t for t in todos_b if len(t) >= min_length}
    if not a or not b:
        return _no(rule)

    only_a = a - b
    only_b = b - a
    # La comprobación de tokenización mira los tokens completos, sin el filtro
    # de longitud: descartar los cortos escondería justo la parte que se movió
    # de sitio al partir el código de otra forma.
    if only_a and only_b and ignore_tokenization and _same_digits(todos_a, todos_b):
        return _no(rule)
    if only_a and only_b:
        return VetoResult(
            True,
            f"{column}: {_sample(only_a)} solo en uno, {_sample(only_b)} solo en el otro",
            rule=rule,
        )
    return _no(rule)


@veto("segment_numeric_divergence")
def segment_numeric_divergence(
    left: Record, right: Record, column: str = "", feature: str = "segments"
) -> VetoResult:
    """Misma estructura de código, con un único tramo numérico distinto.

    Dos códigos con la misma cantidad de tramos que difieren en exactamente uno,
    y ese tramo es puramente numérico en ambos lados, son miembros de la misma
    familia de producto, no el mismo producto::

        N230-026-01-01-02-04   contra   N230-026-01-01-02-13
        PIPE-50-A              contra   PIPE-100-A

    Si difieren en dos tramos o más, la regla no opina: son códigos demasiado
    distintos y de eso se encargan las otras señales.
    """
    rule = "segment_numeric_divergence"
    a = values_of(left, column, feature)
    b = values_of(right, column, feature)
    if len(a) != len(b) or len(a) < 2:
        return _no(rule)

    differences = [(x, y) for x, y in zip(a, b) if x != y]
    if len(differences) != 1:
        return _no(rule)

    x, y = differences[0]
    if _PURE_NUMBER.match(x) and _PURE_NUMBER.match(y):
        return VetoResult(True, f"{column}: {x} contra {y}", rule=rule)
    return _no(rule)


@veto("sequential_suffix")
def sequential_suffix(left: Record, right: Record, column: str = "") -> VetoResult:
    """Códigos correlativos: la única diferencia es un dígito al final.

    Cubre las dos formas en que aparece el caso::

        T101  contra  T102      (un dígito sustituido)
        T1    contra  T10       (un dígito añadido)

    Son numeraciones de serie, y una distancia de edición de uno las declararía
    casi idénticas. Este veto existe justamente para corregir ese exceso de
    confianza de la similitud por caracteres.
    """
    rule = "sequential_suffix"
    a = left.norm(column)
    b = right.norm(column)
    if not a or not b or a == b or abs(len(a) - len(b)) > 1:
        return _no(rule)

    shortest = min(len(a), len(b))
    first_difference = next((i for i in range(shortest) if a[i] != b[i]), -1)

    # Caso 1: un dígito sustituido, y todo lo demás igual.
    if first_difference > 0:
        ca, cb = a[first_difference], b[first_difference]
        previous = a[first_difference - 1]
        if (
            ca.isdigit()
            and cb.isdigit()
            and (previous.isalnum() or previous in ".=")
            and a[first_difference + 1 : shortest] == b[first_difference + 1 : shortest]
            and len(a) == len(b)
        ):
            return VetoResult(True, f"{column}: {a} contra {b} (dígito final distinto)", rule=rule)

    # Caso 2: uno es prefijo del otro y el sobrante es un dígito.
    if first_difference == -1 and abs(len(a) - len(b)) == 1:
        longest = a if len(a) > len(b) else b
        if len(longest) >= 2 and longest[-1].isdigit() and longest[-2].isalnum():
            return VetoResult(True, f"{column}: {a} contra {b} (dígito añadido)", rule=rule)

    return _no(rule)


# ---------------------------------------------------------------------------
# Atributos y medidas
# ---------------------------------------------------------------------------


@veto("attribute_differs")
def attribute_differs(left: Record, right: Record, column: str = "") -> VetoResult:
    """El atributo existe en ambos y no coincide.

    El veto más simple y el más usado: dos marcas distintas, dos colores
    distintos, dos números de pieza distintos. Nunca es el mismo artículo.
    """
    rule = "attribute_differs"
    a, b = left.norm(column), right.norm(column)
    if a and b and a != b:
        return VetoResult(True, f"{column}: {a} contra {b}", rule=rule)
    return _no(rule)


@veto("measure_differs")
def measure_differs(
    left: Record,
    right: Record,
    column: str = "",
    feature: str = "measures",
    tolerance: float = 0.0,
) -> VetoResult:
    """Ambos declaran una medida y no es la misma.

    Es el veto que resuelve el caso del mismo producto en distinta
    presentación: idéntica descripción, idéntica marca, incluso idéntico código
    de referencia, pero 355 ML contra 600 ML son artículos diferentes.

    Con ``tolerance`` se admite un margen relativo, útil cuando la medida es
    aproximada o viene redondeada de distinta forma en cada sistema.
    """
    rule = "measure_differs"
    a = _by_unit(values_of(left, column, feature))
    b = _by_unit(values_of(right, column, feature))
    if not a or not b:
        return _no(rule)

    if set(a) != set(b):
        return VetoResult(
            True,
            f"{column}: unidades {sorted(a)} contra {sorted(b)}",
            rule=rule,
        )

    for unit, left_values in a.items():
        right_values = b[unit]
        if not any(_within(x, y, tolerance) for x in left_values for y in right_values):
            return VetoResult(
                True,
                f"{column}: {_sample(left_values)} {unit} contra {_sample(right_values)} {unit}",
                rule=rule,
            )
    return _no(rule)


@veto("unit_differs")
def unit_differs(
    left: Record, right: Record, column: str = "", feature: str = "measures"
) -> VetoResult:
    """La misma cifra con distinta unidad: 500 G contra 500 KG.

    Un descuido de captura frecuente, y uno que la comparación por texto no
    detecta porque las cadenas se parecen muchísimo.
    """
    rule = "unit_differs"
    a = _by_unit(values_of(left, column, feature))
    b = _by_unit(values_of(right, column, feature))
    if not a or not b:
        return _no(rule)
    if set(a) & set(b):
        return _no(rule)

    numbers_a = {v for values in a.values() for v in values}
    numbers_b = {v for values in b.values() for v in values}
    if numbers_a & numbers_b:
        return VetoResult(
            True, f"{column}: misma cifra con unidad {sorted(a)} contra {sorted(b)}", rule=rule
        )
    return _no(rule)


def _same_digits(a: Iterable[str], b: Iterable[str]) -> bool:
    """¿Los dos lados dicen las mismas cifras, solo que partidas distinto?

    Se comparan los tokens concatenados en orden. Si coinciden, la diferencia
    está en dónde se cortó el código, no en lo que dice.
    """
    return _joined(a) == _joined(b)


def _joined(tokens: Iterable[str]) -> str:
    return "".join(sorted(tokens, key=lambda t: (len(t), t)))


def _by_unit(measures: Iterable[str]) -> dict[str, list[float]]:
    """Agrupa medidas de la forma ``"355 ML"`` por unidad."""
    out: dict[str, list[float]] = {}
    for measure in measures:
        parts = str(measure).split()
        if len(parts) != 2:
            continue
        number, unit = parts
        try:
            out.setdefault(unit, []).append(float(number))
        except ValueError:
            continue
    return out


def _within(x: float, y: float, tolerance: float) -> bool:
    if x == y:
        return True
    scale = max(abs(x), abs(y))
    return scale > 0 and abs(x - y) / scale <= tolerance


# ---------------------------------------------------------------------------
# Vocabulario
# ---------------------------------------------------------------------------


@veto("blocked_words")
def blocked_words(
    left: Record,
    right: Record,
    words: list[str] | None = None,
    columns: list[str] | None = None,
) -> VetoResult:
    """Alguno de los dos contiene una palabra que invalida la comparación.

    Hay registros que no describen un artículo sino un trámite: *SEGÚN DIBUJO*,
    *PENDIENTE*, *NO USAR*. Se parecen entre sí porque comparten esas palabras,
    no porque hablen de lo mismo. Basta con que uno de los dos la traiga para
    que el par deje de tener sentido.
    """
    rule = "blocked_words"
    blocked = {w.upper() for w in (words or [])}
    if not blocked:
        return _no(rule)

    for record, side in ((left, "izquierdo"), (right, "derecho")):
        targets = columns if columns else list(record.normalized)
        for column in targets:
            tokens = {t.upper() for t in re.split(r"[^\w]+", record.norm(column)) if t}
            found = tokens & blocked
            if found:
                return VetoResult(
                    True, f"registro {side}: contiene {_sample(found)} en {column}", rule=rule
                )
    return _no(rule)


@veto("protected_tokens")
def protected_tokens(
    left: Record,
    right: Record,
    column: str = "",
    tokens: list[str] | None = None,
    feature: str = "numeric_tokens",
) -> VetoResult:
    """Tokens que nunca deben fusionarse si no aparecen en ambos lados.

    Pensado para los multipaquetes y las variantes numeradas: si en el
    vocabulario del dominio un ``6`` significa "paquete de seis", entonces
    ``6`` y ``8`` distinguen dos artículos aunque todo lo demás coincida, y un
    ``6`` frente a nada tampoco es lo mismo.
    """
    rule = "protected_tokens"
    protected = {t.upper() for t in (tokens or [])}
    if not protected:
        return _no(rule)

    a = {t.upper() for t in values_of(left, column, feature)} & protected
    b = {t.upper() for t in values_of(right, column, feature)} & protected
    if a == b:
        return _no(rule)
    if not a and not b:
        return _no(rule)
    return VetoResult(
        True, f"{column}: {_sample(a) or 'ninguno'} contra {_sample(b) or 'ninguno'}", rule=rule
    )


# ---------------------------------------------------------------------------
# Estructura y escape
# ---------------------------------------------------------------------------


@veto("partition_mismatch")
def partition_mismatch(
    left: Record, right: Record, column: str = "", scope: str = "within"
) -> VetoResult:
    """Los registros pertenecen a particiones que no deben compararse.

    Con ``scope: within`` solo se comparan registros de la misma partición
    (duplicados dentro de una tienda). Con ``scope: across``, solo de
    particiones distintas (el mismo artículo dado de alta en dos plantas).
    """
    rule = "partition_mismatch"
    a, b = left.norm(column), right.norm(column)
    if not a or not b:
        return _no(rule)
    if scope == "within" and a != b:
        return VetoResult(True, f"{column}: {a} contra {b}", rule=rule)
    if scope == "across" and a == b:
        return VetoResult(True, f"{column}: ambos en {a}", rule=rule)
    return _no(rule)


@veto("regex_veto")
def regex_veto(
    left: Record,
    right: Record,
    column: str = "",
    pattern: str = "",
    mode: str = "differs",
    ignore_case: bool = True,
) -> VetoResult:
    """Veto definido por una expresión regular del perfil.

    La válvula de escape: cuando el dominio tiene una marca que ninguna regla
    incluida reconoce, se declara aquí sin escribir código.

    Con ``mode: differs`` descarta si ambos lados traen coincidencias y no son
    las mismas — el patrón señala dónde está el discriminador. Con
    ``mode: matches`` descarta si cualquiera de los dos coincide, para excluir
    registros marcados de alguna manera.
    """
    rule = "regex_veto"
    if not pattern:
        return _no(rule)
    flags = re.IGNORECASE if ignore_case else 0
    a = set(re.findall(pattern, left.norm(column), flags))
    b = set(re.findall(pattern, right.norm(column), flags))

    if mode == "matches":
        if a or b:
            return VetoResult(True, f"{column}: coincide con {pattern}", rule=rule)
        return _no(rule)

    if a and b and a != b:
        return VetoResult(True, f"{column}: {_sample(a)} contra {_sample(b)}", rule=rule)
    return _no(rule)


def _number(value: Any) -> str:
    """Formatea una cifra como se escribiría a mano: 355, no 355.0."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _sample(values: Iterable[Any], limit: int = 3) -> str:
    items = sorted(_number(v) for v in values)
    if not items:
        return ""
    shown = ", ".join(items[:limit])
    return shown + (f" (+{len(items) - limit})" if len(items) > limit else "")
