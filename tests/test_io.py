"""Lectura de archivos tabulares."""

from __future__ import annotations

import pytest

from cotejo.io import ReadError, read_csv, read_table, sniff_dialect

CONTENIDO = "id,nombre,valor\n1,Válvula,355\n2,Tornillo,40\n"


def test_reads_a_plain_csv(tmp_path) -> None:
    archivo = tmp_path / "datos.csv"
    archivo.write_text(CONTENIDO, encoding="utf-8")
    table = read_table(archivo)
    assert table.columns == ["id", "nombre", "valor"]
    assert len(table) == 2
    assert table.rows[0]["nombre"] == "Válvula"


def test_absorbs_the_bom_that_excel_leaves(tmp_path) -> None:
    archivo = tmp_path / "datos.csv"
    archivo.write_text(CONTENIDO, encoding="utf-8-sig")
    table = read_csv(archivo)
    assert table.columns[0] == "id", "el BOM no debe quedar pegado al primer encabezado"


def test_detects_a_semicolon_separator(tmp_path) -> None:
    archivo = tmp_path / "datos.csv"
    archivo.write_text("id;nombre\n1;Válvula\n", encoding="utf-8")
    table = read_csv(archivo)
    assert table.delimiter == ";"
    assert table.columns == ["id", "nombre"]


def test_falls_back_to_a_legacy_encoding(tmp_path) -> None:
    archivo = tmp_path / "datos.csv"
    archivo.write_bytes("id,nombre\n1,Válvula\n".encode("cp1252"))
    table = read_csv(archivo)
    assert table.rows[0]["nombre"] == "Válvula"


def test_limit_stops_early(tmp_path) -> None:
    archivo = tmp_path / "datos.csv"
    archivo.write_text(CONTENIDO, encoding="utf-8")
    assert len(read_csv(archivo, limit=1)) == 1


def test_a_missing_file_says_so(tmp_path) -> None:
    with pytest.raises(ReadError, match="No existe"):
        read_table(tmp_path / "no_existe.csv")


def test_an_unknown_format_lists_the_supported_ones(tmp_path) -> None:
    archivo = tmp_path / "datos.docx"
    archivo.write_text("x", encoding="utf-8")
    with pytest.raises(ReadError, match=r"\.csv"):
        read_table(archivo)


def test_an_empty_file_says_so(tmp_path) -> None:
    archivo = tmp_path / "vacio.csv"
    archivo.write_text("", encoding="utf-8")
    with pytest.raises(ReadError, match="vacío"):
        read_csv(archivo)


@pytest.mark.parametrize("sample,expected", [("a,b\n1,2", ","), ("a;b\n1;2", ";"), ("a\tb\n1\t2", "\t")])
def test_sniffer_recognises_the_usual_separators(sample: str, expected: str) -> None:
    assert sniff_dialect(sample) == expected


def test_sniffer_defaults_to_comma_for_a_single_column() -> None:
    assert sniff_dialect("nombre\nValvula\n") == ","
