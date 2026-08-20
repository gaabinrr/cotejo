"""Los dos modos que cruzan dos archivos: ``link`` y ``search``.

Limpiar un catálogo y buscar dentro de él son preguntas distintas, y aquí se
comprueba que el sistema las distingue: nunca compara dos filas del mismo lado,
responde por consulta en vez de por grupo, y dice con todas sus letras cuándo
algo **no** está.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from cotejo.cli import main
from cotejo.core.engine import Engine
from cotejo.core.explain import render_matches, summarize_pair
from cotejo.core.profile import load_profile
from cotejo.errors import RunError
from cotejo.io import read_table, write_matches
from cotejo.profiles import path_of

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

COLUMNS = "id,referencia,descripcion,marca,presentacion,existencia,alta,tienda"

#: Tres consultas contra el catálogo de abarrotes: una que está escrita de otra
#: manera, una que solo se parece en el tamaño (la trampa) y una que no existe.
CONSULTAS = [
    {
        "id": "C1",
        "referencia": "REF1001",
        "descripcion": "JUGO DEL VALLE NARANJA",
        "marca": "DEL VALLE",
        "presentacion": "355 ml",
        "existencia": "9",
        "alta": "2025-01-02",
        "tienda": "Sur",
    },
    {
        "id": "C2",
        "referencia": "REF-1001",
        "descripcion": "Jugo del Valle Naranja",
        "marca": "Del Valle",
        "presentacion": "600 ml",
        "existencia": "4",
        "alta": "2025-01-03",
        "tienda": "Sur",
    },
    {
        "id": "C3",
        "referencia": "REF-9999",
        "descripcion": "Cafe soluble Legal 200 g",
        "marca": "Legal",
        "presentacion": "200 g",
        "existencia": "7",
        "alta": "2025-01-04",
        "tienda": "Sur",
    },
]


def _profile(mode: str):
    return load_profile(path_of("retail_inventory")).model_copy(update={"mode": mode})


@pytest.fixture(scope="module")
def catalogo():
    return list(read_table(EXAMPLES / "abarrotes.csv"))


@pytest.fixture(scope="module")
def busqueda(catalogo):
    return Engine(_profile("search")).run(CONSULTAS, catalogo)


# ---------------------------------------------------------------------------
# Buscar dentro de un catálogo
# ---------------------------------------------------------------------------


def test_every_query_gets_an_answer(busqueda) -> None:
    """Incluidas las que no encontraron nada: no aparecer también es responder."""
    assert [q.query for q in busqueda.queries] == ["consulta:C1", "consulta:C2", "consulta:C3"]


def test_the_rewritten_query_finds_its_record(busqueda) -> None:
    """«REF1001 / JUGO DEL VALLE NARANJA» es el registro 1 escrito de otra forma."""
    primera = busqueda.queries[0]
    assert primera.found
    assert primera.best.right == "catalogo:1"
    assert primera.best_score >= 90


def test_the_missing_query_says_so(busqueda) -> None:
    tercera = busqueda.queries[2]
    assert not tercera.found
    assert tercera.best is None
    assert tercera.best_score == 0.0
    assert busqueda.not_found() == [tercera]


def test_vetoes_still_apply_when_searching(busqueda) -> None:
    """El de 600 ml no es el de 355 ml, aunque compartan referencia y nombre."""
    segunda = busqueda.queries[1]
    assert "catalogo:1" not in segunda.candidates()
    assert busqueda.stats.vetoed["measure_differs"] > 0


def test_only_the_catalogue_is_indexed(busqueda, catalogo) -> None:
    """Las consultas no se comparan entre sí: no se está limpiando ese archivo."""
    consultas = {f"consulta:{c['id']}" for c in CONSULTAS}
    assert all(p.right not in consultas for p in busqueda.pairs)
    assert all(p.left in consultas for p in busqueda.pairs)
    assert busqueda.stats.blocking.total_possible_pairs == len(CONSULTAS) * len(catalogo)


def test_the_result_has_no_groups(busqueda) -> None:
    """Al cruzar dos archivos la respuesta es por consulta, no por grupo."""
    assert busqueda.groups == []
    assert busqueda.is_cross
    assert busqueda.mode == "search"


# ---------------------------------------------------------------------------
# Controles de la búsqueda
# ---------------------------------------------------------------------------


def test_top_n_limits_the_candidates(catalogo) -> None:
    profile = _profile("search")
    profile.search = profile.search.model_copy(update={"top_n": 1, "minimum_score": 40.0})
    result = Engine(profile).run(CONSULTAS, catalogo)
    assert all(len(q.matches) <= 1 for q in result.queries)


def test_minimum_score_filters(catalogo) -> None:
    """Ningún candidato por debajo del mínimo, y bajarlo nunca quita candidatos."""
    exigente = _profile("search")
    exigente.search = exigente.search.model_copy(update={"minimum_score": 99.9})
    laxo = _profile("search")
    laxo.search = laxo.search.model_copy(update={"minimum_score": 10.0})
    duros = Engine(exigente).run(CONSULTAS, catalogo)
    blandos = Engine(laxo).run(CONSULTAS, catalogo)
    assert all(p.score >= 99.9 for p in duros.pairs)
    assert len(duros.pairs) <= len(blandos.pairs)


def test_not_found_can_be_left_out(catalogo) -> None:
    profile = _profile("search")
    profile.search = profile.search.model_copy(update={"include_not_found": False})
    result = Engine(profile).run(CONSULTAS, catalogo)
    assert all(q.found for q in result.queries)
    assert len(result.queries) == 2


# ---------------------------------------------------------------------------
# Identidad de cada lado
# ---------------------------------------------------------------------------


def test_the_same_key_on_both_sides_is_not_the_same_record(catalogo) -> None:
    """Dos archivos distintos pueden repetir la clave sin hablar de lo mismo."""
    consulta = dict(catalogo[0])
    consulta["descripcion"] = "JUGO DEL VALLE NARANJA"
    result = Engine(_profile("search")).run([consulta], catalogo)

    registros = result.by_key
    assert "consulta:1" in registros and "catalogo:1" in registros
    assert registros["consulta:1"] is not registros["catalogo:1"]
    assert registros["consulta:1"].key == registros["catalogo:1"].key == "1"


def test_the_explanation_names_each_side(catalogo) -> None:
    consulta = dict(catalogo[0])
    consulta["descripcion"] = "JUGO DEL VALLE NARANJA"
    result = Engine(_profile("search")).run([consulta], catalogo)
    texto = summarize_pair(result.pairs[0], result.by_key, result.profile)
    assert texto.startswith("consulta 1 y catálogo 1")


# ---------------------------------------------------------------------------
# Cruzar dos archivos
# ---------------------------------------------------------------------------


def test_link_matches_each_row_of_the_first_file(catalogo) -> None:
    izquierda = catalogo[:3]
    derecha = catalogo[3:]
    result = Engine(_profile("link")).run(izquierda, derecha)
    assert result.mode == "link"
    assert len(result.queries) == len(izquierda)
    claves = {p.right for p in result.pairs}
    assert all(k.startswith("catalogo:") for k in claves)


# ---------------------------------------------------------------------------
# El perfil manda: qué se puede ejecutar con qué
# ---------------------------------------------------------------------------


def test_a_cross_profile_needs_two_files(catalogo) -> None:
    with pytest.raises(RunError, match="dos archivos"):
        Engine(_profile("link")).run(catalogo)


def test_a_deduplicate_profile_refuses_a_second_file(catalogo) -> None:
    with pytest.raises(RunError, match="un archivo"):
        Engine(_profile("deduplicate")).run(catalogo, catalogo)


# ---------------------------------------------------------------------------
# Informes
# ---------------------------------------------------------------------------


def test_the_report_has_a_row_for_what_was_not_found(busqueda, tmp_path) -> None:
    destino = write_matches(tmp_path / "coincidencias.csv", busqueda)
    filas = list(csv.DictReader(destino.open(encoding="utf-8-sig")))
    vacias = [f for f in filas if f["candidato"] == "sin coincidencias"]
    assert [f["consulta"] for f in vacias] == ["C3"]
    encontrada = next(f for f in filas if f["consulta"] == "C1")
    assert encontrada["candidato"] == "1"
    assert encontrada["consulta__descripcion"] == "JUGO DEL VALLE NARANJA"


def test_the_rendered_answer_reads_as_an_answer(busqueda) -> None:
    encontrado = render_matches(busqueda.queries[0], busqueda.by_key, busqueda.profile)
    assert encontrado.startswith("consulta C1")
    assert "duplicado_seguro" in encontrado

    vacio = render_matches(busqueda.queries[2], busqueda.by_key, busqueda.profile)
    assert "sin coincidencias en el catálogo" in vacio


# ---------------------------------------------------------------------------
# Consola
# ---------------------------------------------------------------------------


@pytest.fixture()
def archivos(tmp_path):
    consultas = tmp_path / "consultas.csv"
    with consultas.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS.split(","))
        writer.writeheader()
        writer.writerows(CONSULTAS)
    return consultas, EXAMPLES / "abarrotes.csv"


def test_search_command_writes_its_three_files(archivos, tmp_path, capsys) -> None:
    consultas, catalogo = archivos
    codigo = main(
        [
            "search",
            "retail_inventory",
            str(consultas),
            str(catalogo),
            "-o",
            str(tmp_path / "salida"),
            "-q",
            "--show",
            "3",
        ]
    )
    assert codigo == 0
    salida = capsys.readouterr().out
    assert "sin coincidencias en el catálogo" in salida
    for sufijo in ("_coincidencias.csv", "_pares.csv", "_resumen.txt"):
        assert (tmp_path / f"salida{sufijo}").exists()


def test_link_command_runs(archivos, tmp_path) -> None:
    consultas, catalogo = archivos
    codigo = main(
        ["link", "retail_inventory", str(consultas), str(catalogo),
         "-o", str(tmp_path / "cruce"), "-q"]
    )
    assert codigo == 0
    assert (tmp_path / "cruce_coincidencias.csv").exists()
