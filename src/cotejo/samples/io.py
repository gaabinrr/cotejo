"""Escritura de los catálogos sintéticos y de su verdad.

La verdad va en un archivo aparte, no en una columna del catálogo. Si viviera
dentro de los datos, cualquier herramienta que los leyera —incluida esta—
tendría acceso a la respuesta, y la evaluación dejaría de significar algo.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .generator import Sample, SeededPair

__all__ = ["write_sample", "read_truth"]


def write_sample(
    sample: Sample, path: Path | str, truth_path: Path | str | None = None
) -> Path:
    """Escribe el catálogo y, si se pide, la lista de parejas sembradas."""
    destino = Path(path)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=sample.columns)
        writer.writeheader()
        writer.writerows(sample.rows)

    if truth_path is not None:
        verdad = Path(truth_path)
        with verdad.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["izquierdo", "derecho", "tipo", "motivo"])
            for pair in sample.seeded:
                writer.writerow([pair.left, pair.right, pair.kind, pair.reason])

    return destino


def read_truth(path: Path | str) -> list[SeededPair]:
    """Lee un archivo de verdad escrito por :func:`write_sample`."""
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return [
            SeededPair(
                left=row["izquierdo"],
                right=row["derecho"],
                kind=row["tipo"],
                reason=row.get("motivo", ""),
            )
            for row in csv.DictReader(handle)
        ]
