"""Construcción de registros a partir de filas."""

from __future__ import annotations

import pytest

from cotejo.core.explain import explain_value, render_record, render_trace
from cotejo.core.prepare import RecordBuilder, duplicate_keys
from cotejo.core.profile import Profile

PERFIL = """
meta: { name: pruebas }
fields:
  - { column: id, role: key }
  - { column: sku, role: code }
  - { column: descripcion, role: text }
  - { column: presentacion, role: measure }
  - { column: notas, role: display }
"""


@pytest.fixture()
def builder() -> RecordBuilder:
    return RecordBuilder(Profile.from_yaml(PERFIL))


def test_the_original_value_is_never_lost(builder: RecordBuilder) -> None:
    record = builder.build({"id": 1, "descripcion": "Válvula", "sku": "a-1", "presentacion": ""})
    assert record.raw["descripcion"] == "Válvula"
    assert record.normalized["descripcion"] == "VALVULA"


def test_features_are_extracted_per_column(builder: RecordBuilder) -> None:
    record = builder.build(
        {"id": 1, "sku": "REF-1001", "descripcion": "JUGO 355", "presentacion": "355 ml"}
    )
    assert record.feature("sku", "canonical_codes") == ["REF1001"]
    assert record.feature("presentacion", "measures") == ["355 ML"]
    assert record.feature("descripcion", "tokens") == ["JUGO", "355"]


def test_all_features_gathers_across_columns(builder: RecordBuilder) -> None:
    record = builder.build({"id": 1, "sku": "REF-1001", "descripcion": "JUGO 355"})
    assert "1001" in record.all_features("numeric_tokens")


def test_a_row_without_key_falls_back_to_its_position(builder: RecordBuilder) -> None:
    record = builder.build({"descripcion": "SIN CLAVE"}, fallback_key="7")
    assert record.key == "7"


def test_build_many_numbers_the_rows(builder: RecordBuilder) -> None:
    rows = [{"descripcion": "A"}, {"descripcion": "B"}]
    assert [r.key for r in builder.build_many(rows)] == ["1", "2"]


def test_missing_columns_are_reported_before_processing(builder: RecordBuilder) -> None:
    assert builder.missing_columns(["id", "sku"]) == ["descripcion", "presentacion", "notas"]
    assert builder.missing_columns(["id", "sku", "descripcion", "presentacion", "notas"]) == []


def test_duplicate_keys_are_detected(builder: RecordBuilder) -> None:
    records = [builder.build({"id": k}) for k in ["1", "2", "2", "3", "3"]]
    assert duplicate_keys(records) == ["2", "3"]


def test_missing_values_do_not_break_anything(builder: RecordBuilder) -> None:
    record = builder.build({"id": 1})
    assert record.normalized["descripcion"] == ""
    assert record.feature("descripcion", "tokens") == []


def test_asking_for_an_undeclared_column_says_which_exist(builder: RecordBuilder) -> None:
    with pytest.raises(KeyError, match="sku"):
        builder.plan("inexistente")


def test_explain_shows_the_normalization_and_the_features(builder: RecordBuilder) -> None:
    salida = explain_value(builder, "descripcion", "Jugo del Vallé 355ml")
    assert "normalización" in salida
    assert "rasgos extraídos" in salida
    assert "JUGO DEL VALLE 355ML" in salida
    assert "tokens" in salida


def test_the_trace_marks_only_the_rules_that_changed_something(builder: RecordBuilder) -> None:
    salida = render_trace(builder.trace("descripcion", "Válvula"))
    assert "(sin cambio)" in salida
    assert "strip_accents" in salida


def test_render_record_is_plain_text(builder: RecordBuilder) -> None:
    record = builder.build({"id": 1, "descripcion": "Válvula", "sku": "A-1"})
    salida = render_record(record)
    assert salida.startswith("registro 1")
    assert "\x1b[" not in salida, "el núcleo no debe emitir códigos de color"
