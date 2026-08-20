"""Perfilado de columnas y perfil sugerido."""

from __future__ import annotations

from pathlib import Path

import pytest

from cotejo.core.engine import Engine
from cotejo.core.model import FieldRole
from cotejo.io import read_table
from cotejo.io.profiling import profile_column, profile_table, suggest_profile

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def role_of(name: str, values: list[str]) -> FieldRole:
    return profile_column(name, values).suggested_role


# ---------------------------------------------------------------------------
# Reconocimiento de roles
# ---------------------------------------------------------------------------


def test_recognises_dates() -> None:
    assert role_of("alta", ["2024-01-15", "2023-11-02", "15/03/2022"]) is FieldRole.DATE


def test_recognises_an_identifier_by_name_and_uniqueness() -> None:
    assert role_of("id", ["1", "2", "3", "4"]) is FieldRole.KEY


def test_recognises_measures_and_dimensions() -> None:
    assert role_of("presentacion", ["355 ml", "600 ml", "1 l"]) is FieldRole.MEASURE
    assert role_of("dimensiones", ["M8X40", "40 X 20", "30X40X50"]) is FieldRole.MEASURE


def test_recognises_codes_even_when_captured_inconsistently() -> None:
    """El mismo código con guion, con espacio o junto sigue siendo un código."""
    valores = ["REF-1001", "REF 1002", "REF1003", "REF-1004", "REF-1005", "REF-1006"]
    assert role_of("referencia", valores) is FieldRole.CODE


def test_recognises_descriptions() -> None:
    valores = [
        "Tornillo cabeza hexagonal",
        "Valvula neumatica de paso",
        "Rodamiento de bolas 6203",
    ]
    assert role_of("descripcion", valores) is FieldRole.TEXT


def test_a_repeated_description_is_still_a_description() -> None:
    """En un catálogo grande la misma descripción aparece cientos de veces."""
    valores = ["Jugo del Valle Naranja"] * 500 + ["Galletas Marias Clasicas"] * 500
    assert role_of("descripcion", valores) is FieldRole.TEXT


def test_recognises_quantities() -> None:
    assert role_of("existencia", ["10", "0", "245", "10", "3"]) is FieldRole.QUANTITY


def test_a_numeric_location_is_a_partition_not_a_quantity(caplog) -> None:
    """Un centro codificado con números no es una cantidad."""
    assert role_of("centro", ["1010", "1050", "1010", "1050"]) is FieldRole.PARTITION


def test_recognises_attributes() -> None:
    assert role_of("marca", ["ACME", "OTRA", "ACME", "OTRA", "ACME"]) is FieldRole.ATTRIBUTE


def test_an_empty_column_says_so() -> None:
    profile = profile_column("vacia", ["", None, "  "])
    assert profile.n_values == 0
    assert "vacía" in profile.reason


def test_every_suggestion_explains_itself() -> None:
    table = read_table(EXAMPLES / "abarrotes.csv")
    for profile in profile_table(table):
        assert profile.reason, f"la columna '{profile.name}' no explica su sugerencia"
        assert 0.0 <= profile.confidence <= 1.0


# ---------------------------------------------------------------------------
# Perfil sugerido
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("filename", ["abarrotes.csv", "refacciones.csv"])
def test_the_suggested_profile_is_valid(filename: str) -> None:
    profile, _ = suggest_profile(read_table(EXAMPLES / filename))
    profile.validate_rules()
    assert profile.fields and profile.scoring.signals


def test_the_suggested_profile_has_exactly_one_key() -> None:
    profile, _ = suggest_profile(read_table(EXAMPLES / "refacciones.csv"))
    keys = profile.fields_by_role(FieldRole.KEY)
    assert len(keys) == 1


def test_a_table_without_an_obvious_key_still_produces_a_valid_profile() -> None:
    filas = [{"nombre": "ACME", "ciudad": "Puebla"}, {"nombre": "OTRA", "ciudad": "Leon"}]
    profile, _ = suggest_profile(filas)
    profile.validate_rules()
    assert len(profile.fields_by_role(FieldRole.KEY)) == 1


def test_partitions_are_suggested_without_restricting_comparisons() -> None:
    """Detectar una partición describe los datos; restringir es otra decisión."""
    from cotejo.core.model import PartitionScope

    profile, _ = suggest_profile(read_table(EXAMPLES / "abarrotes.csv"))
    for field in profile.fields_by_role(FieldRole.PARTITION):
        assert field.scope is PartitionScope.IGNORE


def test_running_numbers_do_not_get_the_sequential_veto() -> None:
    """Un consecutivo de alta haría que ese veto descartara el catálogo entero."""
    filas = [
        {"id": str(i), "material": str(100000 + i), "descripcion": f"Pieza numero {i}"}
        for i in range(1, 30)
    ]
    profile, _ = suggest_profile(filas)
    afectadas = {v.params.get("column") for v in profile.vetoes if v.rule == "sequential_suffix"}
    assert "material" not in afectadas


# ---------------------------------------------------------------------------
# La prueba que importa: funciona sin configurar nada
# ---------------------------------------------------------------------------


def test_the_suggested_profile_finds_the_retail_duplicates() -> None:
    table = read_table(EXAMPLES / "abarrotes.csv")
    profile, _ = suggest_profile(table)
    result = Engine(profile).run(table)
    grupos = {frozenset([g.canonical, *g.members]) for g in result.groups}
    assert grupos == {frozenset({"1", "2"}), frozenset({"6", "7"})}


def test_the_suggested_profile_finds_the_industrial_duplicates() -> None:
    table = read_table(EXAMPLES / "refacciones.csv")
    profile, _ = suggest_profile(table)
    result = Engine(profile).run(table)
    grupos = [frozenset([g.canonical, *g.members]) for g in result.groups]
    assert frozenset({"1", "2", "3"}) in grupos


def test_the_suggested_profile_still_rejects_the_traps() -> None:
    table = read_table(EXAMPLES / "abarrotes.csv")
    profile, _ = suggest_profile(table)
    result = Engine(profile).run(table)
    juntos = [g for g in result.groups if {"1", "3"} <= {g.canonical, *g.members}]
    assert not juntos, "355 ml y 600 ml no son el mismo artículo ni con perfil automático"
