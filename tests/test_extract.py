"""Extractores de rasgos."""

from __future__ import annotations

import pytest

from cotejo.core.extract import strip_zeros_in_segments
from cotejo.core.registry import EXTRACTORS


def test_tokens_do_not_repeat_and_keep_their_order() -> None:
    assert EXTRACTORS.call("tokens", "MOTOR BOMBA MOTOR VALVULA") == ["MOTOR", "BOMBA", "VALVULA"]


def test_tokens_respect_a_custom_stopword_list() -> None:
    result = EXTRACTORS.call("tokens", "TORNILLO ESPECIAL MOTOR", stopwords=["ESPECIAL"])
    assert result == ["TORNILLO", "MOTOR"]


def test_numeric_tokens_ignore_pure_words() -> None:
    assert EXTRACTORS.call("numeric_tokens", "VALVULA NEUMATICA") == []


@pytest.mark.parametrize(
    "value,expected",
    [("040X160", "40X160"), ("0010", "10"), ("2.1.7", "2.1.7"), ("0", "0"), ("000", "0")],
)
def test_leading_zeros_are_stripped_per_segment(value: str, expected: str) -> None:
    assert strip_zeros_in_segments(value) == expected


def test_canonical_codes_unify_the_three_ways_of_writing_the_same_code() -> None:
    formas = ["M-066-68", "M 066 68", "M06668"]
    resultados = {EXTRACTORS.call("canonical_codes", f)[0] for f in formas}
    assert resultados == {"M06668"}


def test_canonical_codes_refuse_to_invent_a_code() -> None:
    """El punto descalifica el tramo: M0025.02.00 no debe producir M0025."""
    assert EXTRACTORS.call("canonical_codes", "M0025.02.00") == []


def test_canonical_codes_split_compound_values() -> None:
    result = EXTRACTORS.call("canonical_codes", "M-066-68;4210-2089-87")
    assert result == ["M06668", "4210208987"]


def test_measures_collapse_equivalent_units() -> None:
    assert EXTRACTORS.call("measures", "ATUN 140 GR") == EXTRACTORS.call("measures", "ATUN 140 G")


def test_measures_distinguish_presentations() -> None:
    """El caso que motiva el veto de medida: mismo producto, distinto tamaño."""
    a = EXTRACTORS.call("measures", "JUGO DEL VALLE 355 ML")
    b = EXTRACTORS.call("measures", "JUGO DEL VALLE 600 ML")
    assert a != b


def test_measures_only_accept_known_units() -> None:
    assert EXTRACTORS.call("measures", "MODELO 355 XYZ") == []


def test_dimensions_do_not_produce_a_false_2d_inside_a_3d() -> None:
    assert EXTRACTORS.call("dimensions", "100X200X300") == ["3D:100X200X300"]


def test_dimension_kinds_do_not_collide() -> None:
    result = EXTRACTORS.call("dimensions", "M8X40 y 8 X 40")
    assert "TH:M8X40" in result
    assert "2D:8X40" in result


def test_strong_ids_keep_hyphenated_codes_whole() -> None:
    assert "66-38D" in EXTRACTORS.call("strong_ids", "66-38D 397374")


def test_regex_feature_is_the_escape_hatch() -> None:
    result = EXTRACTORS.call(
        "regex_feature", "LOTE AB1234 Y LOTE CD5678", pattern=r"LOTE\s*([A-Z]{2}\d{4})", group=1
    )
    assert result == ["AB1234", "CD5678"]


@pytest.mark.parametrize("name", ["tokens", "numeric_tokens", "strong_ids", "segments",
                                  "canonical_codes", "measures", "dimensions", "head_word"])
def test_every_extractor_returns_a_list_of_strings(name: str) -> None:
    """La uniformidad del tipo de salida es lo que hace simple todo lo posterior."""
    result = EXTRACTORS.call(name, "TORNILLO M8X40 REF-1001 355 ML")
    assert isinstance(result, list)
    assert all(isinstance(item, str) for item in result)


@pytest.mark.parametrize("name", ["tokens", "numeric_tokens", "strong_ids", "segments",
                                  "canonical_codes", "measures", "dimensions", "head_word"])
def test_every_extractor_survives_an_empty_value(name: str) -> None:
    assert EXTRACTORS.call(name, "") == []


def test_every_bundled_extractor_documents_itself() -> None:
    for info in EXTRACTORS.describe():
        assert info.summary, f"el extractor '{info.name}' no tiene docstring"
