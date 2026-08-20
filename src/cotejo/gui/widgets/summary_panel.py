"""El resumen de un par, con formato.

El núcleo produce la explicación como estructura; aquí se convierte en algo
cómodo de leer en pantalla. La prosa va en la fuente normal —es prosa, no
código— y los campos enfrentados en una tabla, que es lo que de verdad
necesita alineación.

Los nombres de columna vienen del núcleo entre comillas angulares. Aquí se
convierten en negrita: es el mismo énfasis, dicho en el idioma del medio.
"""

from __future__ import annotations

import html
import re

from ...core.explain import FieldComparison, PairSummary
from ..theme import FONT_STACK, PALETTE

__all__ = ["summary_to_html"]

_FIELD_MARK = re.compile(r"«([^»]+)»")


def summary_to_html(summary: PairSummary) -> str:
    """Convierte el resumen en HTML sencillo, del que entiende un QTextEdit."""
    color = PALETTE.critical if summary.rejected else _verdict_color(summary)

    partes = [
        f'<div style="font-family:{FONT_STACK}; font-size:13px; color:{PALETTE.ink};">',
        f'<p style="font-size:15px; font-weight:600; color:{color}; margin:0 0 12px 0;">'
        f"{html.escape(summary.verdict)}</p>",
    ]

    for title, group in (
        ("Coinciden en", summary.same),
        ("Se diferencian en", summary.different),
    ):
        if group:
            partes.append(_section(title, group))

    partes.append(_reasons(summary))
    partes.append("</div>")
    return "".join(partes)


def _verdict_color(summary: PairSummary) -> str:
    """Verde solo cuando el sistema está seguro; nunca sin la frase al lado."""
    return PALETTE.good if "casi con seguridad" in summary.verdict else PALETTE.ink


def _section(title: str, fields: list[FieldComparison]) -> str:
    filas = []
    for f in fields:
        filas.append(
            "<tr>"
            f'<td style="padding:2px 14px 2px 0; color:{PALETTE.ink_secondary}; '
            f'vertical-align:top; white-space:nowrap;">{html.escape(f.column)}</td>'
            f'<td style="padding:2px 0;">{_value(f)}</td>'
            "</tr>"
        )
    return (
        f'<p style="font-weight:600; margin:0 0 4px 0;">{title}</p>'
        f'<table cellspacing="0" cellpadding="0" style="margin:0 0 14px 12px;">'
        + "".join(filas)
        + "</table>"
    )


def _value(f: FieldComparison) -> str:
    nota = (
        f' <span style="color:{PALETTE.ink_muted};">(escrito distinto)</span>'
        if f.written_differently
        else ""
    )
    if not f.equal:
        return (
            f"{html.escape(f.left)}"
            f'<span style="color:{PALETTE.ink_muted};"> frente a </span>'
            f"{html.escape(f.right)}"
        )
    if f.written_differently and f.left != f.right:
        return (
            f"{html.escape(f.left)}"
            f'<span style="color:{PALETTE.ink_muted};"> y </span>'
            f"{html.escape(f.right)}{nota}"
        )
    return f"{html.escape(f.left)}{nota}"


def _reasons(summary: PairSummary) -> str:
    puntos = "".join(
        f'<li style="margin-bottom:3px;">{_emphasise(reason)}</li>'
        for reason in summary.reasons
    )
    return (
        f'<p style="font-weight:600; margin:0 0 4px 0;">{summary.reasons_title}</p>'
        f'<ul style="margin:0 0 0 4px; padding-left:14px;">{puntos}</ul>'
    )


def _emphasise(text: str) -> str:
    """Los nombres de columna, marcados por el núcleo, se muestran en negrita."""
    escaped = html.escape(text)
    return _FIELD_MARK.sub(r"<b>\1</b>", escaped.replace("&lt;", "<").replace("&gt;", ">"))
