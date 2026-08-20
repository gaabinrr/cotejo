"""Explicabilidad: convertir lo que hizo el motor en algo que se pueda leer.

Todo lo que se produce aquí es texto plano, sin colores ni dependencias de
interfaz. La CLI lo adorna, la interfaz gráfica lo dispone en un panel, y los
tests lo comparan tal cual.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Iterable

from .model import Group, Pair, QueryResult, Record, Signal, Trace, VetoResult
from .prepare import RecordBuilder

if TYPE_CHECKING:  # pragma: no cover
    from .profile import Profile

__all__ = [
    "render_trace",
    "render_features",
    "explain_value",
    "render_record",
    "render_pair",
    "render_group",
    "render_matches",
    "summarize_pair",
    "pair_summary",
    "render_summary",
    "PairSummary",
    "FieldComparison",
]

_MARK_CHANGED = "*"
_MARK_SAME = " "


def render_trace(trace: Trace, *, show_unchanged: bool = True, indent: str = "  ") -> str:
    """Dibuja la traza de normalización paso a paso.

    Un asterisco marca las reglas que efectivamente cambiaron el valor; las
    demás se muestran como "sin cambio" para dejar claro que sí se aplicaron.
    """
    lines = [f"{indent}entrada  {_quote(trace.source)}"]
    steps = trace.steps if show_unchanged else trace.changed_steps
    if not steps:
        lines.append(f"{indent}(sin reglas de normalización)")
    for step in steps:
        mark = _MARK_CHANGED if step.changed else _MARK_SAME
        shown = _quote(step.after) if step.changed else "(sin cambio)"
        params = _format_params(step.params)
        lines.append(f"{indent}{mark} {step.index:02d} {step.rule}{params}  ->  {shown}")
    lines.append(f"{indent}salida   {_quote(trace.result)}")
    return "\n".join(lines)


def render_features(features: dict[str, Any], *, indent: str = "  ") -> str:
    """Dibuja los rasgos extraídos de un valor."""
    if not features:
        return f"{indent}(sin rasgos extraídos)"
    width = max(len(name) for name in features)
    lines: list[str] = []
    for name, value in features.items():
        lines.append(f"{indent}{name.ljust(width)}  {_format_feature(value)}")
    return "\n".join(lines)


def explain_value(builder: RecordBuilder, column: str, value: Any) -> str:
    """Explicación completa de un valor: normalización y rasgos.

    Es la respuesta a "¿qué le hace exactamente el sistema a mis datos?". En
    lugar de describir la normalización agresiva en prosa, la muestra sobre el
    dato de quien pregunta.
    """
    plan = builder.plan(column)
    trace = plan.pipeline.trace(value)
    features = builder.features_of(column, trace.result)

    partes = [
        f"columna: {column}   rol: {plan.role.value}",
        "",
        "normalización",
        render_trace(trace),
    ]
    if plan.extractors:
        partes += ["", "rasgos extraídos", render_features(features)]
    return "\n".join(partes)


def render_record(record: Record, *, columns: Iterable[str] | None = None) -> str:
    """Vista compacta de un registro ya procesado."""
    wanted = list(columns) if columns is not None else list(record.normalized)
    lines = [f"registro {record.key}"]
    width = max((len(c) for c in wanted), default=0)
    for column in wanted:
        original = record.raw.get(column)
        normalized = record.normalized.get(column, "")
        flecha = "  ->  " if str(original or "") != normalized else "  ==  "
        lines.append(f"  {column.ljust(width)}  {_quote(original)}{flecha}{_quote(normalized)}")
        for name, value in (record.features.get(column) or {}).items():
            lines.append(f"  {' ' * width}    {name}: {_format_feature(value)}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------


def _quote(value: Any) -> str:
    if value is None:
        return '""'
    return f'"{value}"'


def _format_feature(value: Any) -> str:
    if isinstance(value, list):
        return "[" + ", ".join(str(v) for v in value) + "]" if value else "(vacío)"
    return str(value)


def _format_params(params: dict[str, Any]) -> str:
    if not params:
        return ""
    dentro = ", ".join(f"{k}={v!r}" for k, v in params.items())
    return f"({dentro})"


def render_pair(pair: "Pair", records: dict[str, Record] | None = None,
                columns: Iterable[str] | None = None) -> str:
    """Por qué un par obtuvo el veredicto que obtuvo.

    Muestra las señales con su puntaje, los bonos, los vetos que se evaluaron y
    el que aplicó, si lo hubo. Es la pantalla que convierte al sistema en algo
    revisable: nadie debería tener que confiar en un número sin ver de dónde
    salió.
    """
    explanation = pair.explanation
    veto = explanation.veto_applied
    veredicto = "DESCARTADO" if veto else f"{pair.score:.0f}"
    lines = [f"par {pair.left} <-> {pair.right}   {veredicto}"]

    if records:
        wanted = list(columns) if columns is not None else None
        for key in (pair.left, pair.right):
            record = records.get(key)
            if record is None:
                continue
            campos = wanted if wanted is not None else list(record.normalized)
            valores = "  ".join(
                f"{c}={_quote(record.norm(c))}" for c in campos if record.norm(c)
            )
            lines.append(f"  {key}: {valores}")

    if explanation.signals:
        lines.append("  señales")
        for signal in explanation.signals:
            lines.append(f"    {signal.describe()}")
    if explanation.bonuses:
        for reason, points in explanation.bonuses:
            lines.append(f"    [si] bono: {reason} -> {points:+.0f}")

    evaluados = len(explanation.vetoes_evaluated)
    if veto is not None:
        lines.append(f"  veto      {veto.rule}: {veto.reason}")
    elif evaluados:
        rescatados = [v for v in explanation.vetoes_evaluated if "(rescatado)" in v.reason]
        if rescatados:
            for v in rescatados:
                lines.append(f"  rescatado {v.rule}: {v.reason}")
            for reason in explanation.rescues:
                lines.append(f"            razón: {reason}")
        else:
            lines.append(f"  vetos     {evaluados} evaluados, ninguno aplicó")

    if veto is None and explanation.raw_score != pair.score:
        lines.append(f"  puntaje   {explanation.raw_score:.0f} -> {pair.score:.0f} (tope aplicado)")
    return "\n".join(lines)


def render_group(group: "Group", records: dict[str, Record],
                 columns: Iterable[str] | None = None) -> str:
    """Un grupo con su registro canónico arriba y los duplicados debajo."""
    lines = [f"grupo {group.group_id}  ({group.size} registros)"]
    canonical = records.get(group.canonical)
    wanted = list(columns) if columns is not None else (
        list(canonical.normalized) if canonical else []
    )

    def describe(key: str, label: str) -> str:
        record = records.get(key)
        if record is None:
            return f"  {label:>8}  {key}"
        valores = "  ".join(f"{_quote(record.raw.get(c))}" for c in wanted if record.raw.get(c))
        return f"  {label:>8}  {key}  {valores}"

    lines.append(describe(group.canonical, "original"))
    for key in group.members:
        lines.append(describe(key, f"{group.scores.get(key, 0):.0f}%"))
    return "\n".join(lines)


def render_matches(
    result: QueryResult,
    records: dict[str, Record],
    profile: "Profile | None" = None,
    columns: Iterable[str] | None = None,
    limit: int = 5,
) -> str:
    """Lo que se encontró para una consulta, en orden de parecido.

    Es la vista del modo búsqueda: arriba lo que se preguntó, debajo los
    candidatos con su porcentaje. Cuando no hay ninguno lo dice con todas sus
    letras, porque *no está en el catálogo* es una respuesta y conviene que se
    lea como tal, no como un hueco.
    """
    query = records.get(result.query)
    wanted = list(columns) if columns is not None else (
        list(query.normalized) if query else []
    )

    def describe(record: Record | None, key: str) -> str:
        if record is None:
            return key
        valores = "  ".join(_quote(record.raw.get(c)) for c in wanted if record.raw.get(c))
        return f"{record.key}  {valores}"

    lines = [f"consulta {describe(query, result.query)}"]
    if not result.matches:
        lines.append("     sin coincidencias en el catálogo")
        return "\n".join(lines)

    for position, pair in enumerate(result.matches[:limit], start=1):
        candidate = records.get(pair.right)
        franja = _band(pair.score, profile)
        marca = f"{pair.score:.0f}%"
        lines.append(f"  {position}. {marca:>4}  {describe(candidate, pair.right)}")
        motivos = [s.name for s in pair.explanation.signals if s.active]
        detalle = ", ".join(motivos) if motivos else "sin señales activas"
        lines.append(f"        {franja} · {detalle}")
    restantes = len(result.matches) - limit
    if restantes > 0:
        lines.append(f"     (+{restantes} candidatos más)")
    return "\n".join(lines)


def _band(score: float, profile: "Profile | None") -> str:
    """En qué franja cae un puntaje. Sin perfil, solo el número."""
    if profile is None:
        return ""
    t = profile.thresholds
    if score >= t.safe_duplicate:
        return "duplicado_seguro"
    return "revisar" if score >= t.review else "dudoso"


# ---------------------------------------------------------------------------
# Resumen en lenguaje común
# ---------------------------------------------------------------------------

#: Cómo se dice, en palabras, cada tipo de evidencia a favor.
#: El nombre de la columna va entre comillas angulares: es un dato del archivo
#: de quien usa el programa, y así la frase funciona con cualquier nombre sin
#: pelearse con el género ni con los artículos.
_SIGNAL_PHRASES: dict[str, str] = {
    "exact": "«{campo}» es exactamente igual en los dos",
    "prefix": "«{campo}» empieza igual en los dos",
    "levenshtein": "«{campo}» es casi idéntico",
    "jaro_winkler": "«{campo}» se escribe casi igual",
    "jaccard": "«{campo}» dice prácticamente lo mismo",
    "containment": "«{campo}» de uno está contenido en el del otro",
    "tfidf_cosine": "«{campo}» dice prácticamente lo mismo",
    "shared_token": "Comparten el mismo valor en «{campo}»",
    "numeric_tolerance": "Las cifras de «{campo}» coinciden",
}

#: Cómo se dice, en palabras, cada motivo de descarte.
_VETO_PHRASES: dict[str, str] = {
    "attribute_differs": "«{campo}» no coincide",
    "measure_differs": "La medida de «{campo}» no es la misma",
    "unit_differs": "«{campo}» tiene la misma cifra, pero con distinta unidad",
    "exclusive_numeric_token": "En «{campo}», cada uno tiene números propios que el otro no tiene",
    "segment_numeric_divergence": "En «{campo}» son de la misma familia, pero no el mismo: cambia un tramo",
    "sequential_suffix": "Los valores de «{campo}» son correlativos: solo cambia un dígito al final",
    "blocked_words": "Uno de los dos no describe un artículo",
    "protected_tokens": "No coincide un valor que en este catálogo distingue productos",
    "partition_mismatch": "No deben compararse entre sí",
    "regex_veto": "Hay una marca en el texto que los distingue",
}

#: Rasgos que, si coinciden, significan que el campo es el mismo aunque el
#: texto no lo parezca. Los tokens quedan fuera a propósito: compartir una
#: palabra no convierte dos descripciones en la misma.
_EQUIVALENCE_FEATURES = ("canonical_codes", "measures", "dimensions")

_MAX_VALUE = 46


@dataclass(frozen=True)
class FieldComparison:
    """Cómo quedó una columna al enfrentar los dos registros."""

    column: str
    left: str
    right: str
    equal: bool
    written_differently: bool = False


@dataclass
class PairSummary:
    """El par explicado en piezas, sin decidir todavía cómo se va a mostrar.

    Separar el contenido de su presentación permite que la consola lo imprima
    como texto y la ventana lo muestre con formato, sin escribir dos veces la
    lógica de qué contar.
    """

    left_key: str
    right_key: str
    score: float
    rejected: bool
    verdict: str
    fields: list[FieldComparison] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def same(self) -> list[FieldComparison]:
        return [f for f in self.fields if f.equal]

    @property
    def different(self) -> list[FieldComparison]:
        return [f for f in self.fields if not f.equal]

    @property
    def reasons_title(self) -> str:
        return "Por qué se descartó" if self.rejected else "Por qué se propuso"


def pair_summary(
    pair: "Pair", records: dict[str, Record], profile: "Profile"
) -> PairSummary:
    """Explica un par como se lo contarías a alguien que no programó el sistema.

    La versión técnica —``render_pair``— es la que sirve para depurar un perfil:
    dice qué comparador se activó, con qué puntaje y contra qué umbral. Pero
    quien está revisando un catálogo no necesita eso; necesita saber en qué se
    parecen los dos registros, en qué se diferencian y por qué el sistema
    concluyó lo que concluyó.

    Solo se miran los campos que deciden —códigos, descripciones, atributos y
    medidas—. Las existencias, las fechas y las particiones se quedan fuera
    porque nunca participaron en el juicio y solo harían ruido.
    """
    from .model import FieldRole

    left = records.get(pair.left)
    right = records.get(pair.right)
    veto = pair.explanation.veto_applied

    # Se nombra a cada registro con la clave que trae en su archivo. La
    # identidad interna lleva el origen delante cuando se cruzan dos, y eso es
    # asunto del motor, no de quien está leyendo la explicación.
    left_key = _named(left, pair.left)
    right_key = _named(right, pair.right)

    summary = PairSummary(
        left_key=left_key,
        right_key=right_key,
        score=pair.score,
        rejected=veto is not None,
        verdict=_verdict(pair, profile, veto is not None, left_key, right_key),
        reasons=_reasons(pair, profile, veto),
    )

    if left is not None and right is not None:
        columns = [
            f.column
            for f in profile.fields
            if f.role in (FieldRole.CODE, FieldRole.TEXT, FieldRole.ATTRIBUTE, FieldRole.MEASURE)
        ]
        summary.fields = _compare_fields(left, right, columns)

    return summary


def summarize_pair(
    pair: "Pair",
    records: dict[str, Record],
    profile: "Profile",
    max_fields: int = 8,
) -> str:
    """El resumen del par, ya escrito como texto plano."""
    return render_summary(pair_summary(pair, records, profile), max_fields=max_fields)


def render_summary(summary: PairSummary, max_fields: int = 8) -> str:
    """Dibuja el resumen en texto, con los campos alineados en columnas."""
    lines = [summary.verdict, ""]

    for title, group in (("Coinciden en", summary.same), ("Se diferencian en", summary.different)):
        if not group:
            continue
        lines.append(title)
        lines += _field_lines(group[:max_fields])
        if len(group) > max_fields:
            lines.append(f"    …y {len(group) - max_fields} campo(s) más")
        lines.append("")

    lines.append(summary.reasons_title)
    lines += [f"    · {reason}" for reason in summary.reasons]
    return "\n".join(lines).rstrip()


#: Cómo se nombra en voz alta cada origen cuando se cruzan dos archivos.
_SOURCE_WORDS = {"consulta": "consulta", "catalogo": "catálogo"}


def _named(record: Record | None, fallback: str) -> str:
    """Cómo se llama este registro en la explicación.

    Con un solo archivo, por su clave y ya está. Con dos, hace falta decir de
    cuál viene: «1 y 1» no dice nada, «consulta 1 y catálogo 1» sí."""
    if record is None:
        return fallback
    if not record.source:
        return record.key
    return f"{_SOURCE_WORDS.get(record.source, record.source)} {record.key}"


def _verdict(
    pair: "Pair",
    profile: "Profile",
    rejected: bool,
    left_key: str | None = None,
    right_key: str | None = None,
) -> str:
    """La conclusión, en una frase, antes de cualquier detalle."""
    izquierda = left_key or pair.left
    derecha = right_key or pair.right
    if rejected:
        return f"{izquierda} y {derecha}: no son el mismo"

    thresholds = profile.thresholds
    if pair.score >= thresholds.safe_duplicate:
        frase = "casi con seguridad son el mismo"
    elif pair.score >= thresholds.review:
        frase = "probablemente sean el mismo, conviene revisarlos"
    else:
        frase = "se parecen, pero la evidencia es débil"
    return f"{izquierda} y {derecha}: {frase}  ({pair.score:.0f} de 100)"


def _equivalent(left: Record, right: Record, column: str) -> bool:
    """¿El sistema considera que este campo es el mismo, aunque no se escriba igual?

    Es la diferencia entre comparar cadenas y comparar significados. ``REF-1001``
    y ``REF 1001`` producen el mismo código canónico, y ``355 ml`` y ``355ml``
    la misma medida: decir que "se diferencian" sería contradecir a la propia
    herramienta, que los está tratando como iguales.
    """
    for name in _EQUIVALENCE_FEATURES:
        a = left.feature(column, name) or []
        b = right.feature(column, name) or []
        if a and b and set(a) & set(b):
            return True
    return False


def _compare_fields(
    left: Record, right: Record, columns: list[str]
) -> list[FieldComparison]:
    """Enfrenta columna por columna, distinguiendo igual de equivalente.

    Se compara el valor normalizado —y, si no basta, los rasgos— pero se
    muestra siempre el original: así una coincidencia real no se esconde, y
    tampoco se oculta que los dos registros están capturados de forma distinta.
    """
    out: list[FieldComparison] = []

    for column in columns:
        a_norm, b_norm = left.norm(column), right.norm(column)
        a_raw = _short(left.raw.get(column))
        b_raw = _short(right.raw.get(column))

        if not a_norm and not b_norm:
            continue

        if a_norm == b_norm:
            out.append(
                FieldComparison(column, a_raw, b_raw, True, written_differently=a_raw != b_raw)
            )
        elif _equivalent(left, right, column):
            out.append(FieldComparison(column, a_raw, b_raw, True, written_differently=True))
        else:
            out.append(
                FieldComparison(column, a_raw or "(vacío)", b_raw or "(vacío)", False)
            )

    return out


def _field_lines(fields: list[FieldComparison]) -> list[str]:
    width = max((len(f.column) for f in fields), default=0)
    lines = []
    for f in fields:
        if not f.equal:
            valor = f"{f.left}   frente a   {f.right}"
        elif f.written_differently:
            valor = (
                f"{f.left}   y   {f.right}   (escrito distinto)"
                if f.left != f.right
                else f"{f.left}   (escrito distinto)"
            )
        else:
            valor = f.left
        lines.append(f"    {f.column.ljust(width)}   {valor}")
    return lines


def _reasons(pair: "Pair", profile: "Profile", veto: "VetoResult | None") -> list[str]:
    """Las razones del veredicto, una por línea y sin jerga."""
    if veto is not None:
        frase = _VETO_PHRASES.get(veto.rule, "Una comprobación de descarte lo rechazó")
        frase = frase.format(campo=_field_name(veto.reason) or "un campo")
        return [f"{frase}{_detail(veto.reason)}."]

    lines: list[str] = []

    # Varias señales pueden hablar de la misma columna —compartir el código y
    # además parecerse letra a letra—. Decirlo dos veces no informa más; se
    # conserva la más contundente, que es la que aportó más puntos.
    mejor_por_columna: dict[str, Signal] = {}
    for signal in pair.explanation.signals:
        if not signal.active:
            continue
        actual = mejor_por_columna.get(signal.column)
        if actual is None or signal.points > actual.points:
            mejor_por_columna[signal.column] = signal

    vistas: set[str] = set()
    for signal in mejor_por_columna.values():
        plantilla = _SIGNAL_PHRASES.get(signal.comparator, "Se parecen en «{campo}»")
        frase = plantilla.format(campo=signal.column)
        if frase in vistas:
            continue
        vistas.add(frase)
        lines.append(f"{frase}.")

    if pair.explanation.bonuses:
        lines.append("Varias señales distintas apuntan en la misma dirección.")

    for reason in pair.explanation.rescues:
        lines.append(f"{_tidy(reason)}.")

    evaluados = len(pair.explanation.vetoes_evaluated)
    if evaluados:
        lines.append(
            f"Ninguna de las {evaluados} comprobaciones de descarte encontró "
            "un motivo para separarlos."
        )

    if not lines:
        lines.append("No hay evidencia suficiente para afirmar nada.")
    return lines


def _field_name(reason: str) -> str:
    """Saca el nombre de la columna del motivo del veto, si lo trae."""
    if ":" in reason:
        candidato = reason.split(":", 1)[0].strip()
        if candidato and " " not in candidato:
            return candidato
    return ""


def _detail(reason: str) -> str:
    """El detalle concreto del veto, ya redactado por la propia regla."""
    if ":" not in reason:
        return f" ({reason})" if reason else ""
    resto = reason.split(":", 1)[1].strip()
    return f": {resto}" if resto else ""


def _tidy(text: str) -> str:
    limpio = " ".join(text.split()).rstrip(".")
    return limpio[0].upper() + limpio[1:] if limpio else limpio


def _short(value: Any) -> str:
    text = "" if value is None else str(value).strip()
    return text if len(text) <= _MAX_VALUE else text[: _MAX_VALUE - 1] + "…"
