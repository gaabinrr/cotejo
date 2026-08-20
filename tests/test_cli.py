"""La línea de comandos.

No se prueba la presentación (rich o texto plano), sino que cada comando
termine bien y produzca lo que dice producir.
"""

from __future__ import annotations

import csv
import json

import pytest

from cotejo.cli import main

DATOS = (
    "id,referencia,descripcion,marca,presentacion,existencia,alta,tienda\n"
    "1,REF-1001,Jugo del Valle Naranja,Del Valle,355 ml,20,2024-01-15,Centro\n"
    "2,REF 1001,JUGO DEL VALLE NARANJA,DEL VALLE,355ml,5,2024-06-02,Norte\n"
)


@pytest.fixture()
def datos(tmp_path):
    archivo = tmp_path / "abarrotes.csv"
    archivo.write_text(DATOS, encoding="utf-8")
    return archivo


def test_rules_lists_the_catalog(capsys) -> None:
    assert main(["rules"]) == 0
    assert "trim" in capsys.readouterr().out


def test_rules_can_emit_json(capsys) -> None:
    assert main(["rules", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {r["name"] for r in data["normalizers"]} >= {"trim", "uppercase"}


def test_profiles_lists_the_bundled_ones(capsys) -> None:
    assert main(["profiles"]) == 0
    salida = capsys.readouterr().out
    assert "retail_inventory" in salida
    assert "industrial_catalog" in salida


def test_validate_accepts_a_bundled_name(capsys) -> None:
    assert main(["validate", "retail_inventory"]) == 0
    assert "válido" in capsys.readouterr().out


def test_validate_reports_a_broken_profile(tmp_path, capsys) -> None:
    perfil = tmp_path / "roto.yaml"
    perfil.write_text(
        "meta: {name: roto}\nfields: [{column: id, role: key}, {column: a, role: text, normalize: [nope]}]",
        encoding="utf-8",
    )
    assert main(["validate", str(perfil)]) == 1


def test_explain_shows_the_steps(capsys) -> None:
    assert main(["explain", "retail_inventory", "-c", "descripcion", "-v", "Jugo Vallé"]) == 0
    salida = capsys.readouterr().out
    assert "normalización" in salida
    assert "strip_accents" in salida


def test_preview_renders_the_records(datos, capsys) -> None:
    assert main(["preview", "retail_inventory", str(datos), "-n", "2"]) == 0
    salida = capsys.readouterr().out
    assert "registro 1" in salida
    assert "canonical_codes" in salida


def test_preview_complains_about_missing_columns(tmp_path, capsys) -> None:
    archivo = tmp_path / "otro.csv"
    archivo.write_text("a,b\n1,2\n", encoding="utf-8")
    assert main(["preview", "retail_inventory", str(archivo)]) == 2


def test_prepare_writes_raw_normalized_and_features(datos, tmp_path) -> None:
    salida = tmp_path / "preparado.csv"
    assert main(["prepare", "retail_inventory", str(datos), "-o", str(salida)]) == 0

    with salida.open(encoding="utf-8-sig", newline="") as handle:
        filas = list(csv.DictReader(handle))

    assert len(filas) == 2
    assert filas[0]["referencia__raw"] == "REF-1001"
    assert filas[0]["descripcion__norm"] == "JUGO DEL VALLE NARANJA"
    assert filas[0]["presentacion__measures"] == "355 ML"
    # Las dos formas de escribir la referencia colapsan al mismo código canónico:
    # es exactamente lo que el sistema debe descubrir.
    assert filas[0]["referencia__canonical_codes"] == filas[1]["referencia__canonical_codes"]


def test_an_unknown_profile_lists_the_available_ones(capsys) -> None:
    assert main(["validate", "no_existe"]) == 1


DATOS_COMPLETOS = (
    "id,referencia,descripcion,marca,presentacion,existencia,alta,tienda\n"
    "1,REF-1001,Jugo del Valle Naranja,Del Valle,355 ml,20,2024-01-15,Centro\n"
    "2,REF 1001,JUGO DEL VALLE NARANJA,DEL VALLE,355ml,5,2024-06-02,Norte\n"
    "3,REF-1001,Jugo del Valle Naranja 600,Del Valle,600 ml,12,2024-02-10,Centro\n"
)


@pytest.fixture()
def datos_completos(tmp_path):
    archivo = tmp_path / "catalogo.csv"
    archivo.write_text(DATOS_COMPLETOS, encoding="utf-8")
    return archivo


def test_run_produces_the_three_output_files(datos_completos, tmp_path, capsys) -> None:
    prefijo = tmp_path / "salida"
    assert main(["run", "retail_inventory", str(datos_completos), "-o", str(prefijo), "-q"]) == 0

    pares = tmp_path / "salida_pares.csv"
    grupos = tmp_path / "salida_grupos.csv"
    resumen = tmp_path / "salida_resumen.txt"
    assert pares.exists() and grupos.exists() and resumen.exists()

    with grupos.open(encoding="utf-8-sig", newline="") as handle:
        filas = list(csv.DictReader(handle))
    assert [f["posible_duplicado"] for f in filas] == ["original", "100%"]
    assert {f["id"] for f in filas} == {"1", "2"}, "el de 600 ml no pertenece al grupo"


def test_run_reports_the_vetoes_it_applied(datos_completos, tmp_path, capsys) -> None:
    main(["run", "retail_inventory", str(datos_completos), "-o", str(tmp_path / "s"), "-q"])
    salida = capsys.readouterr().out
    assert "measure_differs" in salida, "el resumen debe decir qué descartó y por qué"


def test_run_can_explain_its_top_pairs(datos_completos, tmp_path, capsys) -> None:
    main([
        "run", "retail_inventory", str(datos_completos),
        "-o", str(tmp_path / "s"), "-q", "--explain", "1",
    ])
    salida = capsys.readouterr().out
    assert "Coinciden en" in salida
    assert "Por qué se propuso" in salida


def test_run_can_explain_with_the_technical_detail(datos_completos, tmp_path, capsys) -> None:
    main([
        "run", "retail_inventory", str(datos_completos),
        "-o", str(tmp_path / "s"), "-q", "--explain", "1", "-t",
    ])
    salida = capsys.readouterr().out
    assert "señales" in salida
    assert "shared_token" in salida


def test_run_complains_about_missing_columns(tmp_path, capsys) -> None:
    archivo = tmp_path / "otro.csv"
    archivo.write_text("a,b\n1,2\n", encoding="utf-8")
    assert main(["run", "retail_inventory", str(archivo), "-o", str(tmp_path / "s")]) == 2


def test_pair_explains_why_two_records_are_the_same(datos_completos, capsys) -> None:
    assert main(["pair", "retail_inventory", str(datos_completos), "1", "2", "-t"]) == 0
    salida = capsys.readouterr().out
    assert "par 1 <-> 2" in salida
    assert "señales" in salida


def test_pair_explains_why_two_records_are_not(datos_completos, capsys) -> None:
    assert main(["pair", "retail_inventory", str(datos_completos), "1", "3"]) == 0
    salida = capsys.readouterr().out
    assert "no son el mismo" in salida
    assert "La medida" in salida


def test_pair_reports_an_unknown_key(datos_completos, capsys) -> None:
    assert main(["pair", "retail_inventory", str(datos_completos), "1", "999"]) == 2


def test_pair_explains_in_plain_language_by_default(datos_completos, capsys) -> None:
    assert main(["pair", "retail_inventory", str(datos_completos), "1", "2"]) == 0
    salida = capsys.readouterr().out
    assert "Coinciden en" in salida
    assert "umbral" not in salida


def test_pair_can_show_the_technical_detail(datos_completos, capsys) -> None:
    assert main(["pair", "retail_inventory", str(datos_completos), "1", "2", "-t"]) == 0
    salida = capsys.readouterr().out
    assert "señales" in salida
    assert "umbral" in salida


# ---------------------------------------------------------------------------
# Catálogos de prueba y medición
# ---------------------------------------------------------------------------


def test_sample_writes_the_catalog_and_its_truth(tmp_path, capsys) -> None:
    salida = tmp_path / "prueba.csv"
    assert main(["sample", "retail", "-n", "120", "-o", str(salida)]) == 0

    verdad = tmp_path / "prueba_verdad.csv"
    assert salida.exists() and verdad.exists()

    with salida.open(encoding="utf-8-sig", newline="") as handle:
        filas = list(csv.DictReader(handle))
    assert len(filas) == 120
    assert "duplicado" not in salida.read_text(encoding="utf-8-sig"), (
        "la respuesta no puede vivir dentro de los datos que se van a medir"
    )


def test_evaluate_reports_recall_and_traps(tmp_path, capsys) -> None:
    datos = tmp_path / "prueba.csv"
    main(["sample", "retail", "-n", "400", "-o", str(datos)])
    capsys.readouterr()

    assert main(["evaluate", "retail_inventory", str(datos), "-q"]) == 0
    salida = capsys.readouterr().out
    assert "duplicados sembrados" in salida
    assert "trampas sembradas" in salida
    assert "No sustituyen a una prueba con datos reales" in salida


def test_evaluate_says_when_the_truth_file_is_missing(tmp_path, capsys) -> None:
    datos = tmp_path / "sueltos.csv"
    datos.write_text(DATOS_COMPLETOS, encoding="utf-8")
    assert main(["evaluate", "retail_inventory", str(datos), "-q"]) == 2
