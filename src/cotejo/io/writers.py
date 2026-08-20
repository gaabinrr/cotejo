"""Escritura de resultados.

Tres salidas complementarias, con propósitos distintos:

* **pares** — una fila por par evaluado que superó el umbral, con su puntaje y
  la explicación completa. Es la vista de auditoría: sirve para entender por
  qué el sistema decidió lo que decidió y para calibrar el perfil.
* **grupos** — el registro original arriba y sus posibles duplicados debajo,
  con el porcentaje de cada uno. Es la vista de trabajo: la que alguien abre
  para revisar y decidir qué se da de baja.
* **coincidencias** — al cruzar dos archivos, una fila por consulta y candidato,
  *incluidas las consultas que no encontraron nada*. Es la vista que responde
  «¿esto ya existe allá?», y el «no» ocupa su renglón como cualquier otra
  respuesta.

Todas en CSV, que se abre en cualquier parte y no obliga a instalar nada.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

if TYPE_CHECKING:  # pragma: no cover
    from ..core.engine import RunResult

__all__ = [
    "write_pairs",
    "write_groups",
    "write_matches",
    "write_summary",
    "ORIGINAL_LABEL",
    "NOT_FOUND_LABEL",
]

#: Etiqueta del registro que se conserva dentro de un grupo.
ORIGINAL_LABEL = "original"

#: Lo que se escribe cuando una consulta no encontró nada. Se escribe en la
#: columna del candidato para que el filtro más obvio de la hoja de cálculo
#: —ordenar por esa columna— junte todas las que no están.
NOT_FOUND_LABEL = "sin coincidencias"


def write_pairs(path: Path | str, result: "RunResult") -> Path:
    """Una fila por par reportado, con su explicación desglosada."""
    destination = Path(path)
    records = result.by_key
    columns = [f.column for f in result.profile.fields]

    header = ["par", "clave_a", "clave_b", "puntaje", "franja", "senales_activas", "detalle"]
    header += [f"a__{c}" for c in columns]
    header += [f"b__{c}" for c in columns]

    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for index, pair in enumerate(result.pairs, start=1):
            active = [s.name for s in pair.explanation.signals if s.active]
            row: list[Any] = [
                index,
                _label(records, pair.left),
                _label(records, pair.right),
                round(pair.score),
                result.band_of(pair.score),
                len(active),
                _detail(pair),
            ]
            row += _values(records.get(pair.left), columns)
            row += _values(records.get(pair.right), columns)
            writer.writerow(row)
    return destination


def write_groups(path: Path | str, result: "RunResult") -> Path:
    """El original y sus duplicados, en el orden en que conviene revisarlos."""
    destination = Path(path)
    records = result.by_key
    columns = [f.column for f in result.profile.fields]

    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["grupo", "posible_duplicado", *columns])
        for group in result.groups:
            writer.writerow(
                [group.group_id, ORIGINAL_LABEL, *_values(records.get(group.canonical), columns)]
            )
            for key in group.members:
                marca = f"{group.scores.get(key, 0):.0f}%"
                writer.writerow([group.group_id, marca, *_values(records.get(key), columns)])
    return destination


def write_matches(path: Path | str, result: "RunResult") -> Path:
    """Una fila por consulta y candidato, con las consultas vacías incluidas."""
    destination = Path(path)
    records = result.by_key
    columns = [f.column for f in result.profile.fields]

    header = ["consulta", "orden", "puntaje", "franja", "candidato", "detalle"]
    header += [f"consulta__{c}" for c in columns]
    header += [f"candidato__{c}" for c in columns]

    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for query in result.queries:
            asked = records.get(query.query)
            propios = _values(asked, columns)
            if not query.matches:
                writer.writerow(
                    [_label(records, query.query), 0, "", "", NOT_FOUND_LABEL, ""]
                    + propios
                    + ["" for _ in columns]
                )
                continue
            for order, pair in enumerate(query.matches, start=1):
                writer.writerow(
                    [
                        _label(records, query.query),
                        order,
                        round(pair.score),
                        result.band_of(pair.score),
                        _label(records, pair.right),
                        _detail(pair),
                    ]
                    + propios
                    + _values(records.get(pair.right), columns)
                )
    return destination


def write_summary(path: Path | str, result: "RunResult") -> Path:
    """Resumen en texto de la ejecución, para archivar junto a los resultados."""
    destination = Path(path)
    lines = [
        f"perfil     {result.profile.meta.name}",
        f"modo       {result.mode}",
        "",
        *result.stats.lines(),
    ]
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return destination


def _label(records: Any, uid: str) -> str:
    """La clave tal como venía en el archivo.

    Al cruzar dos archivos, la identidad interna lleva el origen delante para
    que no se confundan dos filas con la misma clave. En el informe se escribe
    la clave original: es la que quien lee tiene delante en sus datos."""
    record = records.get(uid)
    return record.key if record is not None else uid


def _values(record: Any, columns: Sequence[str]) -> list[Any]:
    if record is None:
        return ["" for _ in columns]
    return [record.raw.get(c, "") for c in columns]


def _detail(pair: Any) -> str:
    """Resumen de una línea de la explicación, al estilo ``LEV+ID+B2``."""
    parts = [s.name for s in pair.explanation.signals if s.active]
    parts += [f"bono{p:+.0f}" for _, p in pair.explanation.bonuses]
    if pair.explanation.rescues:
        parts.append("rescatado")
    return "+".join(parts)
