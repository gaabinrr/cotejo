"""Lectura de archivos tabulares.

Cotejo lee lo que la gente tiene a mano: CSV exportado de cualquier sistema y
libros de Excel. El CSV se apoya solo en la biblioteca estándar; el XLSX pide
``openpyxl``, y si no está lo dice con claridad en vez de fallar con un error
de importación.

La detección de codificación y separador está resuelta a propósito: un archivo
exportado de un ERP corporativo casi nunca viene en UTF-8 con comas.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Sequence

from ..errors import CotejoError

__all__ = ["Table", "read_table", "read_csv", "read_excel", "sniff_dialect"]

#: Codificaciones que se prueban en orden. ``utf-8-sig`` va primero porque
#: absorbe la marca BOM que deja Excel al exportar.
ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

#: Separadores candidatos, del más común al menos.
DELIMITERS = ",;\t|"


class ReadError(CotejoError):
    """No se pudo leer el archivo de entrada."""


@dataclass
class Table:
    """Una tabla leída de disco."""

    columns: list[str]
    rows: list[dict[str, Any]] = field(default_factory=list)
    source: Path | None = None
    encoding: str = ""
    delimiter: str = ""

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self) -> Iterator[dict[str, Any]]:
        return iter(self.rows)

    def head(self, n: int = 5) -> list[dict[str, Any]]:
        return self.rows[:n]

    def column_values(self, column: str) -> list[Any]:
        return [row.get(column) for row in self.rows]

    def describe(self) -> str:
        origen = self.source.name if self.source else "(memoria)"
        return (
            f"{origen}: {len(self.rows)} filas, {len(self.columns)} columnas"
            + (f", codificación {self.encoding}" if self.encoding else "")
            + (f", separador {self.delimiter!r}" if self.delimiter else "")
        )


# ---------------------------------------------------------------------------


def read_table(path: Path | str, **options: Any) -> Table:
    """Lee un archivo eligiendo el lector por su extensión."""
    file = Path(path)
    if not file.exists():
        raise ReadError(f"No existe el archivo: {file}")
    suffix = file.suffix.lower()
    if suffix in {".csv", ".txt", ".tsv"}:
        return read_csv(file, **options)
    if suffix in {".xlsx", ".xlsm"}:
        return read_excel(file, **options)
    raise ReadError(
        f"No sé leer archivos '{suffix}'. Formatos admitidos: .csv, .tsv, .txt, .xlsx, .xlsm"
    )


def sniff_dialect(sample: str) -> str:
    """Adivina el separador de un CSV a partir de una muestra."""
    try:
        return csv.Sniffer().sniff(sample, delimiters=DELIMITERS).delimiter
    except csv.Error:
        # El sniffer falla con archivos de una sola columna o muy irregulares;
        # en ese caso gana el separador más frecuente en la primera línea.
        first = sample.splitlines()[0] if sample else ""
        counts = {d: first.count(d) for d in DELIMITERS}
        best = max(counts, key=lambda d: counts[d])
        return best if counts[best] else ","


def read_csv(
    path: Path | str,
    encoding: str | None = None,
    delimiter: str | None = None,
    limit: int | None = None,
) -> Table:
    """Lee un CSV detectando codificación y separador si no se indican."""
    file = Path(path)
    text, used_encoding = _read_text(file, encoding)
    if not text.strip():
        raise ReadError(f"El archivo está vacío: {file}")

    used_delimiter = delimiter or sniff_dialect(text[:8192])
    reader = csv.DictReader(text.splitlines(), delimiter=used_delimiter)
    columns = [c.strip() for c in (reader.fieldnames or [])]
    if not columns:
        raise ReadError(f"El archivo no tiene encabezados: {file}")

    rows: list[dict[str, Any]] = []
    for i, raw in enumerate(reader):
        if limit is not None and i >= limit:
            break
        rows.append({c: raw.get(c) for c in columns})

    return Table(
        columns=columns,
        rows=rows,
        source=file,
        encoding=used_encoding,
        delimiter=used_delimiter,
    )


def _read_text(file: Path, encoding: str | None) -> tuple[str, str]:
    candidates: Sequence[str] = (encoding,) if encoding else ENCODINGS
    last: UnicodeDecodeError | None = None
    for candidate in candidates:
        try:
            return file.read_text(encoding=candidate), candidate
        except UnicodeDecodeError as exc:
            last = exc
    raise ReadError(
        f"No se pudo decodificar {file}. Probé: {', '.join(candidates)}. "
        f"Indica la codificación explícitamente. Detalle: {last}"
    )


def read_excel(
    path: Path | str,
    sheet: str | int | None = None,
    limit: int | None = None,
    header_row: int = 1,
) -> Table:
    """Lee una hoja de un libro de Excel.

    Por omisión toma la primera hoja, sin importar cómo se llame: es la
    convención más segura cuando el archivo lo exportó otra persona.
    """
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - depende del entorno
        raise ReadError(
            "Leer archivos de Excel requiere 'openpyxl'. "
            "Instálalo con: pip install openpyxl"
        ) from exc

    file = Path(path)
    workbook = load_workbook(filename=file, read_only=True, data_only=True)
    try:
        if sheet is None:
            worksheet = workbook.worksheets[0]
        elif isinstance(sheet, int):
            worksheet = workbook.worksheets[sheet]
        else:
            if sheet not in workbook.sheetnames:
                disponibles = ", ".join(workbook.sheetnames)
                raise ReadError(f"El libro no tiene la hoja '{sheet}'. Tiene: {disponibles}")
            worksheet = workbook[sheet]

        iterator = worksheet.iter_rows(values_only=True)
        columns: list[str] = []
        for _ in range(header_row):
            try:
                header = next(iterator)
            except StopIteration:
                raise ReadError(f"La hoja está vacía: {file}") from None
        columns = [str(c).strip() if c is not None else f"columna_{i+1}" for i, c in enumerate(header)]

        rows: list[dict[str, Any]] = []
        for i, values in enumerate(iterator):
            if limit is not None and i >= limit:
                break
            if all(v is None for v in values):
                continue
            rows.append({c: (values[j] if j < len(values) else None) for j, c in enumerate(columns)})
    finally:
        workbook.close()

    return Table(columns=columns, rows=rows, source=file)
